import { ExternalLink, Info, MessageSquareText, Scale } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { CanCu, ChiSo, GuiPhanHoi, NhanDinh } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  Collapsible,
  CollapsibleChevron,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import {
  DataTable,
  DataTableBody,
  DataTableCell,
  DataTableHead,
  DataTableHeader,
  DataTableRow,
} from '@/components/ui/data-table'
import { InlineAlert } from '@/components/ui/inline-alert'
import { cn } from '@/lib/cn'
import { formatClinicalText, parseLeadingSymbolLabel } from '@/lib/displayFormat'
import { factorIndexOf } from '@/lib/orderDetail'
import type { FactorIndex } from '@/lib/orderDetail'
import { findMetricByFormula } from '@/lib/presentation'
import { ICON_OF_TONE, toneOfFinding } from '@/lib/severity'
import {
  MISSING_SOURCE_LINK_NOTICE,
  resolveDocumentSource,
  safeHttpsUrl,
} from '@/lib/sourceLink'
import { EMPTY_FEEDBACK_DRAFT } from '@/lib/uiTypes'
import type { EvidenceTarget, FeedbackDraft } from '@/lib/uiTypes'
import { FeedbackBar } from './FeedbackBar'

export interface FactorsFindingsTableProps {
  caId: string
  findings: readonly NhanDinh[]
  chiSo: readonly ChiSo[]
  nhomLyDo: readonly string[]
  showDrugColumn?: boolean
  defaultOpen?: boolean
  open?: boolean
  onOpenChange?: (open: boolean) => void
  feedbackDrafts: Readonly<Record<string, FeedbackDraft>>
  onFeedbackDraftChange: (nhanDinhId: string, draft: FeedbackDraft) => void
  isFeedbackSubmitting: (caId: string, id: string) => boolean
  getFeedbackError: (caId: string, id: string) => string | null
  onSubmitFeedback: (caId: string, payload: GuiPhanHoi) => Promise<boolean>
  onClearFeedbackError: (caId: string, id: string) => void
  onOpenEvidence: (target: EvidenceTarget, trigger: HTMLButtonElement) => void
  onAskAboutFinding: (finding: NhanDinh) => void
  onOpenFactorInReviewTab?: (factor: FactorIndex) => void
  emptyMessage?: string
}

function rowTintClass(item: NhanDinh): string | undefined {
  if (item.ket_luan_ma === 'can_xem' && item.muc_do_ma === 'nghiem_trong') {
    return 'bg-danger-bg/40 hover:bg-danger-bg/60'
  }
  if (item.ket_luan_ma === 'can_xem' || item.ket_luan_ma === 'ngoai_hdsd') {
    return 'bg-warning-bg/40 hover:bg-warning-bg/60'
  }
  if (item.ket_luan_ma === 'khong_du_du_lieu') {
    return 'bg-offlabel-bg/40 hover:bg-offlabel-bg/60'
  }
  return undefined
}

/** Bảng thống nhất hiển thị toàn bộ kết quả 14 luật trên 7 yếu tố (đạt, cảnh báo, thiếu dữ liệu, ngoài HDSD). */
export function FactorsFindingsTable({
  caId,
  findings,
  chiSo,
  nhomLyDo,
  showDrugColumn = true,
  defaultOpen = true,
  open,
  onOpenChange,
  feedbackDrafts,
  onFeedbackDraftChange,
  isFeedbackSubmitting,
  getFeedbackError,
  onSubmitFeedback,
  onClearFeedbackError,
  onOpenEvidence,
  onAskAboutFinding,
  onOpenFactorInReviewTab,
  emptyMessage,
}: FactorsFindingsTableProps) {
  const [internalOpen, setInternalOpen] = useState(defaultOpen)
  const resolvedOpen = open !== undefined ? open : internalOpen
  const handleOpenChange = (next: boolean) => {
    if (open === undefined) {
      setInternalOpen(next)
    }
    onOpenChange?.(next)
  }

  const sortedFindings = useMemo(
    () =>
      [...findings].sort((a, b) => {
        const fa = factorIndexOf(a.yeu_to) ?? 99
        const fb = factorIndexOf(b.yeu_to) ?? 99
        return fa - fb
      }),
    [findings],
  )

  const attentionCount = useMemo(
    () => sortedFindings.filter((item) => item.ket_luan_ma !== 'dat').length,
    [sortedFindings],
  )
  const passedCount = sortedFindings.length - attentionCount
  const hasSevere = useMemo(
    () => sortedFindings.some((item) => item.ket_luan_ma === 'can_xem' && item.muc_do_ma === 'nghiem_trong'),
    [sortedFindings],
  )

  const handleOpenDataOrMetric = (ev: CanCu, trigger: HTMLButtonElement) => {
    if (ev.loai_ma === 'du_lieu' && ev.ban_ghi_id) {
      onOpenEvidence(
        {
          kind: 'record',
          caId,
          banGhiId: ev.ban_ghi_id,
          titleHint: formatClinicalText(ev.mo_ta),
        },
        trigger,
      )
      return
    }
    if (ev.loai_ma === 'tinh_toan') {
      const metric = findMetricByFormula(chiSo, ev.cong_thuc)
      if (metric) {
        onOpenEvidence(
          {
            kind: 'metric',
            metric,
            titleHint: formatClinicalText(ev.mo_ta),
          },
          trigger,
        )
      }
    }
  }

  return (
    <Card id="factors-findings-section">
      <Collapsible open={resolvedOpen} onOpenChange={handleOpenChange}>
        <CollapsibleTrigger className="flex w-full cursor-pointer flex-wrap items-center gap-2 px-4 py-3 text-left text-sm font-medium text-fg transition-colors duration-120 hover:bg-surface-hover">
          <CollapsibleChevron />
          <Scale
            className="size-4 shrink-0 text-fg-muted"
            strokeWidth={1.75}
            aria-hidden="true"
          />
          <span className="font-semibold text-fg tabular-nums">
            Các yếu tố ({sortedFindings.length})
          </span>
          {attentionCount > 0 ? (
            <Badge
              tone={hasSevere ? 'danger' : 'warning'}
              variant="soft"
              className="tabular-nums"
            >
              {attentionCount} cần chú ý
            </Badge>
          ) : null}
          {passedCount > 0 ? (
            <Badge tone="success" variant="soft" className="tabular-nums">
              {passedCount} đạt
            </Badge>
          ) : null}
        </CollapsibleTrigger>

        <CollapsibleContent className="border-t border-line p-4">
          {sortedFindings.length === 0 ? (
            <InlineAlert tone="success">
              {emptyMessage ?? 'Không có nhận định nào trong phạm vi này.'}
            </InlineAlert>
          ) : (
            <DataTable>
              <DataTableHeader>
                <tr>
                  <DataTableHead>Yếu tố</DataTableHead>
                  {showDrugColumn ? <DataTableHead>Thuốc</DataTableHead> : null}
                  <DataTableHead>Kết luận</DataTableHead>
                  <DataTableHead>Nhận định &amp; Nguồn</DataTableHead>
                  <DataTableHead className="text-right">Thao tác</DataTableHead>
                </tr>
              </DataTableHeader>
              <DataTableBody>
                {sortedFindings.map((item) => {
                  const factorIdx = factorIndexOf(item.yeu_to)
                  const tone = toneOfFinding({
                    ket_luan_ma: item.ket_luan_ma,
                    muc_do_ma: item.muc_do_ma,
                  })
                  const ToneIcon = ICON_OF_TONE[tone]
                  const ketLuanClean = parseLeadingSymbolLabel(item.ket_luan_nhan).text
                  const hasSeparateSeverity =
                    Boolean(item.muc_do_nhan) && item.muc_do_nhan !== item.ket_luan_nhan
                  const badgeLabel = hasSeparateSeverity
                    ? parseLeadingSymbolLabel(item.muc_do_nhan ?? '').text
                    : ketLuanClean

                  const docEvidences = item.can_cu.filter((ev) => ev.loai_ma === 'tai_lieu')
                  const resolvedDocs = docEvidences.map((ev) => {
                    const source = resolveDocumentSource(ev)
                    const safeUrl = source.scrollUrl ? safeHttpsUrl(source.scrollUrl) : null
                    return { ev, source, safeUrl }
                  })
                  const hasTaiLieuWithoutLink = resolvedDocs.some((doc) => doc.safeUrl === null)
                  const showMissingSourceNotice = docEvidences.length === 0 || hasTaiLieuWithoutLink

                  const dataEvidences = item.can_cu.filter(
                    (ev) => ev.loai_ma === 'du_lieu' || ev.loai_ma === 'tinh_toan',
                  )

                  return (
                    <DataTableRow
                      key={item.nhan_dinh_id}
                      id={`finding-${item.nhan_dinh_id}`}
                      className={rowTintClass(item)}
                    >
                      <DataTableCell className="min-w-[150px] align-top">
                        <div className="flex flex-col items-start gap-1">
                          <span className="font-medium text-fg">{item.yeu_to}</span>
                          {onOpenFactorInReviewTab && factorIdx !== null ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="h-6 px-1.5 text-xs text-primary"
                              onClick={() => onOpenFactorInReviewTab(factorIdx)}
                            >
                              Mở mục {factorIdx}
                            </Button>
                          ) : null}
                        </div>
                      </DataTableCell>

                      {showDrugColumn ? (
                        <DataTableCell className="min-w-[140px] align-top font-medium">
                          {item.thuoc ? formatClinicalText(item.thuoc) : 'Toàn đơn'}
                        </DataTableCell>
                      ) : null}

                      <DataTableCell className="whitespace-nowrap align-top">
                        <div className="flex flex-col items-start gap-1">
                          <Badge
                            tone={tone}
                            variant="soft"
                            icon={<ToneIcon className="size-3.5" strokeWidth={1.75} />}
                          >
                            {badgeLabel}
                          </Badge>
                          {hasSeparateSeverity ? (
                            <span className="text-xs font-medium text-fg-muted">
                              {ketLuanClean}
                            </span>
                          ) : null}
                          <Badge tone="neutral" variant="outline">
                            Luật
                          </Badge>
                        </div>
                      </DataTableCell>

                      <DataTableCell className="min-w-[280px] align-top">
                        <div className="flex flex-col gap-2">
                          <p className="whitespace-pre-wrap leading-relaxed text-fg">
                            {formatClinicalText(item.nhan_xet)}
                          </p>

                          {item.thong_tin_con_thieu.length > 0 ? (
                            <p className="text-xs font-medium text-missing-fg">
                              Còn thiếu: {item.thong_tin_con_thieu.join(', ')}
                            </p>
                          ) : null}

                          {resolvedDocs.length > 0 ? (
                            <ul className="flex flex-col gap-1">
                              {resolvedDocs.map(({ ev, source, safeUrl }) => (
                                <li
                                  key={`${ev.so}-${ev.nhan_nguon ?? ev.mo_ta}`}
                                  className="text-xs"
                                >
                                  {safeUrl ? (
                                    <a
                                      href={safeUrl}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="inline-flex items-center gap-1 font-medium text-primary underline underline-offset-2 hover:text-primary-hover"
                                    >
                                      <span>Mở đoạn nguồn: {source.label}</span>
                                      <ExternalLink
                                        className="size-3 shrink-0"
                                        strokeWidth={1.75}
                                        aria-hidden="true"
                                      />
                                    </a>
                                  ) : (
                                    <span className="text-fg-muted">
                                      {formatClinicalText(ev.mo_ta)}
                                    </span>
                                  )}
                                </li>
                              ))}
                            </ul>
                          ) : null}

                          {showMissingSourceNotice ? (
                            <p className="flex items-start gap-1.5 text-xs text-warning-fg">
                              <Info
                                className="mt-0.5 size-3.5 shrink-0"
                                strokeWidth={1.75}
                                aria-hidden="true"
                              />
                              <span>{MISSING_SOURCE_LINK_NOTICE}</span>
                            </p>
                          ) : null}

                          {dataEvidences.length > 0 ? (
                            <div className="flex flex-wrap gap-1.5">
                              {dataEvidences.map((ev) => {
                                const canOpenRecord =
                                  ev.mo_duoc && ev.loai_ma === 'du_lieu' && Boolean(ev.ban_ghi_id)
                                const canOpenMetric =
                                  ev.mo_duoc &&
                                  ev.loai_ma === 'tinh_toan' &&
                                  Boolean(findMetricByFormula(chiSo, ev.cong_thuc))
                                const canOpen = canOpenRecord || canOpenMetric
                                const label = `${ev.loai_nhan}: ${formatClinicalText(ev.mo_ta)}`
                                const key = `${ev.so}-${ev.loai_ma}-${ev.ban_ghi_id ?? ev.cong_thuc ?? ev.mo_ta}`

                                if (canOpen) {
                                  return (
                                    <button
                                      key={key}
                                      type="button"
                                      onClick={(e) => handleOpenDataOrMetric(ev, e.currentTarget)}
                                      className={cn(
                                        'inline-flex cursor-pointer items-center gap-1 rounded-sm border border-line bg-surface-muted/70 px-2 py-0.5 text-left text-xs text-primary transition-colors hover:border-primary-line hover:bg-primary-soft',
                                      )}
                                    >
                                      <span>{label}</span>
                                    </button>
                                  )
                                }

                                return (
                                  <span
                                    key={key}
                                    className="inline-flex items-center rounded-sm border border-line bg-surface-muted/50 px-2 py-0.5 text-xs text-fg-muted"
                                  >
                                    {label}
                                  </span>
                                )
                              })}
                            </div>
                          ) : null}

                          {item.ket_luan_ma !== 'dat' ? (
                            <div className="border-t border-line/70 pt-2">
                              <FeedbackBar
                                key={`fb-${caId}-${item.nhan_dinh_id}`}
                                caId={caId}
                                finding={item}
                                nhomLyDo={nhomLyDo}
                                submitting={isFeedbackSubmitting(caId, item.nhan_dinh_id)}
                                error={getFeedbackError(caId, item.nhan_dinh_id)}
                                draft={feedbackDrafts[item.nhan_dinh_id] ?? EMPTY_FEEDBACK_DRAFT}
                                onDraftChange={(draft) =>
                                  onFeedbackDraftChange(item.nhan_dinh_id, draft)
                                }
                                onSubmit={onSubmitFeedback}
                                onClearError={onClearFeedbackError}
                              />
                            </div>
                          ) : null}
                        </div>
                      </DataTableCell>

                      <DataTableCell className="whitespace-nowrap align-top text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          iconLeft={
                            <MessageSquareText className="size-3.5" strokeWidth={1.75} />
                          }
                          onClick={() => onAskAboutFinding(item)}
                        >
                          Giải thích nhận định
                        </Button>
                      </DataTableCell>
                    </DataTableRow>
                  )
                })}
              </DataTableBody>
            </DataTable>
          )}
        </CollapsibleContent>
      </Collapsible>
    </Card>
  )
}
