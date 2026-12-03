import type { ChiSo, GuiPhanHoi, NhanDinh, TrangThaiAI } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { AiFindingsSection } from '@/features/findings/AiFindingsSection'
import { FactorsFindingsTable } from '@/features/findings/FactorsFindingsTable'
import type { FactorIndex } from '@/lib/orderDetail'
import type { EvidenceTarget, FeedbackDraft } from '@/lib/uiTypes'
import type { UnifiedLineStatusCode, UnifiedOrderLine } from '@/lib/unifiedOrderLines'
import { LINE_DECISION_LABELS } from '@/state/useLineDecisions'
import type { LineDecision } from '@/state/useLineDecisions'
import { InfoRows } from './DetailSections'
import type { InfoItem } from './DetailSections'

const STATUS_BADGE_TONE: Record<
  UnifiedLineStatusCode,
  'warning' | 'success' | 'missing' | 'neutral'
> = {
  cho_duyet: 'warning',
  dang_dung: 'success',
  dang_cho: 'missing',
  dung_xong: 'neutral',
  da_huy: 'neutral',
}

const MISSING = 'Chưa ghi nhận'

export interface OrderLineExpandedPanelProps {
  caId: string
  line: UnifiedOrderLine
  attention: readonly NhanDinh[]
  passed: readonly NhanDinh[]
  aiItems?: readonly NhanDinh[]
  aiTrangThai?: TrangThaiAI
  chiSo: readonly ChiSo[]
  nhomLyDo: readonly string[]
  feedbackDrafts: Readonly<Record<string, FeedbackDraft>>
  onFeedbackDraftChange: (nhanDinhId: string, draft: FeedbackDraft) => void
  isFeedbackSubmitting: (caId: string, id: string) => boolean
  getFeedbackError: (caId: string, id: string) => string | null
  onSubmitFeedback: (caId: string, payload: GuiPhanHoi) => Promise<boolean>
  onClearFeedbackError: (caId: string, id: string) => void
  onOpenEvidence: (target: EvidenceTarget, trigger: HTMLButtonElement) => void
  onAskAboutFinding: (finding: NhanDinh) => void
  onOpenFactorInReviewTab?: (factor: FactorIndex) => void
  lineDecision?: LineDecision
}

/** Ngăn mở rộng của 1 dòng thuốc: hiển thị metadata y lệnh và toàn bộ nhận định của thuốc đó. */
export function OrderLineExpandedPanel({
  caId,
  line,
  attention,
  passed,
  aiItems,
  aiTrangThai,
  chiSo,
  nhomLyDo,
  feedbackDrafts,
  onFeedbackDraftChange,
  isFeedbackSubmitting,
  getFeedbackError,
  onSubmitFeedback,
  onClearFeedbackError,
  onOpenEvidence,
  onAskAboutFinding,
  onOpenFactorInReviewTab,
  lineDecision,
}: OrderLineExpandedPanelProps) {
  const ruleFindings = [...attention, ...passed].filter((f) => f.nguon_goc_ma === 'luat')
  const resolvedAiItems =
    aiItems ?? [...attention, ...passed].filter((f) => f.nguon_goc_ma !== 'luat')
  const ruleAttentionCount = ruleFindings.filter((f) => f.ket_luan_ma !== 'dat').length

  const summaryDose = [line.lieu, line.tanSuat, line.duongDung]
    .filter((v) => v && v !== '—')
    .join(' · ')
  const drugSummary = summaryDose ? `${line.tenThuoc} (${summaryDose})` : line.tenThuoc

  const metadataItems: InfoItem[] = [
    { label: 'Thuốc dùng', value: drugSummary, wide: true },
    {
      label: 'Trạng thái',
      value: (
        <Badge tone={STATUS_BADGE_TONE[line.trangThaiCode]} variant="soft">
          {line.trangThaiLabel}
        </Badge>
      ),
    },
    { label: 'Khoa kê', value: line.khoaKe || MISSING },
    { label: 'Luồng', value: line.luongDuyet || MISSING },
    { label: 'Loại y lệnh', value: line.loaiYLenh || MISSING },
    { label: 'Người kê', value: line.nguoiKe || MISSING },
    {
      label: 'Bắt đầu, kết thúc',
      value:
        line.batDauText || line.ketThucText
          ? `Từ ${line.batDauText ?? '—'} · Đến ${line.ketThucText ?? '—'}`
          : MISSING,
      wide: true,
    },
  ]

  metadataItems.push({ label: 'Lịch dùng', value: line.lichDungRaw || MISSING, wide: true })

  if (lineDecision?.action || lineDecision?.comment.trim()) {
    const decisionText = [
      lineDecision.action ? LINE_DECISION_LABELS[lineDecision.action] : null,
      lineDecision.comment.trim() || null,
    ]
      .filter(Boolean)
      .join(' — ')
    metadataItems.push({ label: 'Quyết định & Ghi chú', value: decisionText, wide: true })
  }

  if (line.cachDung) {
    metadataItems.push({ label: 'Cách dùng', value: line.cachDung, wide: true })
  }
  if (line.lyDoNgung) {
    metadataItems.push({ label: 'Lý do ngừng', value: line.lyDoNgung, wide: true })
  }
  if (line.thoiDiemNgung) {
    metadataItems.push({ label: 'Thời điểm ngừng', value: line.thoiDiemNgung })
  }
  if (line.thayTheYLenhId) {
    metadataItems.push({
      label: 'Y lệnh thay thế',
      value: <span className="font-mono">{line.thayTheYLenhId}</span>,
    })
  }

  return (
    <div className="ui3-panel min-w-0 break-words flex flex-col gap-4 rounded-md border border-line bg-surface p-4 shadow-xs">
      <InfoRows items={metadataItems} />

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-fg">Nhận định thuốc</h3>
          <Badge tone={ruleAttentionCount > 0 ? 'neutral' : 'success'} variant="soft">
            {ruleAttentionCount} mục cần chú ý
          </Badge>
        </div>

        {ruleFindings.length === 0 &&
        resolvedAiItems.length === 0 &&
        (line.trangThaiCode === 'da_huy' || line.trangThaiCode === 'dung_xong') ? (
          <p className="text-xs text-fg-subtle">
            Chưa ghi nhận nhận định thẩm định cho dòng thuốc thuộc y lệnh lịch sử này.
          </p>
        ) : (
          <>
            <FactorsFindingsTable
              caId={caId}
              findings={ruleFindings}
              chiSo={chiSo}
              nhomLyDo={nhomLyDo}
              showDrugColumn={false}
              feedbackDrafts={feedbackDrafts}
              onFeedbackDraftChange={onFeedbackDraftChange}
              isFeedbackSubmitting={isFeedbackSubmitting}
              getFeedbackError={getFeedbackError}
              onSubmitFeedback={onSubmitFeedback}
              onClearFeedbackError={onClearFeedbackError}
              onOpenEvidence={onOpenEvidence}
              onAskAboutFinding={onAskAboutFinding}
              onOpenFactorInReviewTab={onOpenFactorInReviewTab}
              emptyMessage={`Không có nhận định cần chú ý cho ${line.tenThuoc}.`}
            />
            <AiFindingsSection
              caId={caId}
              items={resolvedAiItems}
              aiTrangThai={aiTrangThai}
              chiSo={chiSo}
              showDrugColumn={false}
              nhomLyDo={nhomLyDo}
              feedbackDrafts={feedbackDrafts}
              onFeedbackDraftChange={onFeedbackDraftChange}
              isFeedbackSubmitting={isFeedbackSubmitting}
              getFeedbackError={getFeedbackError}
              onSubmitFeedback={onSubmitFeedback}
              onClearFeedbackError={onClearFeedbackError}
              onOpenEvidence={onOpenEvidence}
              onAskAboutFinding={onAskAboutFinding}
              onOpenFactorInReviewTab={onOpenFactorInReviewTab}
            />
          </>
        )}
      </div>
    </div>
  )
}
