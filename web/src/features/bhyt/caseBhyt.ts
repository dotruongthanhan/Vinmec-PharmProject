import type { ReviewApiClient } from '@/api/client'
import type { KetQuaBHYTCa, KetQuaDongBHYT } from '@/api/types'
import type { UnifiedOrderLine } from '@/lib/unifiedOrderLines'
import { clearCaseBhytAi } from './caseBhytAi'

export interface CaseBhytState {
  data: KetQuaBHYTCa | null
  loading: boolean
  reason: string | null
  status: number | null
}

export const CASE_BHYT_LOADING: CaseBhytState = {
  data: null, loading: true, reason: 'Đang tải dữ liệu BHYT', status: null,
}

type BhytClient = Pick<ReviewApiClient, 'getCaseBhyt'>
interface PendingBhyt {
  controller: AbortController
  promise: Promise<CaseBhytState>
}
const requests = new WeakMap<BhytClient, Map<string, PendingBhyt>>()
const MAX_CACHED_CASES = 20

/** Ghép bằng mã dòng và nhóm API; y lệnh lịch sử không nhận kết quả của thuốc đang dùng. */
export function findLineBhyt(line: UnifiedOrderLine, data: KetQuaBHYTCa | null): KetQuaDongBHYT | null {
  if (!line.chiTietYLenhId || !data) return null
  const nhom = line.laTrongTam ? 'cho_duyet'
    : line.trangThaiCode === 'dang_dung' || line.trangThaiCode === 'dang_cho' ? 'dang_dung' : null
  if (!nhom) return null
  return data.dong.find((row) => row.chi_tiet_y_lenh_id === line.chiTietYLenhId && row.nhom === nhom) ?? null
}

/** Dùng chung yêu cầu đang tải và kết quả trong phiên, không lưu vào trình duyệt. */
export function loadCaseBhyt(client: BhytClient, caId: string, signal?: AbortSignal): Promise<CaseBhytState> {
  let cache = requests.get(client)
  if (!cache) {
    cache = new Map()
    requests.set(client, cache)
  }
  const existing = cache.get(caId)
  if (existing && !existing.controller.signal.aborted) return existing.promise

  const controller = new AbortController()
  const abort = () => {
    controller.abort()
    if (cache.get(caId)?.controller === controller) cache.delete(caId)
  }
  if (signal?.aborted) {
    controller.abort()
    return Promise.resolve(CASE_BHYT_LOADING)
  }
  signal?.addEventListener('abort', abort, { once: true })
  const promise = client.getCaseBhyt(caId, { signal: controller.signal })
    .then((data): CaseBhytState => controller.signal.aborted ? CASE_BHYT_LOADING : {
      data, loading: false, reason: null, status: null,
    })
    .catch((error: unknown): CaseBhytState => {
      if (controller.signal.aborted) return CASE_BHYT_LOADING
      const status = (error as { status?: number } | null)?.status ?? null
      const code = (error as { ma?: string } | null)?.ma
      return {
        data: null, loading: false, status,
        reason: status === 503 && code === 'bhyt_chua_nap' ? 'Chưa có dữ liệu BHYT'
          : status === 404 ? 'Không tìm thấy ca' : 'Không tải được dữ liệu BHYT',
      }
    })
    .finally(() => signal?.removeEventListener('abort', abort))
  cache.set(caId, { controller, promise })
  if (cache.size > MAX_CACHED_CASES) {
    const oldest = cache.keys().next().value!
    cache.get(oldest)?.controller.abort()
    cache.delete(oldest)
  }
  return promise
}

/** Khởi chạy BHYT cùng lúc tải ca, không ghép vào Promise của chi tiết ca. */
export function withCaseBhytPrefetch<T extends ReviewApiClient>(client: T): T & { abortAll(): void } {
  const getCase = client.getCase.bind(client)
  const abortAll = client.abortAll?.bind(client)
  client.getCase = (caId, options) => {
    void loadCaseBhyt(client, caId, options?.signal)
    return getCase(caId, options)
  }
  client.abortAll = () => {
    clearCaseBhytAi(client)
    const cache = requests.get(client)
    for (const entry of cache?.values() ?? []) entry.controller.abort()
    cache?.clear()
    abortAll?.()
  }
  return client as T & { abortAll(): void }
}
