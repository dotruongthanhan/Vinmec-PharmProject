import { CircleHelp, Info } from 'lucide-react'
import { useCallback, useEffect, useId, useState } from 'react'
import { ApiError, apiClient } from '@/api/index'
import type { ReviewApiClient } from '@/api/index'
import type { TraCuuBHYT, VanBanBHYT } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { InlineAlert } from '@/components/ui/inline-alert'
import { Skeleton } from '@/components/ui/skeleton'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/features/states/StateViews'
import { BhytTable } from './BhytTable'

const DEFAULT_LEGAL_BASIS = 'Thông tư 20/2022/TT-BYT'
const DEFAULT_DISCLAIMER = 'Thông tin tham khảo theo văn bản, không thay giám định của BHXH.'

function formatLegalBasis(vanBan: VanBanBHYT | null | undefined): string {
  const soHieu = vanBan?.so_hieu?.trim()
  if (!soHieu) return DEFAULT_LEGAL_BASIS
  if (/^thông tư\b/i.test(soHieu)) return soHieu
  if (/TT-/i.test(soHieu)) return `Thông tư ${soHieu}`
  return soHieu
}

export interface BhytSectionViewProps {
  data: TraCuuBHYT | null
  loading: boolean
  error: string | null
  errorCode?: string | null
  status?: number | null
  notFoundTitle?: string
  onRetry?: () => void
  compact?: boolean
}

/** Giao diện hiển thị khối BHYT trong trang chi tiết thuốc (tách thuần để dễ kiểm thử). */
export function BhytSectionView({
  data,
  loading,
  error,
  errorCode = null,
  status = null,
  notFoundTitle,
  onRetry,
  compact,
}: BhytSectionViewProps) {
  const headingId = useId()
  const rawDonChat = data?.don_chat
  const rawPhoiHop = data?.phoi_hop
  const donChat = Array.isArray(rawDonChat) ? rawDonChat : []
  const phoiHop = Array.isArray(rawPhoiHop) ? rawPhoiHop : []
  const totalRows = donChat.length + phoiHop.length
  const rawUnmapped = data?.so_dong_chua_anh_xa
  const unmappedCount =
    typeof rawUnmapped === 'number' && Number.isFinite(rawUnmapped)
      ? Math.max(0, Math.trunc(rawUnmapped))
      : 0
  const inCatalog = Boolean(data?.thuoc_danh_muc) && totalRows > 0
  const isUnloaded = errorCode === 'bhyt_chua_nap' && (status === null || status === 503)

  const disclaimerText = data?.mien_tru?.trim() || DEFAULT_DISCLAIMER

  return (
    <section aria-labelledby={headingId} className="mt-2 flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id={headingId} className="min-w-0 break-words text-sm font-semibold text-fg-muted">
          BHYT{data?.ten_hien_thi ? ` – ${data.ten_hien_thi}` : ''}
        </h2>
        {data && inCatalog ? (
          <span className="shrink-0 text-xs text-fg-subtle tabular-nums">
            {totalRows} dòng danh mục
          </span>
        ) : null}
      </div>

      {loading && !data ? (
        <div
          className="flex flex-col gap-2 rounded-md border border-line bg-surface p-4"
          aria-busy="true"
          aria-label="Đang tải thông tin BHYT"
        >
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : isUnloaded ? (
        <InlineAlert tone="neutral" role="status" title="Chưa có dữ liệu BHYT">
          Danh mục thuốc BHYT chưa được nạp vào hệ thống.
        </InlineAlert>
      ) : status === 404 && notFoundTitle ? (
        <EmptyState role="status" icon={CircleHelp} title={notFoundTitle} description="Không có hoạt chất này trong dữ liệu tra cứu." />
      ) : error ? (
        <ErrorState title="Không tải được thông tin BHYT" message={error} onRetry={onRetry} />
      ) : data ? (
        inCatalog ? (
          <div className="flex min-w-0 flex-col gap-3">
            {data.khop_qua_muoi ? (
              <p className="text-xs text-fg-muted">
                Hiển thị theo hoạt chất gốc tương ứng dạng muối trong danh mục BHYT.
              </p>
            ) : null}

            {[...donChat, ...phoiHop].some((row) => row.trang_thai !== 'da_duyet') ? (
              <Badge tone="neutral" variant="soft" icon={<Info strokeWidth={1.75} />} className="max-w-full self-start whitespace-normal">
                Dữ liệu chưa được dược sĩ duyệt
              </Badge>
            ) : null}
            <p className="text-xs text-fg-subtle">Tỷ lệ chưa tính mức hưởng của thẻ.</p>
            {donChat.length > 0 ? <BhytTable key={`${data.hoat_chat_id}-don-chat`} rows={donChat} hoatChatId={data.hoat_chat_id} label={`Đơn chất (${donChat.length})`} compact={compact} /> : null}
            {phoiHop.length > 0 ? <BhytTable key={`${data.hoat_chat_id}-phoi-hop`} rows={phoiHop} hoatChatId={data.hoat_chat_id} label={`Phối hợp (${phoiHop.length})`} combination compact={compact} /> : null}
          </div>
        ) : unmappedCount > 0 ? (
          <InlineAlert tone="neutral" role="status">
            Không tìm thấy trong danh mục. Còn {unmappedCount} dòng chưa nhận diện được hoạt chất; cần tra bảng gốc.
          </InlineAlert>
        ) : (
          <InlineAlert tone="neutral" role="status">
            Không thuộc danh mục BHYT (TT 20/2022). Người bệnh tự chi trả.
          </InlineAlert>
        )
      ) : null}

      {!loading || data ? (
        <footer className="flex min-w-0 flex-col gap-0.5 border-t border-line pt-2 text-xs text-fg-subtle">
          <p className="break-words">Căn cứ: {formatLegalBasis(data?.van_ban)}</p>
          <p className="break-words">{disclaimerText}</p>
        </footer>
      ) : null}
    </section>
  )
}

export interface BhytSectionProps {
  hoatChatId: string
  client?: Pick<ReviewApiClient, 'getBhytThuoc'>
  notFoundTitle?: string
}

interface BhytLoadState {
  key: string
  data: TraCuuBHYT | null
  error: string | null
  errorCode: string | null
  status: number | null
  done: boolean
}

/** Khối tra cứu điều kiện chi trả BHYT độc lập theo hoạt chất; lỗi cục bộ không ảnh hưởng trang chi tiết thuốc. */
export function BhytSection({ hoatChatId, client = apiClient, notFoundTitle }: BhytSectionProps) {
  const [state, setState] = useState<BhytLoadState>({
    key: hoatChatId,
    data: null,
    error: null,
    errorCode: null,
    status: null,
    done: false,
  })
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    if (!hoatChatId) {
      return
    }
    const controller = new AbortController()
    client
      .getBhytThuoc(hoatChatId, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return
        setState({
          key: hoatChatId,
          data,
          error: null,
          errorCode: null,
          status: null,
          done: true,
        })
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return
        const status =
          err instanceof ApiError
            ? err.status
            : typeof (err as { status?: unknown })?.status === 'number'
              ? (err as { status: number }).status
              : null
        const errorCode =
          err instanceof ApiError
            ? err.ma
            : typeof (err as { ma?: unknown })?.ma === 'string'
              ? (err as { ma: string }).ma
              : null
        const message =
          err instanceof Error && err.message
            ? err.message
            : 'Không tải được thông tin BHYT.'
        setState({
          key: hoatChatId,
          data: null,
          error: message,
          errorCode,
          status,
          done: true,
        })
      })
    return () => controller.abort()
  }, [hoatChatId, client, nonce])

  const reload = useCallback(() => {
    setState((prev) => ({ ...prev, done: false }))
    setNonce((n) => n + 1)
  }, [])

  if (!hoatChatId) {
    return null
  }

  const current = state.key === hoatChatId
  return (
    <BhytSectionView
      data={current ? state.data : null}
      loading={!current || !state.done}
      error={current ? state.error : null}
      errorCode={current ? state.errorCode : null}
      status={current ? state.status : null}
      notFoundTitle={notFoundTitle}
      onRetry={reload}
    />
  )
}
