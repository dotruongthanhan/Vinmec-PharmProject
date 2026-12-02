import { CircleCheck, CircleHelp, Info, TriangleAlert, X } from 'lucide-react'
import { useCallback, useEffect, useId, useState } from 'react'
import { ApiError, apiClient } from '@/api/index'
import type { ReviewApiClient } from '@/api/index'
import type { DongDanhMuc, HangCoSoBHYT, TraCuuBHYT, VanBanBHYT } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { InlineAlert } from '@/components/ui/inline-alert'
import { Skeleton } from '@/components/ui/skeleton'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/features/states/StateViews'

const DEFAULT_LEGAL_BASIS = 'Thông tư 20/2022/TT-BYT'
const DEFAULT_DISCLAIMER = 'Thông tin tham khảo theo văn bản, không thay giám định của BHXH.'
const RATE_NOTE_TEXT = 'chưa tính mức hưởng của thẻ'

const FACILITY_TIERS: readonly { code: HangCoSoBHYT; label: string }[] = [
  { code: 'DB_I', label: 'Hạng ĐB, I' },
  { code: 'II', label: 'Hạng II' },
  { code: 'III_IV', label: 'Hạng III, IV' },
  { code: 'PK_TRAM', label: 'PK, trạm' },
]

function formatLegalBasis(vanBan: VanBanBHYT | null | undefined): string {
  const soHieu = vanBan?.so_hieu?.trim()
  if (!soHieu) return DEFAULT_LEGAL_BASIS
  if (/^thông tư\b/i.test(soHieu)) return soHieu
  if (/TT-/i.test(soHieu)) return `Thông tư ${soHieu}`
  return soHieu
}

function extractBranchRates(row: DongDanhMuc): number[] {
  if (Array.isArray(row.ty_le_cac_gia_tri) && row.ty_le_cac_gia_tri.length > 0) {
    const valid = row.ty_le_cac_gia_tri.filter(
      (value): value is number => typeof value === 'number' && Number.isFinite(value),
    )
    if (valid.length > 0) return valid
  }
  if (row.ghi_chu_nguyen_van) {
    const found: number[] = []
    for (const match of row.ghi_chu_nguyen_van.matchAll(/(\d+(?:[.,]\d+)?)\s*%/g)) {
      const raw = match[1]
      if (!raw) continue
      const parsed = Number(raw.replace(',', '.'))
      if (Number.isFinite(parsed) && !found.includes(parsed)) {
        found.push(parsed)
      }
    }
    if (found.length > 0) return found
  }
  if (typeof row.ty_le_thanh_toan === 'number' && Number.isFinite(row.ty_le_thanh_toan)) {
    return [row.ty_le_thanh_toan]
  }
  return []
}

function formatRateText(row: DongDanhMuc): string {
  if (row.co_ty_le_theo_nhanh) {
    const rates = extractBranchRates(row)
    if (rates.length > 0) {
      return `Tỷ lệ theo chỉ định: ${rates.map((rate) => `${rate} %`).join(', ')} – xem điều kiện`
    }
    return 'Tỷ lệ theo chỉ định – xem điều kiện'
  }
  if (typeof row.ty_le_thanh_toan === 'number' && Number.isFinite(row.ty_le_thanh_toan)) {
    return `Tỷ lệ thanh toán của thuốc: ${row.ty_le_thanh_toan} %`
  }
  return 'Tỷ lệ thanh toán của thuốc: chưa xác định – xem điều kiện'
}

function needsPharmacistReview(row: DongDanhMuc): boolean {
  const status = (row.trang_thai ?? '').toLowerCase()
  const trust = (row.do_tin_cay_trich ?? '').toLowerCase()
  return (
    status === 'cho_duoc_si_duyet' ||
    status === 'chua_duoc_si_duyet' ||
    trust === 'html_thu_cap_chua_doi_chieu'
  )
}

function needsMappingReview(row: DongDanhMuc): boolean {
  if (row.khop_theo_ten) return true
  if (!Array.isArray(row.thanh_phan)) return false
  return row.thanh_phan.some((part) => part.do_tin_cay_anh_xa === 'can_duyet')
}

function BhytRowCard({
  row,
  isCombinationGroup,
}: {
  row: DongDanhMuc
  isCombinationGroup: boolean
}) {
  const isPhuLuc2 = (row.phu_luc ?? '').trim().toUpperCase() === 'II'
  const hangList = row.noi_dung_cho_phep?.hang
  const capList = row.noi_dung_cho_phep?.cap
  const allowedTiers = !isPhuLuc2 && Array.isArray(hangList) ? hangList : null
  const allowedLevels = !isPhuLuc2 && !allowedTiers && Array.isArray(capList) ? capList : null

  const isAlternativeForms = Boolean(row.dang_thay_the)
  const showCombination = isCombinationGroup || row.la_phoi_hop
  const parts = Array.isArray(row.thanh_phan) ? row.thanh_phan : []
  const missingParts = Array.isArray(row.thanh_phan_thieu)
    ? row.thanh_phan_thieu.map((name) => name.trim()).filter(Boolean)
    : []
  const hasMissingParts = missingParts.length > 0
  const criteria = Array.isArray(row.tieu_chi) ? row.tieu_chi : []
  const conditionText = row.ghi_chu_nguyen_van?.trim() ?? ''

  const showUnverified = needsPharmacistReview(row)
  const showMappingPending = needsMappingReview(row)
  const hasBadges = row.can_hoi_chan || showUnverified || showMappingPending || hasMissingParts

  const locationParts = [`Phụ lục ${row.phu_luc}`, `STT ${row.stt}`]
  if (row.trang_pdf_vbhn15 !== null && row.trang_pdf_vbhn15 !== undefined) {
    locationParts.push(`trang ${row.trang_pdf_vbhn15}`)
  }

  return (
    <li className="flex min-w-0 flex-col gap-2.5 rounded-md border border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="font-mono text-xs text-fg-subtle tabular-nums">
          {locationParts.join(' · ')}
        </span>
        {row.nhom_tac_dung ? (
          <span className="min-w-0 break-words text-xs text-fg-subtle">{row.nhom_tac_dung}</span>
        ) : null}
      </div>

      <div className="flex min-w-0 flex-col gap-1">
        <p className="min-w-0 break-words text-sm font-semibold text-fg">
          {row.ten_hoat_chat_van_ban}
        </p>
        {isAlternativeForms && parts.length > 0 ? (
          <p className="min-w-0 break-words text-xs text-fg-muted">
            <span className="font-medium text-fg-subtle">Một trong các dạng: </span>
            <span className="text-fg">{parts.map((part) => part.ten).join('; ')}</span>
          </p>
        ) : null}
        {!isAlternativeForms && showCombination ? (
          <p className="min-w-0 break-words text-xs text-fg-muted">
            <span className="font-medium text-fg-subtle">Thành phần: </span>
            <span className="text-fg">
              {parts.length > 0
                ? parts.map((part) => part.ten).join(' + ')
                : row.ten_hoat_chat_van_ban}
            </span>
          </p>
        ) : null}
        {hasMissingParts ? (
          <p className="min-w-0 break-words text-xs text-fg-muted">
            <span className="font-medium text-fg-subtle">Thành phần chưa nhận diện: </span>
            <span className="text-fg">{missingParts.join(', ')}</span>
          </p>
        ) : null}
      </div>

      <p className="min-w-0 break-words text-sm text-fg">
        <span className="text-xs font-medium text-fg-subtle">Đường dùng: </span>
        <span className="font-medium">{row.duong_dung_van_ban}</span>
      </p>

      {allowedTiers !== null ? (
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-xs font-medium text-fg-subtle">Cơ sở được dùng:</span>
          <ul className="flex flex-wrap gap-1.5" aria-label="Cơ sở được dùng">
            {FACILITY_TIERS.map((tier) => {
              const allowed = allowedTiers.includes(tier.code)
              return (
                <li key={tier.code} className="max-w-full">
                  <Badge
                    tone={allowed ? 'success' : 'neutral'}
                    variant={allowed ? 'soft' : 'outline'}
                    icon={
                      allowed ? (
                        <CircleCheck strokeWidth={1.75} />
                      ) : (
                        <X strokeWidth={1.75} />
                      )
                    }
                    className="max-w-full whitespace-normal text-left"
                  >
                    <span>
                      {tier.label}: {allowed ? 'Được dùng' : 'Không dùng'}
                    </span>
                  </Badge>
                </li>
              )
            })}
          </ul>
        </div>
      ) : allowedLevels && allowedLevels.length > 0 ? (
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-xs font-medium text-fg-subtle">Cơ sở được dùng:</span>
          <ul className="flex flex-wrap gap-1.5" aria-label="Cơ sở được dùng">
            {allowedLevels.map((level) => (
              <li key={level} className="max-w-full">
                <Badge
                  tone="success"
                  variant="soft"
                  icon={<CircleCheck strokeWidth={1.75} />}
                  className="max-w-full whitespace-normal text-left"
                >
                  <span>{level}: Được dùng</span>
                </Badge>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-col gap-0.5">
        <p className="min-w-0 break-words text-sm font-medium text-fg tabular-nums">
          {formatRateText(row)}
        </p>
        <p className="text-xs text-fg-subtle">{RATE_NOTE_TEXT}</p>
      </div>

      <div className="flex min-w-0 flex-col gap-1">
        <span className="text-xs font-medium text-fg-subtle">Điều kiện:</span>
        {conditionText ? (
          <blockquote className="min-w-0 rounded-sm border-l-2 border-line-strong bg-surface-muted px-3 py-2 text-sm leading-relaxed whitespace-pre-wrap break-words text-fg">
            {row.ghi_chu_nguyen_van}
          </blockquote>
        ) : (
          <p className="text-sm text-fg-muted">Không có điều kiện riêng</p>
        )}
        {criteria.length > 0 ? (
          <ul className="mt-1 flex min-w-0 list-disc flex-col gap-1 pl-4 text-xs text-fg-muted">
            {criteria.map((item) => (
              <li key={item.tieu_chi_id} className="break-words">
                {item.mo_ta}
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      {hasBadges ? (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          {row.can_hoi_chan ? (
            <Badge
              tone="warning"
              variant="soft"
              icon={<TriangleAlert strokeWidth={1.75} />}
              className="max-w-full whitespace-normal text-left"
            >
              Phải hội chẩn trước khi dùng (trừ cấp cứu)
            </Badge>
          ) : null}
          {showUnverified ? (
            <Badge
              tone="neutral"
              variant="soft"
              icon={<Info strokeWidth={1.75} />}
              className="max-w-full whitespace-normal text-left"
            >
              Dữ liệu chưa được dược sĩ duyệt
            </Badge>
          ) : null}
          {showMappingPending ? (
            <Badge
              tone="neutral"
              variant="soft"
              icon={<CircleHelp strokeWidth={1.75} />}
              className="max-w-full whitespace-normal text-left"
            >
              Ánh xạ hoạt chất chờ duyệt
            </Badge>
          ) : null}
          {hasMissingParts ? (
            <Badge
              tone="neutral"
              variant="soft"
              icon={<CircleHelp strokeWidth={1.75} />}
              className="max-w-full whitespace-normal text-left"
            >
              Ánh xạ hoạt chất chưa đủ
            </Badge>
          ) : null}
        </div>
      ) : null}
    </li>
  )
}

export interface BhytSectionViewProps {
  data: TraCuuBHYT | null
  loading: boolean
  error: string | null
  errorCode?: string | null
  status?: number | null
  notFoundTitle?: string
  onRetry?: () => void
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

            {donChat.length > 0 ? (
              <div className="flex min-w-0 flex-col gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-fg-subtle">
                  Đơn chất ({donChat.length})
                </h3>
                <ul className="flex min-w-0 flex-col gap-2.5">
                  {donChat.map((row) => (
                    <BhytRowCard key={row.dong_id} row={row} isCombinationGroup={false} />
                  ))}
                </ul>
              </div>
            ) : null}

            {phoiHop.length > 0 ? (
              <div className="flex min-w-0 flex-col gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-fg-subtle">
                  Phối hợp ({phoiHop.length})
                </h3>
                <ul className="flex min-w-0 flex-col gap-2.5">
                  {phoiHop.map((row) => (
                    <BhytRowCard key={row.dong_id} row={row} isCombinationGroup />
                  ))}
                </ul>
              </div>
            ) : null}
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
