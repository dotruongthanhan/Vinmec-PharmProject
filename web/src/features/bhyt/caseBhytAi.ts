import { ApiError } from '@/api/client'
import type { ReviewApiClient } from '@/api/client'
import type { KetQuaBHYTAI, KetQuaDongBHYT, NutKetQua } from '@/api/types'

type BhytAiClient = Pick<ReviewApiClient, 'startCaseBhytAi' | 'getCaseBhytAi'>
export interface CaseBhytAiState {
  data: KetQuaBHYTAI | null
  loading: boolean
  running: boolean
  message: string | null
}

export const BHYT_AI_ERROR = 'AI chưa đọc được, kết quả theo bộ luật vẫn giữ nguyên'
// Cùng khoảng hỏi lại và trần thời gian với nút phân tích AI hiện có.
const POLL_MS = 1500
const TIMEOUT_MS = 120_000

/** Chỉ lá đang chờ xem/thiếu dữ liệu trong nhánh áp dụng mới có thao tác AI. */
export function hasBhytAiLeaves(result: KetQuaDongBHYT): boolean {
  if (result.ket_luan === 'khong_ap_dung' || result.ket_luan === 'ngoai_danh_muc') return false
  const visit = (node: NutKetQua): boolean => {
    if (node.ngoai_pham_vi) return false
    const children = Array.isArray(node.con) ? node.con : []
    if (children.length > 0) return children.some(visit)
    return !!node.tieu_chi && (node.trang_thai === 'can_duoc_si_xem' || node.trang_thai === 'khong_du_du_lieu')
  }
  return !!result.cay_ket_qua && visit(result.cay_ket_qua)
}

/** Một trạng thái và một vòng hỏi lại cho mọi dòng của cùng ca, chỉ POST khi bấm. */
function createStore(client: BhytAiClient, caId: string) {
  let state: CaseBhytAiState = { data: null, loading: true, running: false, message: null }
  const listeners = new Set<() => void>()
  let controller: AbortController | null = null
  let pollTimer: ReturnType<typeof setTimeout> | undefined
  let deadline: ReturnType<typeof setTimeout> | undefined
  let refreshNeeded = false
  let inFlight = false

  const update = (next: CaseBhytAiState) => {
    state = next
    for (const listener of listeners) listener()
  }
  const clearTimers = () => {
    clearTimeout(pollTimer)
    clearTimeout(deadline)
    pollTimer = undefined
    deadline = undefined
    if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVisibility)
  }
  const hidden = () => typeof document !== 'undefined' && document.hidden
  const fail = (request: AbortController, error?: unknown) => {
    if (controller !== request) return
    clearTimers()
    controller = null
    request.abort()
    update({ data: null, loading: false, running: false,
      message: error instanceof ApiError && error.status === 429 ? error.thong_bao : BHYT_AI_ERROR })
  }
  const accept = (request: AbortController, data: KetQuaBHYTAI) => {
    if (controller !== request) return
    if (data.ca_id !== caId) { fail(request); return }
    const running = data.trang_thai === 'dang_chay'
    if (!running) {
      clearTimers()
      controller = null
    }
    update({ data, running, loading: false, message: null })
    if (running && !hidden()) pollTimer = setTimeout(() => { void poll(request) }, POLL_MS)
  }
  const poll = async (request: AbortController) => {
    pollTimer = undefined
    if (controller !== request || hidden() || inFlight) return
    inFlight = true
    try {
      accept(request, await client.getCaseBhytAi(caId, { signal: request.signal }))
    } catch (error) {
      fail(request, error)
    } finally {
      if (controller === request) inFlight = false
    }
  }
  function onVisibility() {
    clearTimeout(pollTimer)
    pollTimer = undefined
    if (!hidden() && controller && !inFlight && state.running) void poll(controller)
  }
  const begin = () => {
    const request = new AbortController()
    controller = request
    inFlight = true
    refreshNeeded = false
    deadline = setTimeout(() => fail(request), TIMEOUT_MS)
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVisibility)
    return request
  }
  const store = {
    getSnapshot: () => state,
    subscribe: (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener) } },
    load: async () => {
      if (controller || (state.data && !refreshNeeded)) return
      const request = begin()
      update({ ...state, loading: true, message: null })
      try {
        accept(request, await client.getCaseBhytAi(caId, { signal: request.signal }))
      } catch (error) {
        fail(request, error)
      } finally {
        if (controller === request) inFlight = false
      }
    },
    start: async (chayLai = false) => {
      if (controller || state.running || state.data?.trang_thai === 'tat' ||
        (state.data?.trang_thai === 'xong' && !chayLai)) return
      const request = begin()
      update({ data: null, loading: false, running: true, message: null })
      try {
        accept(request, await client.startCaseBhytAi(caId, { chayLai, signal: request.signal }))
      } catch (error) {
        fail(request, error)
      } finally {
        if (controller === request) inFlight = false
      }
    },
    stop: () => {
      refreshNeeded = !!controller
      controller?.abort()
      controller = null
      inFlight = false
      clearTimers()
      update({ ...state, running: false, loading: false })
    },
  }
  return store
}

const stores = new WeakMap<BhytAiClient, Map<string, ReturnType<typeof createStore>>>()

export function getCaseBhytAiStore(client: BhytAiClient, caId: string) {
  let cache = stores.get(client)
  if (!cache) { cache = new Map(); stores.set(client, cache) }
  let store = cache.get(caId)
  if (!store) {
    store = createStore(client, caId)
    cache.set(caId, store)
    if (cache.size > 20) {
      const oldest = cache.keys().next().value!
      cache.get(oldest)?.stop()
      cache.delete(oldest)
    }
  }
  return store
}

export function stopCaseBhytAi(client: BhytAiClient, caId: string): void {
  stores.get(client)?.get(caId)?.stop()
}

export function clearCaseBhytAi(client: BhytAiClient): void {
  for (const store of stores.get(client)?.values() ?? []) store.stop()
  stores.delete(client)
}
