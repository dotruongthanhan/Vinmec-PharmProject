import { ExternalLink, Info, MessageSquareText, Sparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { CanCu, ChiSo, GuiPhanHoi, NhanDinh, TrangThaiAI } from '@/api/types'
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
import { formatClinicalText, parseLeadingSymbolLabel } from '@/lib/displayFormat'
import {
  factorIndexOf,
  sortFindingsBySeverity,
  stripFactorNumber,
} from '@/lib/orderDetail'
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

export interface AiFindingsSectionProps {
  caId: string
  items: readonly NhanDinh[]
  aiTrangThai?: TrangThaiAI
  chiSo?: readonly ChiSo[]
  showDrugColumn?: boolean
  defaultOpen?: boolean
  open?: boolean
  onOpenChange?: (open: boolean) => void
  onOpenEvidence: (target: EvidenceTarget, trigger: HTMLButtonElement) => void
  onAskAboutFinding: (finding: NhanDinh) => void
  onOpenFactorInReviewTab?: (factor: FactorIndex) => void
  nhomLyDo?: readonly string[]
  feedbackDrafts?: Readonly<Record<string, FeedbackDraft>>
  onFeedbackDraftChange?: (nhanDinhId: string, draft: FeedbackDraft) => void
  isFeedbackSubmitting?: (caId: string, id: string) => boolean
  getFeedbackError?: (caId: string, id: string) => string | null
  onSubmitFeedback?: (caId: string, payload: GuiPhanHoi) => Promise<boolean>
  onClearFeedbackError?: (caId: string, id: string) => void
}

/** Khối đóng sẵn mặc định hiển thị các nhận định và đề xuất do AI tạo ra. */
export function AiFindingsSection({
  caId,
  items,
  aiTrangThai,
  chiSo = [],
  showDrugColumn = true,
  defaultOpen = false,
  open,
  onOpenChange,
  onOpenEvidence,
  onAskAboutFinding,
  onOpenFactorInReviewTab,
  nhomLyDo,
  feedbackDrafts,
  onFeedbackDraftChange,
  isFeedbackSubmitting,
  getFeedbackError,
  onSubmitFeedback,
  onClearFeedbackError,
}: AiFindingsSectionProps) {
  const [internalOpen, setInternalOpen] = useState(defaultOpen)
  const resolvedOpen = open !== undefined ? open : internalOpen
  const sortedItems = useMemo(() => sortFindingsBySeverity(items), [items])
  const handleOpenChange = (next: boolean) => {
    if (open === undefined) {
      setInternalOpen(next)
    }
    onOpenChange?.(next)
  }

  const canRenderFeedback =
    Boolean(nhomLyDo) &&
    Boolean(feedbackDrafts) &&
    Boolean(onFeedbackDraftChange) &&
    Boolean(isFeedbackSubmitting) &&
    Boolean(getFeedbackError) &&
    Boolean(onSubmitFeedback) &&
    Boolean(onClearFeedbackError)

  const handleOpenEvidenceChip = (ev: CanCu, trigger: HTMLButtonElement) => {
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
    <Card id="ai-findings-section" className="border-dashed border-ai-line/80">
      <Collapsible open={resolvedOpen} onOpenChange={handleOpenChange}>
        <CollapsibleTrigger className="flex w-full cursor-pointer items-center gap-2 px-4 py-3 text-left text-sm font-medium text-fg transition-colors duration-120 hover:bg-surface-hover">
          <CollapsibleChevron />
          <Sparkles
            className="size-4 shrink-0 text-ai-fg"
            strokeWidth={1.75}
            aria-hidden="true"
          />
          <span className="font-semibold text-fg">Nhận định của AI</span>
          {aiTrangThai === 'dang_chay' ? (
            <span className="text-xs text-ai-fg">Đang phân tích…</span>
          ) : null}
          <span className="ml-auto font-mono text-xs font-semibold text-fg-muted tabular-nums">
            ({items.length})
          </span>
        </CollapsibleTrigger>

        <CollapsibleContent className="border-t border-line p-4">
          {sortedItems.length === 0 ? (
            <p className="text-sm text-fg-subtle">
              {aiTrangThai === 'dang_chay'
                ? 'AI đang đọc hồ sơ và diễn biến để tổng hợp nhận định...'
                : 'AI chưa bổ sung thêm nhận định nào ở phạm vi này.'}
            </p>
          ) : (
            <DataTable>
              <DataTableHeader>
                <tr>
                  <DataTableHead>Quy tắc</DataTableHead>
                  {showDrugColumn ? <DataTableHead>Thuốc</DataTableHead> : null}
                  <DataTableHead>Trạng thái</DataTableHead>
                  <DataTableHead>Nhận định &amp; Đề xuất của AI</DataTableHead>
                  <DataTableHead className="text-right">Thao tác</DataTableHead>
                </tr>
              </DataTableHeader>
              <DataTableBody>
                {sortedItems.map((item) => {
                  const factorIdx = factorIndexOf(item.yeu_to)
                  const isUnverified = item.nguon_goc_ma === 'ai_chua_kiem_chung'
                  const originLabel = isUnverified
                    ? 'AI · chưa có trích nguồn'
                    : 'AI · đã kiểm chứng'
                  const tone = toneOfFinding({
                    ket_luan_ma: item.ket_luan_ma,
                    muc_do_ma: item.muc_do_ma,
                  })
                  const ToneIcon = ICON_OF_TONE[tone]
                  const ketLuanClean = parseLeadingSymbolLabel(item.ket_luan_nhan).text
                  const hasSeparateSeverity =
                    Boolean(item.muc_do_nhan) && item.muc_do_nhan !== item.ket_luan_nhan
                  const severityLabel = hasSeparateSeverity
                    ? parseLeadingSymbolLabel(item.muc_do_nhan ?? '').text
                    : ketLuanClean

                  const docEvidences = item.can_cu.filter((ev) => ev.loai_ma === 'tai_lieu')
                  const resolvedDocs = docEvidences.map((ev) => {
                    const source = resolveDocumentSource(ev)
                    const safeUrl = source.scrollUrl ? safeHttpsUrl(source.scrollUrl) : null
                    return { ev, source, safeUrl }
                  })
                  const hasTaiLieuWithoutLink = resolvedDocs.some((doc) => doc.safeUrl === null)
                  const dataEvidences = item.can_cu.filter(
                    (ev) => ev.loai_ma === 'du_lieu' || ev.loai_ma === 'tinh_toan',
                  )
                  const isSyntheticAiNote = item.nhan_dinh_id.startsWith('ai-dien-giai|')

                  return (
                    <DataTableRow
                      key={item.nhan_dinh_id}
                      id={isSyntheticAiNote ? undefined : `finding-${item.nhan_dinh_id}`}
                    >
                      <DataTableCell className="min-w-[150px] align-top">
                        <div className="flex flex-col items-start gap-1">
                          <span className="font-medium text-fg">{stripFactorNumber(item.yeu_to)}</span>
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
                        <div className="flex flex-col items-start gap-1.5">
                          <Badge
                            tone="ai"
                            variant={isUnverified ? 'outline' : 'soft'}
                            className={isUnverified ? 'border-dashed' : undefined}
                            icon={<Sparkles className="size-3.5" strokeWidth={1.75} />}
                          >
                            {originLabel}
                          </Badge>
                          <Badge
                            tone={tone}
                            variant="soft"
                            icon={<ToneIcon className="size-3.5" strokeWidth={1.75} />}
                          >
                            {severityLabel}
                          </Badge>
                        </div>
                      </DataTableCell>

                      <DataTableCell className="min-w-[280px] align-top">
                        <div className="flex flex-col gap-2">
                          <p className="whitespace-pre-wrap leading-relaxed text-fg">
                            {formatClinicalText(item.nhan_xet)}
                          </p>

                          {item.de_xuat_ai && item.de_xuat_ai.trim() !== '' ? (
                            <p className="whitespace-pre-wrap text-sm text-fg">
                              <span className="font-semibold text-ai-fg">Đề xuất: </span>
                              {formatClinicalText(item.de_xuat_ai)}
                            </p>
                          ) : null}

                          {item.loi_kiem_chung && item.loi_kiem_chung.length > 0 ? (
                            <p className="text-xs text-warning-fg">
                              Kiểm chứng: {item.loi_kiem_chung.join('; ')}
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

                          {item.trich_dan.length > 0 ? (
                            <div className="flex flex-wrap gap-1.5">
                              {item.trich_dan.map((td) => (
                                <button
                                  key={`${td.so}-${td.doan_trich_id}`}
                                  type="button"
                                  onClick={(e) =>
                                    onOpenEvidence(
                                      {
                                        kind: 'source',
                                        caId,
                                        doanTrichId: td.doan_trich_id,
                                        nhan: td.nhan,
                                        trichNguyenVan: td.trich_nguyen_van,
                                      },
                                      e.currentTarget,
                                    )
                                  }
                                  className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-line bg-surface-muted/70 px-2 py-0.5 text-left text-xs text-primary transition-colors hover:border-primary-line hover:bg-primary-soft"
                                >
                                  <span>Nguồn: {td.nhan}</span>
                                </button>
                              ))}
                            </div>
                          ) : null}

                          {hasTaiLieuWithoutLink ? (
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
                                const label = `${ev.loai_nhan}: ${formatClinicalText(ev.mo_ta)}`
                                const key = `${ev.so}-${ev.loai_ma}-${ev.ban_ghi_id ?? ev.cong_thuc ?? ev.mo_ta}`

                                if (canOpenRecord || canOpenMetric) {
                                  return (
                                    <button
                                      key={key}
                                      type="button"
                                      onClick={(e) => handleOpenEvidenceChip(ev, e.currentTarget)}
                                      className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-line bg-surface-muted/70 px-2 py-0.5 text-left text-xs text-primary transition-colors hover:border-primary-line hover:bg-primary-soft"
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

                          {canRenderFeedback && !isSyntheticAiNote && item.ket_luan_ma !== 'dat' ? (
                            <div className="border-t border-line/70 pt-2">
                              <FeedbackBar
                                key={`fb-ai-${caId}-${item.nhan_dinh_id}`}
                                caId={caId}
                                finding={item}
                                nhomLyDo={nhomLyDo!}
                                submitting={isFeedbackSubmitting!(caId, item.nhan_dinh_id)}
                                error={getFeedbackError!(caId, item.nhan_dinh_id)}
                                draft={feedbackDrafts![item.nhan_dinh_id] ?? EMPTY_FEEDBACK_DRAFT}
                                onDraftChange={(draft) =>
                                  onFeedbackDraftChange!(item.nhan_dinh_id, draft)
                                }
                                onSubmit={onSubmitFeedback!}
                                onClearError={onClearFeedbackError!}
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
