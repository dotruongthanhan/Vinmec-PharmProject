import { Check, ChevronDown, ChevronRight, CircleHelp, Minus, TriangleAlert } from 'lucide-react'
import { Fragment, useEffect, useId, useRef, useState } from 'react'
import type { DongDanhMuc, HangCoSoBHYT } from '@/api/types'
import { Button } from '@/components/ui/button'
import { DataTable, DataTableBody, DataTableCell, DataTableHead, DataTableHeader, DataTableRow } from '@/components/ui/data-table'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'

const FACILITY_TIERS: readonly { code: HangCoSoBHYT; label: string; short: string }[] = [
  { code: 'DB_I', label: 'Hạng ĐB, I', short: 'ĐB–I' },
  { code: 'II', label: 'Hạng II', short: 'II' },
  { code: 'III_IV', label: 'Hạng III, IV', short: 'III–IV' },
  { code: 'PK_TRAM', label: 'PK, trạm', short: 'PK' },
]

interface DisplayRow {
  row: DongDanhMuc
  sources: DongDanhMuc[]
  routes: string[]
}

/** Giữ cách viết trong danh mục, dự phòng phần đầu khi ánh xạ không đủ. */
function splitCombination(row: DongDanhMuc, hoatChatId: string) {
  const names = row.ten_hoat_chat_van_ban.split('+').map((name) => name.trim())
  const matchedIndex = row.thanh_phan?.findIndex((part) => part.hoat_chat_id === hoatChatId) ?? -1
  const matched = matchedIndex >= 0 && row.thanh_phan?.length === names.length
  const index = matched ? matchedIndex : 0
  return {
    main: names[index],
    partners: names.filter((_, partIndex) => partIndex !== index),
    title: matched ? undefined : row.ten_hoat_chat_van_ban,
  }
}

/** Chỉ gộp đường dùng khi mọi thông tin chi trả và cảnh báo tương đương. */
function mergeRows(rows: DongDanhMuc[]): DisplayRow[] {
  const groups = new Map<string, DisplayRow>()
  for (const row of rows) {
    const key = JSON.stringify([
      row.phu_luc, row.stt, row.ten_hoat_chat_van_ban, row.nhom_tac_dung,
      row.ty_le_thanh_toan, row.co_ty_le_theo_nhanh, [...(row.ty_le_cac_gia_tri ?? [])].sort((a, b) => a - b),
      row.ghi_chu_nguyen_van, row.ghi_chu_dung_chung ?? [],
      (row.tieu_chi ?? []).map(({ tieu_chi_id: _id, ...criterion }) => criterion),
      row.bieu_thuc_dieu_kien,
      row.noi_dung_cho_phep === null ? null : [
        [...(row.noi_dung_cho_phep?.hang ?? [])].sort(), [...(row.noi_dung_cho_phep?.cap ?? [])].sort(),
      ],
      row.can_hoi_chan, row.khop_theo_ten, row.thanh_phan, row.thanh_phan_thieu,
      row.dang_thay_the, row.la_phoi_hop, row.trang_thai, row.do_tin_cay_trich, row.trang_pdf_vbhn15,
    ])
    const existing = groups.get(key)
    if (existing) {
      existing.sources.push(row)
      if (!existing.routes.includes(row.duong_dung_van_ban)) existing.routes.push(row.duong_dung_van_ban)
    } else {
      groups.set(key, { row, sources: [row], routes: [row.duong_dung_van_ban] })
    }
  }
  return [...groups.values()]
}

function extractBranchRates(row: DongDanhMuc): number[] {
  const supplied = (row.ty_le_cac_gia_tri ?? []).filter(Number.isFinite)
  if (supplied.length > 0) return supplied
  const found = [...(row.ghi_chu_nguyen_van ?? '').matchAll(/(\d+(?:[.,]\d+)?)\s*%/g)]
    .map((match) => Number(match[1]!.replace(',', '.'))).filter(Number.isFinite)
  if (found.length > 0) return found
  return typeof row.ty_le_thanh_toan === 'number' && Number.isFinite(row.ty_le_thanh_toan)
    ? [row.ty_le_thanh_toan] : []
}

function formatRateText(row: DongDanhMuc): string {
  if (row.co_ty_le_theo_nhanh) {
    const rates = extractBranchRates(row)
    if (rates.length === 0) return 'Theo nhánh – chưa xác định'
    const min = Math.min(...rates), max = Math.max(...rates)
    return `${min === max ? min : `${min}–${max}`}% theo nhánh`
  }
  return typeof row.ty_le_thanh_toan === 'number' && Number.isFinite(row.ty_le_thanh_toan)
    ? `${row.ty_le_thanh_toan}%` : 'Chưa xác định'
}

function FacilityLegend() {
  return <span className="grid w-28 grid-cols-4 text-center text-2xs font-normal normal-case tracking-normal text-fg-subtle">
    {FACILITY_TIERS.map((tier) => <span key={tier.code}>{tier.short}</span>)}
  </span>
}

function FacilityMarks({ row, compact }: { row: DongDanhMuc; compact: boolean }) {
  if (row.phu_luc.trim().toUpperCase() === 'II') {
    return <span className="text-xs text-fg-subtle">Không phân hạng (PL II)</span>
  }
  const tiers = row.noi_dung_cho_phep?.hang
  if (!Array.isArray(tiers)) {
    const levels = row.noi_dung_cho_phep?.cap
    return <span className="text-xs text-fg-subtle">{levels?.length ? levels.join(', ') : 'Chưa có thông tin hạng cơ sở'}</span>
  }
  return <div className="inline-flex max-w-full flex-col gap-0.5">
    {compact ? <FacilityLegend /> : null}
    <span className="grid w-28 grid-cols-4">
      {FACILITY_TIERS.map((tier) => {
        const allowed = tiers.includes(tier.code)
        const Icon = allowed ? Check : Minus
        return <span key={tier.code} role="img" aria-label={`${tier.label}: ${allowed ? 'được dùng' : 'không dùng'}`} className={`flex justify-center ${allowed ? 'text-success-fg' : 'text-fg-subtle'}`}>
          <Icon className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
        </span>
      })}
    </span>
  </div>
}

function MappingIndicator({ row }: { row: DongDanhMuc }) {
  const pending = row.thanh_phan?.some((part) => part.do_tin_cay_anh_xa === 'can_duyet')
  const missing = row.thanh_phan_thieu?.length > 0
  if (!row.khop_theo_ten && !pending && !missing) return null
  const label = [row.khop_theo_ten ? 'Khớp theo tên; Ánh xạ hoạt chất chờ duyệt' : pending ? 'Ánh xạ hoạt chất chờ duyệt' : '', missing ? `Ánh xạ hoạt chất chưa đủ. Thành phần chưa ánh xạ: ${row.thanh_phan_thieu.join(', ')}` : ''].filter(Boolean).join('. ')
  return <TooltipProvider><Tooltip>
    <TooltipTrigger asChild>
      <button type="button" aria-label={label} className="inline-flex size-5 shrink-0 items-center justify-center rounded-sm text-neutral-fg">
        <CircleHelp className="size-3.5" aria-hidden="true" />
      </button>
    </TooltipTrigger>
    <TooltipContent>{label}</TooltipContent>
  </Tooltip></TooltipProvider>
}

function RowDetails({ entry, showGroup }: { entry: DisplayRow; showGroup: boolean }) {
  const { row, sources } = entry
  return <div className="flex min-w-0 flex-col gap-2 text-sm [overflow-wrap:anywhere]">
    {showGroup && row.nhom_tac_dung ? <div className="text-xs text-fg-muted"><p className="font-medium">Nhóm tác dụng</p><p>{row.nhom_tac_dung}</p></div> : null}
    {row.ghi_chu_nguyen_van?.trim() ? <blockquote className="min-w-0 rounded-sm border-l-2 border-line-strong bg-surface-muted px-3 py-2 leading-relaxed whitespace-pre-wrap">{row.ghi_chu_nguyen_van}</blockquote> : null}
    {row.tieu_chi?.length > 0 ? <ul aria-label="Tiêu chí điều kiện" className="list-disc space-y-1 pl-4 text-xs text-fg-muted">
      {row.tieu_chi.map((criterion) => <li key={criterion.tieu_chi_id}>{criterion.mo_ta}</li>)}
    </ul> : null}
    {row.ghi_chu_dung_chung?.length ? <div className="text-xs text-fg-muted"><p className="font-medium">Ghi chú dùng chung</p><ul className="list-disc pl-4">{row.ghi_chu_dung_chung.map((note, index) => <li key={index} className="whitespace-pre-wrap">{note}</li>)}</ul></div> : null}
    {row.khop_theo_ten ? <p className="text-xs text-fg-muted">Khớp theo tên; ánh xạ hoạt chất chờ duyệt.</p> : null}
    {row.can_hoi_chan ? <p className="text-xs text-warning-fg">Phải hội chẩn trước khi dùng (trừ cấp cứu)</p> : null}
    <p className="font-mono text-xs text-fg-subtle">{sources.map((source) => source.dong_id).join('; ')}</p>
    <p className="text-xs text-fg-subtle">Độ tin cậy trích: {row.do_tin_cay_trich}{row.trang_pdf_vbhn15 != null ? ` · trang ${row.trang_pdf_vbhn15}` : ''}</p>
  </div>
}

/** Bảng theo bề rộng thực của khối, dùng chung ở trang thuốc và trang BHYT. */
export function BhytTable({ rows, label, hoatChatId, combination = false, compact: compactOverride }: {
  rows: DongDanhMuc[]
  label: string
  hoatChatId: string
  combination?: boolean
  compact?: boolean
}) {
  const [showAll, setShowAll] = useState(false)
  const [openRows, setOpenRows] = useState<Set<string>>(() => new Set())
  const [width, setWidth] = useState(1000)
  const container = useRef<HTMLDivElement>(null)
  const id = useId()
  useEffect(() => {
    const element = container.current
    if (!element || compactOverride !== undefined) return
    setWidth(element.getBoundingClientRect().width)
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => { if (entry) setWidth(entry.contentRect.width) })
    observer.observe(element)
    return () => observer.disconnect()
  }, [compactOverride])
  const compact = compactOverride ?? width < 720
  const showGroup = !compact && width >= 1000
  const groupInDetails = !compact && !showGroup
  const columnCount = compact ? 2 : 7 + Number(combination) + Number(showGroup)
  const merged = mergeRows(rows)
  const collapsible = combination && merged.length > 5
  const visible = collapsible && !showAll ? merged.slice(0, 5) : merged
  const headClass = 'px-2 py-2 text-2xs uppercase tracking-wide whitespace-nowrap'
  const cellClass = 'min-w-0 px-2 py-2 [overflow-wrap:anywhere]'
  return <div ref={container} className="flex min-w-0 flex-col gap-2">
    <h3 id={`${id}-heading`} className="text-2xs font-semibold uppercase tracking-wide text-fg-subtle">{label}</h3>
    <DataTable id={`${id}-table`} aria-label={label} className="table-fixed" wrapperClassName="min-w-0">
      <DataTableHeader><DataTableRow>
        {compact ? <>
          <DataTableHead className={`${headClass} w-[60%]`}>Thuốc</DataTableHead>
          <DataTableHead align="right" className={headClass}>Tỷ lệ · Nơi được dùng</DataTableHead>
        </> : <>
          <DataTableHead className={`${headClass} w-[60px]`}>Phụ lục</DataTableHead>
          <DataTableHead align="right" className={`${headClass} w-11`}>STT</DataTableHead>
          <DataTableHead className={`${headClass} ${combination ? 'w-[14%]' : 'w-[30%]'}`}>{combination ? 'Hoạt chất tra' : 'Hoạt chất (tên trong danh mục)'}</DataTableHead>
          {combination ? <DataTableHead className={`${headClass} w-[17%]`}>Phối hợp với</DataTableHead> : null}
          {showGroup ? <DataTableHead className={`${headClass} w-[13%]`}>Nhóm tác dụng</DataTableHead> : null}
          <DataTableHead className={`${headClass} w-24`}>Đường dùng</DataTableHead>
          <DataTableHead className={`${headClass} w-32`}>Nơi được dùng<FacilityLegend /></DataTableHead>
          <DataTableHead align="right" className={`${headClass} w-24`}>Tỷ lệ</DataTableHead>
          <DataTableHead className={headClass}>Điều kiện</DataTableHead>
        </>}
      </DataTableRow></DataTableHeader>
      <DataTableBody>
        {visible.map((entry, index) => {
          const { row } = entry
          const key = row.dong_id
          const expanded = openRows.has(key)
          const expandable = Boolean(row.ghi_chu_nguyen_van?.trim() || row.tieu_chi?.length || row.ghi_chu_dung_chung?.length || row.khop_theo_ten || groupInDetails && row.nhom_tac_dung)
          const position = `PL ${row.phu_luc} · ${row.stt}`
          const parts = combination ? splitCombination(row, hoatChatId) : null
          const firstInGroup = row.nhom_tac_dung !== visible[index - 1]?.row.nhom_tac_dung
          const detailsId = `${id}-details-${index}`
          const toggleLabel = `${expanded ? 'Thu gọn' : 'Xem'} điều kiện ${position} · ${row.ten_hoat_chat_van_ban}`
          const toggle = expandable ? <TooltipProvider><Tooltip><TooltipTrigger asChild><button type="button" aria-label={toggleLabel} aria-expanded={expanded} aria-controls={detailsId}
            onClick={() => setOpenRows((previous) => { const next = new Set(previous); if (next.has(key)) next.delete(key); else next.add(key); return next })}
            className="inline-flex size-7 shrink-0 items-center justify-center rounded-sm text-primary hover:bg-primary-soft">
            {expanded ? <ChevronDown className="size-4" aria-hidden="true" /> : <ChevronRight className="size-4" aria-hidden="true" />}
          </button></TooltipTrigger><TooltipContent>{toggleLabel}</TooltipContent></Tooltip></TooltipProvider> : null
          const consultation = row.can_hoi_chan ? <TriangleAlert role="img" aria-label="Phải hội chẩn trước khi dùng (trừ cấp cứu)" className="size-3.5 shrink-0 text-warning-fg" /> : null
          return <Fragment key={key}>
            <DataTableRow>
              {!compact ? <>
                <DataTableCell className={`${cellClass} font-mono text-xs text-fg-subtle tabular-nums whitespace-nowrap`}>{row.phu_luc}</DataTableCell>
                <DataTableCell align="right" className={`${cellClass} font-mono text-xs text-fg-subtle whitespace-nowrap`}>{row.stt}</DataTableCell>
              </> : null}
              <DataTableCell className={cellClass}>
                <div className="flex min-w-0 items-start gap-1"><span title={parts?.title} className="min-w-0 font-medium">{parts ? parts.main : row.ten_hoat_chat_van_ban}</span><MappingIndicator row={row} />{compact ? consultation : null}</div>
                {compact ? <p className="mt-0.5 text-xs text-fg-subtle">PL {row.phu_luc} · STT {row.stt} · {entry.routes.join('; ')}</p> : null}
                {compact && parts?.partners.length ? <p className="mt-0.5 text-xs text-fg-muted">Phối hợp với: {parts.partners.join('; ')}</p> : null}
                {compact && row.nhom_tac_dung && firstInGroup ? <p title={row.nhom_tac_dung} className="mt-0.5 line-clamp-2 text-xs text-fg-muted">{row.nhom_tac_dung}</p> : null}
                {row.dang_thay_the && row.thanh_phan?.length ? <p className="text-xs text-fg-muted">Một trong các dạng: {row.thanh_phan.map((part) => part.ten).join('; ')}</p> : null}
              </DataTableCell>
              {!compact && parts ? <DataTableCell title={parts.title} className={cellClass}>{parts.partners.map((name, partIndex) => <div key={partIndex}>{name}</div>)}</DataTableCell> : null}
              {showGroup ? <DataTableCell className={cellClass}>{row.nhom_tac_dung && firstInGroup ? <p title={row.nhom_tac_dung} className="line-clamp-2 text-xs text-fg-muted">{row.nhom_tac_dung}</p> : null}</DataTableCell> : null}
              {!compact ? <DataTableCell className={cellClass}>{entry.routes.join('; ')}</DataTableCell> : null}
              {!compact ? <DataTableCell className={cellClass}><FacilityMarks row={row} compact={false} /></DataTableCell> : null}
              <DataTableCell align="right" className={cellClass}>
                <p className="font-medium">{formatRateText(row)}</p>
                {compact ? <div className="mt-1 flex flex-col items-end gap-1"><FacilityMarks row={row} compact />{toggle}</div> : null}
              </DataTableCell>
              {!compact ? <DataTableCell className={cellClass}>
                {expandable || row.can_hoi_chan ? <div className="flex min-w-0 items-center gap-1">
                  <span className="min-w-0 flex-1 truncate text-xs text-fg-muted">{row.ghi_chu_nguyen_van?.trim() || (row.tieu_chi?.length ? 'Có tiêu chí' : row.ghi_chu_dung_chung?.length ? 'Có ghi chú dùng chung' : row.khop_theo_ten ? 'Khớp theo tên' : '—')}</span>{consultation}{toggle}
                </div> : '—'}
              </DataTableCell> : null}
            </DataTableRow>
            {expanded && expandable ? <DataTableRow id={detailsId} className="hover:bg-surface"><DataTableCell colSpan={columnCount} className="p-3"><RowDetails entry={entry} showGroup={groupInDetails} /></DataTableCell></DataTableRow> : null}
          </Fragment>
        })}
      </DataTableBody>
    </DataTable>
    {collapsible ? <Button variant="ghost" size="sm" aria-expanded={showAll} aria-controls={`${id}-table`} onClick={() => setShowAll((previous) => !previous)} className="self-start">
      {showAll ? 'Thu gọn phối hợp' : `Xem thêm ${merged.length - 5} dòng`}
    </Button> : null}
  </div>
}
