import { ChevronDown, ChevronRight, PencilLine } from 'lucide-react'
import { Fragment, useState } from 'react'
import type { ChiSo, GuiPhanHoi, NhanDinh } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { BhytLineBadge } from '@/features/bhyt/CaseBhytView'
import { findLineBhyt } from '@/features/bhyt/caseBhyt'
import type { CaseBhytState } from '@/features/bhyt/caseBhyt'
import {
  DataTable,
  DataTableBody,
  DataTableCell,
  DataTableHead,
  DataTableHeader,
  DataTableRow,
} from '@/components/ui/data-table'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/cn'
import { groupScheduleByDay, parseSchedule } from '@/lib/detailTables'
import { formatClinicalText } from '@/lib/displayFormat'
import type { FactorIndex } from '@/lib/orderDetail'
import type { EvidenceTarget, FeedbackDraft } from '@/lib/uiTypes'
import { lineHighlightSeverity } from '@/lib/unifiedOrderLines'
import type {
  PartitionedFindings,
  UnifiedLineSeverity,
  UnifiedLineStatusCode,
  UnifiedOrderLine,
} from '@/lib/unifiedOrderLines'
import {
  LINE_DECISION_LABELS,
  LINE_DECISION_STATUS_LABELS,
  MAX_LINE_COMMENT_LEN,
} from '@/state/useLineDecisions'
import type {
  CaseLineDecisions,
  LineDecision,
  LineDecisionAction,
} from '@/state/useLineDecisions'
import { OrderLineExpandedPanel } from './OrderLineExpandedPanel'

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

/** Tông nền sáng nhẹ theo mức độ nghiêm trọng nhất của thuốc để chữ tối màu luôn rõ. */
const ROW_SEVERITY_SURFACE: Record<UnifiedLineSeverity, string> = {
  nghiem_trong: 'bg-danger-bg/85 hover:bg-danger-bg text-fg',
  can_luu_y: 'bg-warning-bg/85 hover:bg-warning-bg text-fg',
  thieu_du_lieu: 'bg-offlabel-bg/85 hover:bg-offlabel-bg text-fg',
  none: 'bg-surface hover:bg-surface-hover text-fg',
}

const ACTION_ORDER: readonly LineDecisionAction[] = ['duyet', 'tu_choi']

const ACTION_ACTIVE_STYLE: Record<LineDecisionAction, string> = {
  duyet: 'border-success-line bg-success-bg text-success-fg font-semibold',
  tu_choi: 'border-danger-line bg-danger-bg text-danger-fg font-semibold',
}

function LineDecisionControls({
  line,
  decision,
  onToggleLineDecision,
  onSaveLineComment,
}: {
  line: UnifiedOrderLine
  decision?: LineDecision
  onToggleLineDecision: (lineKey: string, action: LineDecisionAction) => void
  onSaveLineComment?: (lineKey: string, comment: string) => void
}) {
  const savedComment = decision?.comment ?? ''
  const hasComment = savedComment.trim() !== ''
  const [open, setOpen] = useState(false)
  const [promptMode, setPromptMode] = useState<'note' | 'reject'>('note')
  const [draft, setDraft] = useState(savedComment)

  const handleOpenChange = (nextOpen: boolean) => {
    if (nextOpen) {
      setDraft(savedComment)
      setPromptMode('note')
    } else {
      setPromptMode('note')
    }
    setOpen(nextOpen)
  }

  const handleActionClick = (action: LineDecisionAction) => {
    const wasSelected = decision?.action === action
    onToggleLineDecision(line.key, action)
    if (action === 'tu_choi' && !wasSelected && !hasComment) {
      setDraft(savedComment)
      setPromptMode('reject')
      setOpen(true)
    }
  }

  const handleSave = () => {
    onSaveLineComment?.(line.key, draft)
    setOpen(false)
    setPromptMode('note')
  }

  const handleClose = () => {
    setOpen(false)
    setPromptMode('note')
  }

  return (
    <div className="ui3-lines-decision-actions inline-flex flex-wrap items-center justify-end gap-1">
      <div
        role="group"
        aria-label={`Quyết định cho ${line.tenThuoc}`}
        className="ui3-lines-decision-group inline-flex items-center gap-1"
      >
        {ACTION_ORDER.map((action) => {
          const selected = decision?.action === action
          return (
            <button
              key={action}
              type="button"
              aria-pressed={selected}
              onClick={() => handleActionClick(action)}
              className={cn(
                'inline-flex cursor-pointer items-center justify-center rounded-sm border px-2 py-1 text-xs transition-colors',
                selected
                  ? ACTION_ACTIVE_STYLE[action]
                  : 'border-line bg-surface text-fg-muted hover:bg-surface-hover hover:text-fg',
              )}
            >
              {LINE_DECISION_LABELS[action]}
            </button>
          )
        })}
      </div>

      <Popover open={open} onOpenChange={handleOpenChange}>
        <PopoverTrigger asChild>
          <button
            type="button"
            title={hasComment ? `Ghi chú: ${savedComment}` : `Ghi chú cho ${line.tenThuoc}`}
            aria-label={`Ghi chú cho ${line.tenThuoc}`}
            className={cn(
              'inline-flex cursor-pointer items-center justify-center gap-1 rounded-sm border px-2 py-1 text-xs transition-colors',
              hasComment
                ? 'border-primary-line bg-primary-soft font-medium text-primary'
                : 'border-line bg-surface text-fg-muted hover:bg-surface-hover hover:text-fg',
            )}
          >
            <PencilLine className="size-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>Ghi chú</span>
          </button>
        </PopoverTrigger>
        <PopoverContent
          align="end"
          className="w-80 p-3"
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
        >
          <div className="flex flex-col gap-2">
            <div>
              <p className="text-xs font-semibold text-fg">
                {promptMode === 'reject' ? 'Lý do từ chối' : 'Ghi chú dòng thuốc'}
              </p>
              <p className="truncate text-2xs text-fg-subtle">{line.tenThuoc}</p>
            </div>
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              maxLength={MAX_LINE_COMMENT_LEN}
              rows={3}
              placeholder={
                promptMode === 'reject'
                  ? 'Nhập lý do từ chối (không bắt buộc)...'
                  : 'Nhập chỉ dẫn hoặc nhận xét cho dòng thuốc này...'
              }
              className="w-full rounded-sm border border-line bg-surface px-2.5 py-1.5 text-xs text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
            <div className="flex items-center justify-between gap-2">
              <span className="text-2xs text-fg-subtle tabular-nums">
                {draft.length}/{MAX_LINE_COMMENT_LEN}
              </span>
              <div className="flex items-center gap-1.5">
                {hasComment ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      onSaveLineComment?.(line.key, '')
                      setDraft('')
                      handleClose()
                    }}
                  >
                    Xoá ghi chú
                  </Button>
                ) : null}
                <Button type="button" variant="ghost" size="sm" onClick={handleClose}>
                  Huỷ
                </Button>
                <Button type="button" size="sm" onClick={handleSave}>
                  Lưu
                </Button>
              </div>
            </div>
          </div>
        </PopoverContent>
      </Popover>
    </div>
  )
}

export interface UnifiedOrderLinesTableProps {
  caId: string
  bhyt?: CaseBhytState
  lines: readonly UnifiedOrderLine[]
  partitioned: PartitionedFindings
  expandedLineKey: string | null
  onToggleLine: (lineKey: string) => void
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
  lineDecisions?: CaseLineDecisions
  onToggleLineDecision?: (lineKey: string, action: LineDecisionAction) => void
  onSaveLineComment?: (lineKey: string, comment: string) => void
}

/** Bảng Chi tiết y lệnh gộp 9 cột (thêm cột Quyết định khi bật): không STT, không Kết quả thẩm định, bôi màu cả dòng & mở rộng 1 thuốc/lúc. */
export function UnifiedOrderLinesTable({
  caId,
  bhyt,
  lines,
  partitioned,
  expandedLineKey,
  onToggleLine,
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
  lineDecisions,
  onToggleLineDecision,
  onSaveLineComment,
}: UnifiedOrderLinesTableProps) {
  if (lines.length === 0) {
    return <p className="text-sm text-fg-subtle">Không có dòng thuốc.</p>
  }

  const showDecisions = Boolean(onToggleLineDecision)
  const expandedColSpans = [
    ['wide', showDecisions ? 10 : 9],
    ['medium', showDecisions ? 5 : 4],
    ['narrow', showDecisions ? 4 : 3],
  ] as const

  return (
    <DataTable className="ui3-lines-table" wrapperClassName="ui3-lines-wrapper">
      <DataTableHeader>
        <tr>
          <DataTableHead className="ui3-lines-wide">Mã y lệnh</DataTableHead>
          <DataTableHead className="ui3-drug-column"><span className="ui3-lines-heading-wide">Tên thuốc</span><span className="ui3-lines-heading-compact">Thuốc</span></DataTableHead>
          <DataTableHead className="ui3-lines-wide">Liều</DataTableHead>
          <DataTableHead className="ui3-lines-wide">Tần suất</DataTableHead>
          <DataTableHead className="ui3-lines-wide">Đường dùng</DataTableHead>
          <DataTableHead className="ui3-lines-wide">Ngày kê</DataTableHead>
          <DataTableHead>Trạng thái</DataTableHead>
          <DataTableHead>Bắt đầu, kết thúc</DataTableHead>
          <DataTableHead className="ui3-schedule">Lịch dùng</DataTableHead>
          {showDecisions ? (
            <DataTableHead className="ui3-lines-decision-col text-right">Quyết định</DataTableHead>
          ) : null}
        </tr>
      </DataTableHeader>
      <DataTableBody>
        {lines.map((line) => {
          const bucket = partitioned.byLineKey[line.key] ?? { attention: [], passed: [] }
          const severity = lineHighlightSeverity(bucket.attention)
          const isExpanded = expandedLineKey === line.key
          const doses = parseSchedule(line.lichDungRaw)
          const days = groupScheduleByDay(doses)
          const bhytResult = findLineBhyt(line, bhyt?.data ?? null)
          const isPending = line.trangThaiCode === 'cho_duyet'
          const decision: LineDecision | undefined = isPending ? lineDecisions?.[line.key] : undefined

          return (
            <Fragment key={line.key}>
              <DataTableRow
                tabIndex={0}
                aria-expanded={isExpanded}
                data-severity={severity}
                data-line-key={line.key}
                onClick={() => onToggleLine(line.key)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onToggleLine(line.key)
                  }
                }}
                className={cn(
                  'cursor-pointer',
                  ROW_SEVERITY_SURFACE[severity],
                  isExpanded && 'ring-1 ring-inset ring-primary/40',
                )}
              >
                <DataTableCell className="ui3-lines-wide whitespace-nowrap font-mono text-xs text-fg-muted">
                  {line.yLenhId}
                </DataTableCell>
                <DataTableCell className="ui3-drug-column break-words font-semibold text-fg">
                  <span className="inline-flex items-center gap-1.5">
                    {isExpanded ? (
                      <ChevronDown className="size-3.5 shrink-0 text-fg-muted" strokeWidth={2} aria-hidden="true" />
                    ) : (
                      <ChevronRight className="size-3.5 shrink-0 text-fg-muted" strokeWidth={2} aria-hidden="true" />
                    )}
                    <span className="break-words">{line.tenThuoc}</span>
                  </span>
                  <div className="ui3-lines-compact text-xs font-normal text-fg-muted">{[line.lieu, line.tanSuat, line.duongDung].join(' · ')}<br /><span className="ui3-code font-mono">{line.yLenhId}</span></div>
                  <div className="mt-1 min-w-0 text-xs font-normal"><BhytLineBadge result={bhytResult} reason={bhyt?.reason ?? undefined} /></div>
                </DataTableCell>
                <DataTableCell className="ui3-lines-wide break-words">{line.lieu}</DataTableCell>
                <DataTableCell className="ui3-lines-wide break-words">{line.tanSuat}</DataTableCell>
                <DataTableCell className="ui3-lines-wide break-words">{line.duongDung}</DataTableCell>
                <DataTableCell className="ui3-lines-wide whitespace-nowrap text-xs tabular-nums">
                  {line.ngayKe}
                </DataTableCell>
                <DataTableCell className="whitespace-nowrap">
                  <div className="flex flex-col items-start gap-1">
                    <Badge tone={STATUS_BADGE_TONE[line.trangThaiCode]} variant="soft">
                      {line.trangThaiLabel}
                    </Badge>
                    {showDecisions && isPending && decision?.action ? (
                      <Badge
                        tone={decision.action === 'duyet' ? 'success' : 'danger'}
                        variant="soft"
                      >
                        {LINE_DECISION_STATUS_LABELS[decision.action]}
                      </Badge>
                    ) : null}
                  </div>
                  <div className="ui3-lines-compact text-xs text-fg-muted">{line.ngayKe}</div>
                </DataTableCell>
                <DataTableCell className="break-words tabular-nums">
                  {line.batDauText || line.ketThucText ? (
                    <div className="flex flex-col text-xs leading-5">
                      <span>
                        <span className="text-fg-subtle">Từ </span>
                        {line.batDauText ?? '—'}
                      </span>
                      <span>
                        <span className="text-fg-subtle">Đến </span>
                        {line.ketThucText ?? '—'}
                      </span>
                    </div>
                  ) : (
                    '—'
                  )}
                </DataTableCell>
                <DataTableCell className="ui3-schedule break-words">
                  {days.length > 0 ? (
                    <div className="ui3-schedule-content flex flex-col gap-1">
                      {days.map((day) => (
                        <div key={day.date} className="flex flex-wrap items-center gap-1 tabular-nums">
                          <span className="w-12 shrink-0 text-xs text-fg-subtle">
                            {day.date.slice(0, 5)}
                          </span>
                          {day.doses.map((dose) => (
                            <span
                              key={`${dose.date}-${dose.time}`}
                              title={dose.dose ? `${dose.time}: ${dose.dose}` : dose.time}
                              className="rounded-sm bg-surface-muted px-1.5 py-0.5 text-xs text-fg"
                            >
                              {dose.time}
                            </span>
                          ))}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="ui3-schedule-content text-xs text-fg-muted">
                      {formatClinicalText(line.lichDungRaw || '—')}
                    </span>
                  )}
                </DataTableCell>
                {showDecisions && onToggleLineDecision ? (
                  <DataTableCell
                    className="ui3-lines-decision-col whitespace-nowrap text-right"
                    onClick={isPending ? (e) => e.stopPropagation() : undefined}
                    onKeyDown={isPending ? (e) => e.stopPropagation() : undefined}
                  >
                    {isPending ? (
                      <LineDecisionControls
                        line={line}
                        decision={decision}
                        onToggleLineDecision={onToggleLineDecision}
                        onSaveLineComment={onSaveLineComment}
                      />
                    ) : (
                      <span className="text-xs text-fg-subtle">—</span>
                    )}
                  </DataTableCell>
                ) : null}
              </DataTableRow>

              {isExpanded ? (
                <tr className="border-b border-line bg-surface-muted/40">
                  {expandedColSpans.map(([mode, span]) => <td key={mode} colSpan={span} className={`ui3-detail-${mode} p-0`}>
                    <div className="ui3-expanded p-4">
                    <OrderLineExpandedPanel
                      caId={caId}
                      line={line}
                      bhytResult={bhytResult}
                      bhytCase={bhyt?.data}
                      attention={bucket.attention}
                      passed={bucket.passed}
                      chiSo={chiSo}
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
                      lineDecision={showDecisions ? decision : undefined}
                    />
                    </div>
                  </td>)}
                </tr>
              ) : null}
            </Fragment>
          )
        })}
      </DataTableBody>
    </DataTable>
  )
}
