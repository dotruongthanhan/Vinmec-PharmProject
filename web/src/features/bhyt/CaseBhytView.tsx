import { CircleCheck, CircleHelp, CircleX, Info, TriangleAlert } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import type { KetQuaBHYTCa, KetQuaDongBHYT, NutKetQua } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import type { SemanticTone } from '@/lib/severity'

function conclusionTone(result: KetQuaDongBHYT): SemanticTone {
  if (result.du_lieu_chua_duyet) return 'neutral'
  switch (result.ket_luan) {
    case 'dat': return 'success'
    case 'can_xem': return 'warning'
    case 'khong_du_du_lieu': return 'missing'
    default: return 'neutral'
  }
}

function UnreviewedMarker() {
  return (
    <span role="img" aria-label="Dữ liệu chưa được dược sĩ duyệt" title="Dữ liệu chưa được dược sĩ duyệt" className="inline-flex shrink-0 text-fg-subtle">
      <Info className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
    </span>
  )
}

/** Nhãn tĩnh dưới tên thuốc, không can thiệp thao tác mở dòng. */
export function BhytLineBadge({ result, reason = 'Chưa có kết quả BHYT cho dòng thuốc này' }: {
  result?: KetQuaDongBHYT | null
  reason?: string | null
}) {
  if (result?.ket_luan === 'khong_ap_dung') return null
  if (!result) return <span className="text-xs font-normal text-fg-subtle" title={reason ?? undefined} aria-label={`BHYT: ${reason ?? 'chưa có kết quả'}`}>—</span>
  let label: string
  switch (result.ket_luan) {
    case 'dat':
      label = `BHYT${result.ty_le_thanh_toan !== null ? ` ${result.ty_le_thanh_toan}%` : ''} · đủ điều kiện ghi trong DM`
      break
    case 'can_xem': label = 'BHYT · chưa đạt điều kiện'; break
    case 'khong_du_du_lieu':
      label = `BHYT · chưa đủ bằng chứng${result.ty_le_neu_dat !== null ? ` · nếu đạt ${result.ty_le_neu_dat}%` : ''}`
      break
    case 'ngoai_danh_muc': label = 'Ngoài danh mục BHYT'; break
  }
  return (
    <Badge tone={conclusionTone(result)} variant="soft" title={result.tom_tat} className="max-w-full items-start rounded-sm whitespace-normal text-left font-normal">
      <span className="min-w-0 break-words">{label}</span>
      {result.du_lieu_chua_duyet ? <UnreviewedMarker /> : null}
    </Badge>
  )
}

const NODE_STATUS = {
  dat: { text: 'Đạt', icon: CircleCheck, tone: 'success' },
  khong_dat: { text: 'Không đạt', icon: CircleX, tone: 'warning' },
  khong_du_du_lieu: { text: 'Chưa có dữ liệu', icon: CircleHelp, tone: 'missing' },
  can_duoc_si_xem: { text: 'Cần dược sĩ xem', icon: TriangleAlert, tone: 'warning' },
} as const

function operatorText(node: NutKetQua): string {
  switch (node.phep) {
    case 'tat_ca': return 'Cần tất cả'
    case 'mot_trong': return 'Chỉ cần một'
    case 'mien_khi': return `Bắt buộc: ${node.con[1]?.tieu_chi?.mo_ta ?? 'điều kiện bắt buộc'}; được miễn khi: ${node.con[0]?.tieu_chi?.mo_ta ?? 'thỏa căn cứ miễn'}`
    case 'chi_ap_dung_tai': return 'Chỉ áp dụng tại cơ sở nêu trong ghi chú nguyên văn'
    case 'tieu_chi': return 'Tiêu chí'
  }
}

function BranchScope({ value }: { value: NutKetQua['noi_dung'] }) {
  const tiers: Record<string, string> = { DB_I: 'Hạng ĐB, I', II: 'Hạng II', III_IV: 'Hạng III, IV', PK_TRAM: 'PK, trạm' }
  const types: Record<string, string> = {
    da_khoa: 'Đa khoa', ung_buou: 'Ung bướu', tam_than: 'Tâm thần',
    lao_benh_phoi: 'Lao và bệnh phổi', lao_khoa: 'Lao', nhi: 'Nhi', phu_san: 'Phụ sản',
  }
  const hang = Array.isArray(value?.hang) ? value.hang.filter((item): item is string => typeof item === 'string') : []
  const loai = Array.isArray(value?.loai_benh_vien) ? value.loai_benh_vien.filter((item): item is string => typeof item === 'string') : []
  if (hang.length === 0 && loai.length === 0) return null
  return (
    <div className="flex flex-col gap-1 text-fg-muted">
      <p className="font-medium">Nhánh này chỉ áp dụng tại</p>
      {hang.length > 0 ? <p>{hang.map((item) => tiers[item] ?? item).join('; ')}</p> : null}
      {loai.length > 0 ? <p>Loại bệnh viện: {loai.map((item, index) => {
        const label = Object.hasOwn(types, item) ? types[item] : undefined
        return <span key={`${item}-${index}`} title={label ? undefined : item}>{index > 0 ? '; ' : ''}{label ?? 'Loại khác'}</span>
      })}</p> : null}
    </div>
  )
}

function ResultNode({ node, unreviewed, roleLabel }: { node: NutKetQua; unreviewed: boolean; roleLabel?: string }) {
  const status = NODE_STATUS[node.trang_thai]
  const Icon = status.icon
  const heading = (
    <span className="inline-flex min-w-0 flex-wrap items-center gap-2">
      {roleLabel ? <span className="font-semibold text-fg">{roleLabel}</span> : null}
      <span className="font-medium text-fg">{operatorText(node)}</span>
      <Badge tone={unreviewed ? 'neutral' : status.tone} icon={<Icon strokeWidth={1.75} />} className="whitespace-normal text-left">{status.text}</Badge>
    </span>
  )
  const body = (
    <div className="flex min-w-0 flex-col gap-2 pt-2">
      <BranchScope value={node.noi_dung} />
      {node.tieu_chi?.mo_ta ? <p>{node.tieu_chi.mo_ta}</p> : null}
      {node.giai_thich ? <p className="text-fg-muted">{node.giai_thich}</p> : null}
      {node.bang_chung.length > 0 ? (
        <ul aria-label="Bằng chứng" className="flex list-disc flex-col gap-1 pl-4 text-fg-muted">
          {node.bang_chung.map((item, index) => (
            <li key={`${item.ban_ghi_id ?? item.loai}-${index}`}>
              {item.mo_ta}
              {item.sau_khi_dung ? <Badge tone="neutral" className="ml-2 whitespace-normal">có sau khi dùng</Badge> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {node.con.length > 0 ? (
        <ul className="flex min-w-0 flex-col gap-3 border-l border-line pl-3">
          {node.con.map((child, index) => (
            <ResultNode key={`${child.tieu_chi?.tieu_chi_id ?? child.phep}-${index}`} node={child} unreviewed={unreviewed}
              roleLabel={node.phep === 'mien_khi' ? index === 0 ? 'Căn cứ miễn' : 'Điều kiện bắt buộc' : undefined} />
          ))}
        </ul>
      ) : null}
    </div>
  )
  return (
    <li className="min-w-0 [overflow-wrap:anywhere]">
      {node.con.length > 0 || node.ngoai_pham_vi ? (
        <details open={node.ngoai_pham_vi ? undefined : true}>
          <summary className="min-h-7 cursor-pointer rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
            {heading}
            {node.ngoai_pham_vi ? <span className="block text-fg-subtle">Không áp dụng tại cơ sở này</span> : null}
          </summary>
          {body}
        </details>
      ) : <>{heading}{body}</>}
    </li>
  )
}

function CatalogQuote({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false)
  const quoteId = useId()
  const long = text.length > 400
  return (
    <div className="flex min-w-0 flex-col items-start gap-1">
      <blockquote id={quoteId} className={cn('w-full border-l-2 border-line-strong pl-3 text-sm whitespace-pre-wrap [overflow-wrap:anywhere] text-fg-muted', long && !expanded && 'line-clamp-6')}>{text}</blockquote>
      {long ? <Button variant="ghost" size="sm" aria-expanded={expanded} aria-controls={quoteId} onClick={() => setExpanded(!expanded)}>{expanded ? 'Thu gọn ghi chú' : 'Xem toàn bộ ghi chú'}</Button> : null}
    </div>
  )
}

/** Chi tiết đối chiếu theo ca, đặt sau các nhận định lâm sàng của dòng thuốc. */
export function BhytLineDetails({ result, caseResult }: {
  result: KetQuaDongBHYT
  caseResult: KetQuaBHYTCa
}) {
  const headingId = useId()
  const treeHeadingId = useId()
  if (result.ket_luan === 'khong_ap_dung') {
    return <section aria-label="Điều kiện thanh toán BHYT" className="border-t border-line pt-4 text-sm text-fg-muted"><p>{result.tom_tat}</p></section>
  }
  const catalog = result.dong_danh_muc
  const firstId = result.hoat_chat_ids[0]
  return (
    <section aria-labelledby={headingId} className="flex min-w-0 flex-col gap-3 border-t border-line pt-4 text-sm [overflow-wrap:anywhere]">
      <h3 id={headingId} className="text-base font-semibold text-fg">Điều kiện thanh toán BHYT</h3>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={conclusionTone(result)} className="max-w-full whitespace-normal text-left">{result.nhan_hien_thi}</Badge>
        {result.ket_luan === 'dat' && result.ty_le_thanh_toan !== null ? (
          <span className="text-fg-muted">{result.ty_le_thanh_toan}% · chưa tính mức hưởng của thẻ</span>
        ) : null}
        {result.du_lieu_chua_duyet ? <Badge tone="neutral"><UnreviewedMarker />dữ liệu chưa duyệt</Badge> : null}
      </div>
      <p className="text-fg">{result.tom_tat}</p>
      {catalog ? (
        <div className="flex min-w-0 flex-col gap-2">
          <p className="text-xs text-fg-subtle">Phụ lục {catalog.phu_luc} · STT {catalog.stt} · {catalog.duong_dung_van_ban}</p>
          {catalog.ghi_chu_nguyen_van ? <CatalogQuote key={catalog.dong_id} text={catalog.ghi_chu_nguyen_van} /> : null}
        </div>
      ) : null}
      {result.cay_ket_qua ? (
        <section aria-labelledby={treeHeadingId} className="flex min-w-0 flex-col gap-2">
          <h4 id={treeHeadingId} className="font-semibold text-fg">Cây kết quả</h4>
          <ul className="flex min-w-0 flex-col gap-3"><ResultNode node={result.cay_ket_qua} unreviewed={result.du_lieu_chua_duyet} /></ul>
        </section>
      ) : null}
      {result.dong_ung_vien.length > 0 ? (
        <div className="flex flex-col gap-1">
          <p className="font-medium text-fg">Dòng danh mục ứng viên</p>
          <ul className="list-disc pl-4 text-fg-muted">{result.dong_ung_vien.map((id) => <li key={id} className="font-mono text-xs">{id}</li>)}</ul>
        </div>
      ) : null}
      {result.luu_y.length > 0 ? <ul aria-label="Lưu ý BHYT" className="list-disc pl-4 text-fg-muted">{result.luu_y.map((text, index) => <li key={index}>{text}</li>)}</ul> : null}
      <footer className="flex flex-col gap-1 text-xs text-fg-subtle">
        <p>Cơ sở: {caseResult.co_so.ten_hien_thi}</p>
        <p>Căn cứ: {caseResult.van_ban.so_hieu}</p>
        <p>{caseResult.mien_tru}</p>
        {caseResult.bi_cat ? <p>Chỉ đối chiếu 60 dòng thuốc đầu tiên của ca.</p> : null}
      </footer>
      {firstId ? <Link to={`/app/bhyt/${encodeURIComponent(firstId)}`} className="min-h-7 self-start rounded-sm text-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">Tra cứu BHYT của hoạt chất</Link> : null}
    </section>
  )
}
