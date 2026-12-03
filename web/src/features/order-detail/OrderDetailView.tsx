import { ArrowDown, ArrowUp, FileText, MinusCircle, Pill, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import type {
  BuocAI,
  ChiTietCa,
  GuiPhanHoi,
  KetQuaAI,
  NhanDinh,
  PhanHoiDaGhi,
  TrangThaiAI,
} from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DataTable,
  DataTableBody,
  DataTableCell,
  DataTableHead,
  DataTableHeader,
  DataTableRow,
} from '@/components/ui/data-table'
import { EmptyState } from '@/components/ui/empty-state'
import { InlineAlert } from '@/components/ui/inline-alert'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { AiFindingsSection } from '@/features/findings/AiFindingsSection'
import { AiStatusBar } from '@/features/findings/AiStatusBar'
import { FactorsFindingsTable } from '@/features/findings/FactorsFindingsTable'
import { FactorStatusIcon } from '@/features/sidebar/ReviewFactorNav'
import { countAiSummary } from '@/lib/aiReview'
import {
  extractOrderTimeText,
  formatClinicalText,
  parseLeadingSymbolLabel,
  parseTrendValue,
} from '@/lib/displayFormat'
import {
  factorIndexOf,
  filterFindingsByDrug,
  parseDetailTabParam,
  parseReviewFactorParam,
  updateReviewFactorParams,
} from '@/lib/orderDetail'
import type { FactorIndex, SixFactorStatus } from '@/lib/orderDetail'
import type { SemanticTone } from '@/lib/severity'
import { EMPTY_FEEDBACK_DRAFT } from '@/lib/uiTypes'
import type { DetailTabId, EvidenceTarget, FeedbackDraft } from '@/lib/uiTypes'
import {
  flattenOrderLines,
  partitionFindingsByLine,
  sortOrderLinesByPriority,
} from '@/lib/unifiedOrderLines'
import { useLineDecisions } from '@/state/useLineDecisions'
import { AdministrativeSections } from './AdministrativeSections'
import { InfoRows, MetricsTable, NotesTable, SectionHeading } from './DetailSections'
import { InteractionSection } from './InteractionSection'
import { LabsTabContent } from './LabsTabContent'
import { ProgressTabContent } from './ProgressTabContent'
import { UnifiedOrderLinesTable } from './UnifiedOrderLinesTable'
import { useReviewFindings } from './useReviewFindings'

export type OrderDetailTab = DetailTabId

function factorStatusTone(status: SixFactorStatus, hasSevere: boolean): SemanticTone {
  switch (status) {
    case 'co_van_de':
      return hasSevere ? 'danger' : 'warning'
    case 'thieu_du_lieu':
      return 'missing'
    case 'dat':
      return 'success'
    case 'chua_co_luat':
      return 'neutral'
  }
}

export interface OrderDetailViewProps {
  detail: ChiTietCa
  orderSelectionReady?: boolean
  aiTrangThai: TrangThaiAI
  aiKetQua: KetQuaAI | null
  aiTongHop?: readonly NhanDinh[]
  aiThoiGianMs: number | null
  aiCanhBao: readonly string[]
  aiCacBuoc?: readonly BuocAI[]
  aiDaChayMs?: number | null
  aiThuongLeMs?: number | null
  sessionFeedbackForCase: Readonly<Record<string, PhanHoiDaGhi>>
  onRerunAi: () => void
  isFeedbackSubmitting: (caId: string, id: string) => boolean
  getFeedbackError: (caId: string, id: string) => string | null
  onSubmitFeedback: (caId: string, payload: GuiPhanHoi) => Promise<boolean>
  onClearFeedbackError: (caId: string, id: string) => void
  onOpenEvidence: (target: EvidenceTarget, trigger: HTMLButtonElement) => void
  onAskAboutFinding: (finding: NhanDinh) => void
}

function EmptyBox({
  icon,
  title,
  description,
}: {
  icon: typeof FileText
  title: string
  description: string
}) {
  return (
    <div className="rounded-md border border-line bg-surface">
      <EmptyState icon={icon} title={title} description={description} />
    </div>
  )
}

function primaryDiagnosis(detail: ChiTietCa): string {
  const list = detail.tom_tat.chan_doan
  if (list.length === 0) {
    return 'Chưa ghi nhận'
  }
  return list
    .map((cd) => `${cd.noi_dung}${cd.ma_icd10 ? ` (${cd.ma_icd10})` : ''}`)
    .join('; ')
}

function MedicalRecordTabContent({
  detail,
  onOpenEvidence,
}: {
  detail: ChiTietCa
  onOpenEvidence: (target: EvidenceTarget, trigger: HTMLButtonElement) => void
}) {
  const { dinh_danh, tom_tat, chi_so } = detail

  const diagnosisSection = (
    <div className="flex flex-col gap-4">
      <InfoRows
        items={[
          { label: 'Chẩn đoán', value: primaryDiagnosis(detail), wide: true },
          {
            label: 'Dị ứng',
            value: parseLeadingSymbolLabel(dinh_danh.di_ung_text).text || 'Chưa ghi nhận',
          },
        ]}
      />
      <div className="flex flex-col gap-1.5">
        <span className="text-xs font-medium text-fg-subtle">Cơ địa đặc biệt</span>
        {tom_tat.co_dia.length > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {tom_tat.co_dia.map((item) => (
              <Badge key={item} tone="warning" variant="soft">
                {item}
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-sm text-fg-subtle">Không ghi nhận cơ địa đặc biệt.</p>
        )}
      </div>
    </div>
  )

  return (
    <div className="flex flex-col gap-7">
      <div className="flex flex-col gap-3">
        <AdministrativeSections
          identity={detail.dinh_danh_day_du}
          management={detail.quan_ly_nguoi_benh}
          history={detail.lich_su_vao_vien}
          diagnosisSection={diagnosisSection}
          legacy={
            detail.dinh_danh_day_du
              ? undefined
              : {
                  gioi_tuoi: dinh_danh.gioi_tuoi,
                  can_nang: dinh_danh.can_nang,
                  vao_vien: formatClinicalText(tom_tat.vao_vien_text),
                  nam_vien: tom_tat.nam_vien_text ? formatClinicalText(tom_tat.nam_vien_text) : null,
                  khoa: dinh_danh.khoa_loai,
                }
          }
        />
      </div>

      <section aria-label="Chỉ số lâm sàng" className="flex flex-col gap-2.5">
        <SectionHeading
          title="Chỉ số lâm sàng tính từ hồ sơ"
          aside="Tính bằng công thức, không do AI tính"
        />
        <MetricsTable
          metrics={chi_so}
          crclAbnormal={dinh_danh.crcl_bat_thuong}
          onOpenEvidence={onOpenEvidence}
        />
      </section>

      <section aria-label="Bất thường xét nghiệm" className="flex flex-col gap-2.5">
        <SectionHeading title="Giá trị cận lâm sàng ngoài ngưỡng" />
        {tom_tat.bat_thuong.length > 0 ? (
          <DataTable>
            <DataTableHeader>
              <tr>
                <DataTableHead>Xét nghiệm</DataTableHead>
                <DataTableHead align="right">Giá trị</DataTableHead>
                <DataTableHead>Đơn vị</DataTableHead>
                <DataTableHead>So với lần trước</DataTableHead>
                <DataTableHead>Thời điểm</DataTableHead>
              </tr>
            </DataTableHeader>
            <DataTableBody>
              {tom_tat.bat_thuong.map((bt, idx) => {
                const dir = parseTrendValue(bt.huong).direction
                const Arrow = dir === 'up' ? ArrowUp : dir === 'down' ? ArrowDown : null
                return (
                  <DataTableRow key={`${bt.ten}-${bt.thoi_diem_text}-${idx}`}>
                    <DataTableCell className="font-medium">{bt.ten}</DataTableCell>
                    <DataTableCell align="right" className="font-semibold text-danger-fg">
                      <span className="inline-flex items-center justify-end gap-1">
                        {Arrow ? (
                          <Arrow className="size-3.5" strokeWidth={2} aria-hidden="true" />
                        ) : null}
                        {formatClinicalText(bt.gia_tri_text)}
                      </span>
                    </DataTableCell>
                    <DataTableCell className="text-fg-subtle">
                      {formatClinicalText(bt.don_vi)}
                    </DataTableCell>
                    <DataTableCell className="text-fg-muted">
                      {bt.so_voi_truoc ? formatClinicalText(bt.so_voi_truoc) : '—'}
                    </DataTableCell>
                    <DataTableCell className="whitespace-nowrap tabular-nums">
                      {formatClinicalText(bt.thoi_diem_text)}
                    </DataTableCell>
                  </DataTableRow>
                )
              })}
            </DataTableBody>
          </DataTable>
        ) : (
          <p className="text-sm text-fg-subtle">
            {tom_tat.bat_thuong_ghi_chu
              ? formatClinicalText(tom_tat.bat_thuong_ghi_chu)
              : 'Không ghi nhận chỉ số bất thường.'}
          </p>
        )}
      </section>

      <section aria-label="Diễn biến gần nhất" className="flex flex-col gap-2.5">
        <SectionHeading title="Diễn biến gần nhất" />
        {tom_tat.dien_bien_moi_nhat ? (
          <NotesTable notes={[tom_tat.dien_bien_moi_nhat]} />
        ) : (
          <p className="text-sm text-fg-subtle">Chưa ghi nhận diễn biến mới nhất.</p>
        )}
      </section>
    </div>
  )
}

/** Màn hình chi tiết hồ sơ y lệnh: thanh 7 thẻ dính trên cùng, mặc định mở ở tab Y lệnh. */
export function OrderDetailView({
  detail,
  orderSelectionReady = true,
  aiTrangThai,
  aiKetQua,
  aiTongHop,
  aiThoiGianMs,
  aiCanhBao,
  aiCacBuoc,
  aiDaChayMs,
  aiThuongLeMs,
  sessionFeedbackForCase,
  onRerunAi,
  isFeedbackSubmitting,
  getFeedbackError,
  onSubmitFeedback,
  onClearFeedbackError,
  onOpenEvidence,
  onAskAboutFinding,
}: OrderDetailViewProps) {
  const [searchParams, setSearchParams] = useSearchParams()
  const { state: locationState } = useLocation()
  const [selectedDrug, setSelectedDrug] = useState<string | null>(null)
  const [factorsOpenByScope, setFactorsOpenByScope] = useState<Record<string, boolean>>({})
  const [aiOpenByScope, setAiOpenByScope] = useState<Record<string, boolean>>({})
  const [interactionOpen, setInteractionOpen] = useState<boolean>(false)
  const [prevCaId, setPrevCaId] = useState<string>(detail.ca_id)
  const [rejectedOrderId, setRejectedOrderId] = useState<string | null>(null)
  const [feedbackDrafts, setFeedbackDrafts] = useState<Record<string, FeedbackDraft>>({})
  const [pendingScrollTarget, setPendingScrollTarget] = useState<{
    id: string
    factor: FactorIndex | null
    tab?: DetailTabId
  } | null>(null)
  const tabTriggerRefs = useRef<Partial<Record<OrderDetailTab, HTMLButtonElement | null>>>({})
  const requestedOrderId = searchParams.get('yl')

  const { getDecisionsForCase, toggleAction, setComment } = useLineDecisions()
  const caseLineDecisions = getDecisionsForCase(detail.ca_id)

  const rawUnifiedLines = useMemo(() => flattenOrderLines(detail), [detail])
  const matchedLineForUrl = requestedOrderId
    ? rawUnifiedLines.find((line) => line.yLenhId === requestedOrderId) ?? null
    : null
  const [expandedSelection, setExpandedSelection] = useState<{
    caId: string
    requestedOrderId: string | null
    key: string | null
  } | null>(null)
  const expandedLineKey =
    expandedSelection &&
    expandedSelection.caId === detail.ca_id &&
    expandedSelection.requestedOrderId === requestedOrderId
      ? expandedSelection.key
      : (matchedLineForUrl?.key ?? null)

  const unmatchedOrderId =
    requestedOrderId !== null && matchedLineForUrl === null ? requestedOrderId : null
  const invalidOrderId = orderSelectionReady ? unmatchedOrderId : null
  const noticeOrderId = invalidOrderId ?? (requestedOrderId === null ? rejectedOrderId : null)

  useEffect(() => {
    if (invalidOrderId === null) return
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous)
      next.delete('yl')
      return next
    }, { replace: true, state: locationState })
  }, [invalidOrderId, locationState, setSearchParams])

  const clearSelectedDrug = () => setSelectedDrug(null)

  if (prevCaId !== detail.ca_id) {
    setPrevCaId(detail.ca_id)
    setSelectedDrug(null)
    setExpandedSelection(null)
    setFactorsOpenByScope({})
    setAiOpenByScope({})
    setRejectedOrderId(invalidOrderId)
    setFeedbackDrafts({})
    setPendingScrollTarget(null)
  } else {
    if (invalidOrderId !== null && invalidOrderId !== rejectedOrderId) {
      setRejectedOrderId(invalidOrderId)
    } else if (invalidOrderId === null && requestedOrderId !== null && rejectedOrderId !== null) {
      setRejectedOrderId(null)
    }
  }

  const activeTab = parseDetailTabParam(searchParams.get('tab'))
  const activeFactor = parseReviewFactorParam(searchParams.get('yt'))

  const updateFeedbackDraft = (id: string, draft: FeedbackDraft) => {
    setFeedbackDrafts((previous) => {
      if (draft.isEditing || draft.pendingAction !== null || draft.reasonGroup || draft.note) {
        return { ...previous, [id]: draft }
      }
      if (!(id in previous)) return previous
      const next = { ...previous }
      delete next[id]
      return next
    })
  }

  const handleTabChange = useCallback(
    (nextTab: string) => {
      const validTab = parseDetailTabParam(nextTab)
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          if (validTab === 'y_lenh') {
            next.delete('tab')
          } else {
            next.set('tab', validTab)
          }
          return next
        },
        { replace: true, state: locationState },
      )
      requestAnimationFrame(() => {
        tabTriggerRefs.current[validTab]?.scrollIntoView({
          block: 'nearest',
          inline: 'nearest',
        })
      })
    },
    [locationState, setSearchParams],
  )

  const handleSelectReviewFactor = useCallback(
    (target: 'tong_quan' | FactorIndex) => {
      setSearchParams(
        (prev) => updateReviewFactorParams(prev, target),
        { replace: true, state: locationState },
      )
    },
    [locationState, setSearchParams],
  )

  const { allAttention, allPassed, sixFactors } = useReviewFindings({
    detail,
    aiTrangThai,
    aiKetQua,
    sessionFeedbackForCase,
  })

  const resolvedAiItems = useMemo<NhanDinh[]>(() => {
    const rawAiTongHop =
      aiTongHop && aiTongHop.length > 0 ? aiTongHop : aiKetQua?.nhan_dinh?.ai_tong_hop
    if (rawAiTongHop && rawAiTongHop.length > 0) {
      return rawAiTongHop.map((item) => {
        const recorded = sessionFeedbackForCase[item.nhan_dinh_id] ?? item.phan_hoi
        return recorded === item.phan_hoi ? item : { ...item, phan_hoi: recorded }
      })
    }

    const collected: NhanDinh[] = []
    const seen = new Set<string>()
    for (const item of [...allAttention, ...allPassed]) {
      if (item.nguon_goc_ma !== 'luat') {
        if (!seen.has(item.nhan_dinh_id)) {
          seen.add(item.nhan_dinh_id)
          collected.push(item)
        }
        continue
      }
      const hasAiNote =
        (typeof item.dien_giai_ai === 'string' && item.dien_giai_ai.trim() !== '') ||
        (typeof item.de_xuat_ai === 'string' && item.de_xuat_ai.trim() !== '')
      if (hasAiNote) {
        const syntheticId = `ai-dien-giai|${item.nhan_dinh_id}`
        if (!seen.has(syntheticId)) {
          seen.add(syntheticId)
          collected.push({
            ...item,
            nhan_dinh_id: syntheticId,
            nhan_xet: item.dien_giai_ai?.trim() || item.nhan_xet,
            nguon_goc_ma: 'ai_da_kiem_chung',
            nguon_goc_nhan: 'AI · đã kiểm chứng',
          })
        }
      }
    }
    return collected
  }, [aiTongHop, aiKetQua, sessionFeedbackForCase, allAttention, allPassed])

  const partitionedFindings = useMemo(
    () =>
      partitionFindingsByLine(
        rawUnifiedLines,
        allAttention,
        allPassed,
        resolvedAiItems,
        detail.ma_tran_tuong_tac,
      ),
    [rawUnifiedLines, allAttention, allPassed, resolvedAiItems, detail.ma_tran_tuong_tac],
  )
  const unifiedLines = useMemo(
    () => sortOrderLinesByPriority(rawUnifiedLines, partitionedFindings),
    [rawUnifiedLines, partitionedFindings],
  )

  const caseWideRuleFindings = useMemo(
    () =>
      [...partitionedFindings.caseWideAttention, ...partitionedFindings.caseWidePassed].filter(
        (item) => item.nguon_goc_ma === 'luat',
      ),
    [partitionedFindings],
  )
  const caseWideAttentionCount = useMemo(
    () => caseWideRuleFindings.filter((item) => item.ket_luan_ma !== 'dat').length,
    [caseWideRuleFindings],
  )

  const handleToggleLine = useCallback(
    (lineKey: string) => {
      setExpandedSelection({
        caId: detail.ca_id,
        requestedOrderId,
        key: expandedLineKey === lineKey ? null : lineKey,
      })
    },
    [detail.ca_id, expandedLineKey, requestedOrderId],
  )

  const handleOpenFactorInReviewTab = useCallback(
    (factor: FactorIndex) => {
      setSearchParams(
        (prev) => {
          const next = updateReviewFactorParams(prev, factor)
          next.set('tab', 'tham_dinh')
          return next
        },
        { replace: true, state: locationState },
      )
    },
    [locationState, setSearchParams],
  )

  const currentFactor =
    activeFactor === 'tong_quan'
      ? null
      : (sixFactors.find((factor) => factor.index === activeFactor) ?? null)

  const allRuleFindings = useMemo(
    () => [...allAttention, ...allPassed].filter((item) => item.nguon_goc_ma === 'luat'),
    [allAttention, allPassed],
  )

  const factorAttention = useMemo(
    () =>
      activeFactor === 'tong_quan'
        ? allAttention
        : allAttention.filter((item) => factorIndexOf(item.yeu_to) === activeFactor),
    [activeFactor, allAttention],
  )
  const factorRuleFindings = useMemo(
    () =>
      activeFactor === 'tong_quan'
        ? allRuleFindings
        : allRuleFindings.filter((item) => factorIndexOf(item.yeu_to) === activeFactor),
    [activeFactor, allRuleFindings],
  )
  const factorAiItems = useMemo(
    () =>
      activeFactor === 'tong_quan'
        ? resolvedAiItems
        : resolvedAiItems.filter((item) => factorIndexOf(item.yeu_to) === activeFactor),
    [activeFactor, resolvedAiItems],
  )

  const filteredRuleFindings = useMemo(
    () => filterFindingsByDrug(factorRuleFindings, selectedDrug),
    [factorRuleFindings, selectedDrug],
  )
  const filteredAiItems = useMemo(
    () => filterFindingsByDrug(factorAiItems, selectedDrug),
    [factorAiItems, selectedDrug],
  )
  const filteredAttention = useMemo(
    () => filterFindingsByDrug(factorAttention, selectedDrug),
    [factorAttention, selectedDrug],
  )

  const reviewScopeKey = String(activeFactor)
  const factorsOpen = factorsOpenByScope[reviewScopeKey] ?? true
  const aiOpen = aiOpenByScope[reviewScopeKey] ?? false
  const handleFactorsOpenChange = useCallback(
    (nextOpen: boolean) => {
      setFactorsOpenByScope((prev) => ({ ...prev, [reviewScopeKey]: nextOpen }))
    },
    [reviewScopeKey],
  )
  const handleAiOpenChange = useCallback(
    (nextOpen: boolean) => {
      setAiOpenByScope((prev) => ({ ...prev, [reviewScopeKey]: nextOpen }))
    },
    [reviewScopeKey],
  )

  const progressTotalCount = detail.chi_tiet.dien_bien.length + (detail.phieu_dieu_tri?.length ?? 0)

  const aiSummary = useMemo(() => countAiSummary(aiKetQua), [aiKetQua])
  const orderTimeText = useMemo(
    () => extractOrderTimeText(detail.chi_tiet.y_lenh.thong_tin_text),
    [detail.chi_tiet.y_lenh.thong_tin_text],
  )

  const interactionFlaggedCount = useMemo(() => {
    if (!detail.ma_tran_tuong_tac) return null
    return detail.ma_tran_tuong_tac.cap.filter(
      (pair) =>
        pair.muc === 'nghiem_trong' ||
        pair.muc === 'can_luu_y' ||
        pair.muc === 'thieu_du_lieu',
    ).length
  }, [detail.ma_tran_tuong_tac])

  const handleOpenFindingInOrderTab = useCallback(
    (findingId: string) => {
      const targetLine = unifiedLines.find((line) => {
        const bucket = partitionedFindings.byLineKey[line.key]
        return (
          bucket?.attention.some((item) => item.nhan_dinh_id === findingId) ||
          bucket?.passed.some((item) => item.nhan_dinh_id === findingId) ||
          bucket?.ai.some((item) => item.nhan_dinh_id === findingId)
        )
      })
      if (targetLine) {
        setExpandedSelection({
          caId: detail.ca_id,
          requestedOrderId,
          key: targetLine.key,
        })
      }
      if (activeTab !== 'y_lenh') {
        handleTabChange('y_lenh')
      }
      setPendingScrollTarget({ id: findingId, factor: null, tab: 'y_lenh' })
    },
    [
      activeTab,
      detail.ca_id,
      handleTabChange,
      partitionedFindings.byLineKey,
      requestedOrderId,
      unifiedLines,
    ],
  )

  const handleOpenFinding = useCallback(
    (findingId: string) => {
      setSelectedDrug(null)
      const inAi = resolvedAiItems.find((item) => item.nhan_dinh_id === findingId)
      const targetFinding =
        allRuleFindings.find((item) => item.nhan_dinh_id === findingId) ??
        inAi ??
        allAttention.find((item) => item.nhan_dinh_id === findingId) ??
        allPassed.find((item) => item.nhan_dinh_id === findingId) ??
        null
      const targetFactor = targetFinding ? factorIndexOf(targetFinding.yeu_to) : null
      const scopeKey =
        activeFactor === 'tong_quan' ? 'tong_quan' : String(targetFactor ?? activeFactor)

      if (inAi) {
        setAiOpenByScope((prev) => ({ ...prev, [scopeKey]: true }))
      } else if (targetFinding) {
        setFactorsOpenByScope((prev) => ({ ...prev, [scopeKey]: true }))
      }

      if (
        targetFactor !== null &&
        activeFactor !== 'tong_quan' &&
        activeFactor !== targetFactor
      ) {
        setSearchParams(
          (prev) => updateReviewFactorParams(prev, targetFactor),
          { replace: true, state: locationState },
        )
        setPendingScrollTarget({ id: findingId, factor: targetFactor })
        return
      }

      setPendingScrollTarget({ id: findingId, factor: null })
    },
    [activeFactor, allAttention, allPassed, allRuleFindings, locationState, resolvedAiItems, setSearchParams],
  )

  useEffect(() => {
    if (!pendingScrollTarget) {
      return
    }
    if (pendingScrollTarget.tab && activeTab !== pendingScrollTarget.tab) {
      return
    }
    if (
      pendingScrollTarget.factor !== null &&
      activeFactor !== 'tong_quan' &&
      activeFactor !== pendingScrollTarget.factor
    ) {
      return
    }
    const targetId = pendingScrollTarget.id
    let cancelled = false
    const raf = requestAnimationFrame(() => {
      if (cancelled) {
        return
      }
      document
        .getElementById(`finding-${targetId}`)
        ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      setPendingScrollTarget(null)
    })
    return () => {
      cancelled = true
      cancelAnimationFrame(raf)
    }
  }, [pendingScrollTarget, activeTab, activeFactor, expandedLineKey, factorsOpenByScope, aiOpenByScope])

  const selectedDrugFilterChip = selectedDrug ? (
    <div className="inline-flex items-center gap-1.5 rounded-sm border border-primary-line bg-primary-soft px-2.5 py-1 text-xs text-primary">
      <span>Đang lọc: {selectedDrug}</span>
      <button
        type="button"
        onClick={() => setSelectedDrug(null)}
        aria-label="Bỏ lọc theo thuốc"
        className="inline-flex cursor-pointer items-center gap-0.5 rounded-sm px-1 hover:bg-surface/60"
      >
        <X className="size-3" strokeWidth={1.75} aria-hidden="true" />
        <span>Bỏ lọc</span>
      </button>
    </div>
  ) : null

  const hasSevereInFactor = factorAttention.some(
    (item) => item.muc_do_ma === 'nghiem_trong',
  )

  return (
    <Tabs value={activeTab} onValueChange={handleTabChange} className="detail-sticky-host flex flex-col">
      {/* 1. Thanh 6 thẻ dính ở mép trên cùng khi cuộn */}
      <div className="detail-sticky-bar">
        <div className="detail-sticky-inner">
          <div className="mx-auto w-full max-w-[1200px] px-5">
            <TabsList
              aria-label="Các thẻ hồ sơ bệnh án và thẩm định y lệnh"
              className="border-b-0 px-0 gap-3"
            >
              <TabsTrigger
                value="ho_so_benh_an"
                ref={(el) => {
                  tabTriggerRefs.current.ho_so_benh_an = el
                }}
              >
                Hồ sơ bệnh án
              </TabsTrigger>
              <TabsTrigger
                value="y_lenh"
                ref={(el) => {
                  tabTriggerRefs.current.y_lenh = el
                }}
              >
                Y lệnh ({unifiedLines.length})
              </TabsTrigger>
              <TabsTrigger
                value="tuong_tac"
                ref={(el) => {
                  tabTriggerRefs.current.tuong_tac = el
                }}
              >
                {interactionFlaggedCount !== null
                  ? `Ma trận tương tác (${interactionFlaggedCount})`
                  : 'Ma trận tương tác'}
              </TabsTrigger>
              <TabsTrigger
                value="xet_nghiem"
                ref={(el) => {
                  tabTriggerRefs.current.xet_nghiem = el
                }}
              >
                Xét nghiệm ({detail.chi_tiet.xet_nghiem.length})
              </TabsTrigger>
              <TabsTrigger
                value="vi_sinh"
                ref={(el) => {
                  tabTriggerRefs.current.vi_sinh = el
                }}
              >
                Vi sinh ({detail.chi_tiet.vi_sinh.length})
              </TabsTrigger>
              <TabsTrigger
                value="dien_bien"
                ref={(el) => {
                  tabTriggerRefs.current.dien_bien = el
                }}
              >
                Diễn biến ({progressTotalCount})
              </TabsTrigger>
              <TabsTrigger
                value="tham_dinh"
                aria-label="Thẩm định"
                ref={(el) => {
                  tabTriggerRefs.current.tham_dinh = el
                }}
              >
                <span className="inline-flex items-center gap-1.5">
                  <span>Thẩm định</span>
                  <span className="font-mono text-2xs text-fg-subtle tabular-nums">
                    ({allAttention.length})
                  </span>
                </span>
              </TabsTrigger>
            </TabsList>
          </div>
        </div>
      </div>

      {/* 2. Nội dung từng thẻ đặt thẳng trên canvas rộng thoáng, không lồng khung dư thừa */}
      <div className="mx-auto w-full max-w-[1200px] px-5 py-5 flex flex-col gap-5">
        {!orderSelectionReady && unmatchedOrderId !== null ? (
          <p role="status" className="text-xs text-fg-muted">Đang đối chiếu y lệnh trong liên kết…</p>
        ) : noticeOrderId !== null ? (
          <p role="status" className="text-xs text-fg-muted">
            {noticeOrderId ? `Y lệnh ${noticeOrderId} không có trong danh sách.` : 'Mã y lệnh trong liên kết bị trống.'}
          </p>
        ) : null}
        <TabsContent value="ho_so_benh_an">
          <MedicalRecordTabContent detail={detail} onOpenEvidence={onOpenEvidence} />
        </TabsContent>

        <TabsContent value="y_lenh" className="flex flex-col gap-6">
          <AiStatusBar
            trangThai={aiTrangThai}
            thoiGianMs={aiThoiGianMs}
            coDienGiai={aiSummary.coDienGiai}
            doAiThem={aiSummary.doAiThem}
            canhBao={aiCanhBao}
            onRerun={onRerunAi}
            cacBuoc={aiCacBuoc}
            daChayMs={aiDaChayMs}
            thuongLeMs={aiThuongLeMs}
          />

          {caseWideRuleFindings.length > 0 || partitionedFindings.caseWideAi.length > 0 ? (
            <section aria-label="Nhận định chung toàn hồ sơ" className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold tracking-tight text-fg">
                  Nhận định chung toàn hồ sơ
                </h2>
                {caseWideAttentionCount > 0 ? (
                  <Badge tone="neutral" variant="soft" className="border-transparent tabular-nums">
                    {caseWideAttentionCount} mục cần chú ý
                  </Badge>
                ) : null}
              </div>
              {caseWideRuleFindings.length > 0 ? (
                <FactorsFindingsTable
                  caId={detail.ca_id}
                  findings={caseWideRuleFindings}
                  chiSo={detail.chi_so}
                  nhomLyDo={detail.nhom_ly_do}
                  showDrugColumn
                  feedbackDrafts={feedbackDrafts}
                  onFeedbackDraftChange={updateFeedbackDraft}
                  isFeedbackSubmitting={isFeedbackSubmitting}
                  getFeedbackError={getFeedbackError}
                  onSubmitFeedback={onSubmitFeedback}
                  onClearFeedbackError={onClearFeedbackError}
                  onOpenEvidence={onOpenEvidence}
                  onAskAboutFinding={onAskAboutFinding}
                  onOpenFactorInReviewTab={handleOpenFactorInReviewTab}
                />
              ) : null}
              <AiFindingsSection
                caId={detail.ca_id}
                items={partitionedFindings.caseWideAi}
                aiTrangThai={aiTrangThai}
                chiSo={detail.chi_so}
                showDrugColumn
                nhomLyDo={detail.nhom_ly_do}
                feedbackDrafts={feedbackDrafts}
                onFeedbackDraftChange={updateFeedbackDraft}
                isFeedbackSubmitting={isFeedbackSubmitting}
                getFeedbackError={getFeedbackError}
                onSubmitFeedback={onSubmitFeedback}
                onClearFeedbackError={onClearFeedbackError}
                onOpenEvidence={onOpenEvidence}
                onAskAboutFinding={onAskAboutFinding}
                onOpenFactorInReviewTab={handleOpenFactorInReviewTab}
              />
            </section>
          ) : null}

          <section aria-label="Chi tiết y lệnh" className="flex flex-col gap-2.5">
            <SectionHeading
              title="Chi tiết y lệnh"
              aside={`${unifiedLines.length} dòng thuốc`}
            />
            <UnifiedOrderLinesTable
              caId={detail.ca_id}
              lines={unifiedLines}
              partitioned={partitionedFindings}
              expandedLineKey={expandedLineKey}
              onToggleLine={handleToggleLine}
              chiSo={detail.chi_so}
              nhomLyDo={detail.nhom_ly_do}
              feedbackDrafts={feedbackDrafts}
              onFeedbackDraftChange={updateFeedbackDraft}
              isFeedbackSubmitting={isFeedbackSubmitting}
              getFeedbackError={getFeedbackError}
              onSubmitFeedback={onSubmitFeedback}
              onClearFeedbackError={onClearFeedbackError}
              onOpenEvidence={onOpenEvidence}
              onAskAboutFinding={onAskAboutFinding}
              onOpenFactorInReviewTab={handleOpenFactorInReviewTab}
              aiTrangThai={aiTrangThai}
              lineDecisions={caseLineDecisions}
              onToggleLineDecision={(lineKey, action) =>
                toggleAction(detail.ca_id, lineKey, action)
              }
              onSaveLineComment={(lineKey, comment) =>
                setComment(detail.ca_id, lineKey, comment)
              }
            />
            <p className="text-xs text-fg-subtle">
              Bấm một dòng thuốc để mở thông tin chi tiết và toàn bộ nhận định của thuốc đó.
            </p>
          </section>
        </TabsContent>

        <TabsContent value="tuong_tac" className="flex flex-col gap-6">
          <section
            id="order-interaction-section"
            aria-label="Ma trận tương tác thuốc"
            className="flex flex-col gap-2.5"
          >
            <InteractionSection
              open={interactionOpen}
              onOpenChange={setInteractionOpen}
              choDuyet={detail.chi_tiet.y_lenh.cho_duyet}
              dangDung={detail.chi_tiet.y_lenh.dang_dung}
              maTranTuongTac={detail.ma_tran_tuong_tac}
              nhanDinh={{
                can_chu_y: allAttention,
                dat: allPassed,
                yeu_to_chua_kiem: detail.nhan_dinh.yeu_to_chua_kiem,
              }}
              onOpenFinding={handleOpenFindingInOrderTab}
            />
          </section>
        </TabsContent>

        <TabsContent value="xet_nghiem">
          <LabsTabContent
            key={detail.ca_id}
            labs={detail.chi_tiet.xet_nghiem}
            orderTimeText={orderTimeText}
          />
        </TabsContent>

        <TabsContent value="vi_sinh">
          {detail.chi_tiet.vi_sinh.length > 0 ? (
            <div className="flex flex-col gap-3">
              {detail.chi_tiet.vi_sinh.map((vs, idx) => (
                <Card
                  key={`${vs.benh_pham}-${vs.lay_mau_text}-${idx}`}
                  className="flex flex-col gap-3 p-4"
                >
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-fg tabular-nums">
                    <span>
                      <span className="text-fg-subtle">Bệnh phẩm: </span>
                      <span className="font-medium text-fg">{vs.benh_pham}</span>
                    </span>
                    <span>
                      <span className="text-fg-subtle">Lấy mẫu: </span>
                      <span className="font-mono text-xs">
                        {formatClinicalText(vs.lay_mau_text)}
                      </span>
                    </span>
                    <span>
                      <span className="text-fg-subtle">Vi khuẩn: </span>
                      <span className="font-medium text-fg">
                        {vs.vi_khuan || 'Chưa phân lập vi khuẩn'}
                      </span>
                    </span>
                  </div>

                  {vs.khang_sinh_do.length > 0 ? (
                    <DataTable>
                      <DataTableHeader>
                        <tr>
                          <DataTableHead>Hoạt chất</DataTableHead>
                          <DataTableHead>Kết quả</DataTableHead>
                          <DataTableHead align="right">MIC</DataTableHead>
                          <DataTableHead>Đơn hiện tại</DataTableHead>
                        </tr>
                      </DataTableHeader>
                      <DataTableBody>
                        {vs.khang_sinh_do.map((ksd, kIdx) => (
                          <DataTableRow
                            key={`${ksd.hoat_chat}-${kIdx}`}
                            tone={ksd.dang_ke ? 'primary' : undefined}
                          >
                            <DataTableCell
                              className={ksd.dang_ke ? 'font-semibold text-fg' : undefined}
                            >
                              {ksd.hoat_chat}
                            </DataTableCell>
                            <DataTableCell className="font-mono">{ksd.ket_qua}</DataTableCell>
                            <DataTableCell align="right" className="font-mono">
                              {ksd.mic_text}
                            </DataTableCell>
                            <DataTableCell>
                              {ksd.dang_ke ? (
                                <Badge
                                  tone="neutral"
                                  variant="soft"
                                  icon={<Pill className="size-3.5" strokeWidth={1.75} />}
                                >
                                  Đang kê
                                </Badge>
                              ) : null}
                            </DataTableCell>
                          </DataTableRow>
                        ))}
                      </DataTableBody>
                    </DataTable>
                  ) : null}
                </Card>
              ))}
            </div>
          ) : (
            <div className="rounded-md border border-line bg-surface">
              <EmptyState
                icon={FileText}
                title="Chưa có kết quả vi sinh"
                description="Ca bệnh này chưa ghi nhận kết quả nuôi cấy vi sinh."
              />
            </div>
          )}
        </TabsContent>

        <TabsContent value="dien_bien">
          <ProgressTabContent detail={detail} onFollowOrder={clearSelectedDrug} />
        </TabsContent>

        <TabsContent value="tham_dinh" className="flex flex-col gap-5">
          {!currentFactor ? (
            <section aria-label="Nhận định thẩm định" className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold tracking-tight text-fg">Nhận định</h2>
                  <Badge
                    tone={filteredAttention.length > 0 ? 'neutral' : 'success'}
                    variant="soft"
                    className="border-transparent tabular-nums"
                  >
                    {filteredAttention.length} mục cần chú ý
                  </Badge>
                </div>

                {selectedDrugFilterChip}
              </div>

              <AiStatusBar
                trangThai={aiTrangThai}
                thoiGianMs={aiThoiGianMs}
                coDienGiai={aiSummary.coDienGiai}
                doAiThem={aiSummary.doAiThem}
                canhBao={aiCanhBao}
                onRerun={onRerunAi}
                cacBuoc={aiCacBuoc}
                daChayMs={aiDaChayMs}
                thuongLeMs={aiThuongLeMs}
              />

              {Object.entries(feedbackDrafts).filter(([id]) =>
                !allAttention.some((finding) => finding.nhan_dinh_id === id) &&
                !resolvedAiItems.some((finding) => finding.nhan_dinh_id === id),
              ).map(([id, draft]) => (
                <InlineAlert key={id} tone="neutral" title="Bản nháp phản hồi">
                  <div className="flex flex-col gap-1.5">
                    <p>Nhận định đã thay đổi. Bản nháp của bạn vẫn còn.</p>
                    {draft.reasonGroup ? <p>{draft.reasonGroup}</p> : null}
                    {draft.note ? <p className="whitespace-pre-wrap break-words">{draft.note}</p> : null}
                    <Button variant="ghost" size="sm" className="self-start"
                      onClick={() => updateFeedbackDraft(id, EMPTY_FEEDBACK_DRAFT)}>Xóa bản nháp</Button>
                  </div>
                </InlineAlert>
              ))}

              <FactorsFindingsTable
                key={`factors-${detail.ca_id}-tong_quan`}
                caId={detail.ca_id}
                findings={filteredRuleFindings}
                chiSo={detail.chi_so}
                nhomLyDo={detail.nhom_ly_do}
                showDrugColumn
                open={factorsOpen}
                onOpenChange={handleFactorsOpenChange}
                feedbackDrafts={feedbackDrafts}
                onFeedbackDraftChange={updateFeedbackDraft}
                isFeedbackSubmitting={isFeedbackSubmitting}
                getFeedbackError={getFeedbackError}
                onSubmitFeedback={onSubmitFeedback}
                onClearFeedbackError={onClearFeedbackError}
                onOpenEvidence={onOpenEvidence}
                onAskAboutFinding={onAskAboutFinding}
                onOpenFactorInReviewTab={handleSelectReviewFactor}
                emptyMessage={
                  selectedDrug
                    ? `Không có nhận định cần chú ý cho ${selectedDrug}.`
                    : `Không có mục cần chú ý trong phạm vi ${detail.nhan_dinh.so_luat_da_chay} luật đã chạy.`
                }
              />

              <AiFindingsSection
                key={`ai-${detail.ca_id}-tong_quan`}
                caId={detail.ca_id}
                items={filteredAiItems}
                aiTrangThai={aiTrangThai}
                chiSo={detail.chi_so}
                showDrugColumn
                open={aiOpen}
                onOpenChange={handleAiOpenChange}
                nhomLyDo={detail.nhom_ly_do}
                feedbackDrafts={feedbackDrafts}
                onFeedbackDraftChange={updateFeedbackDraft}
                isFeedbackSubmitting={isFeedbackSubmitting}
                getFeedbackError={getFeedbackError}
                onSubmitFeedback={onSubmitFeedback}
                onClearFeedbackError={onClearFeedbackError}
                onOpenEvidence={onOpenEvidence}
                onAskAboutFinding={onAskAboutFinding}
                onOpenFactorInReviewTab={handleSelectReviewFactor}
              />
            </section>
          ) : (
            <>
              <section
                aria-label={`${currentFactor.index}. ${currentFactor.title}`}
                className="flex flex-col gap-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-semibold tracking-tight text-fg">
                      {currentFactor.index}. {currentFactor.title}
                    </h2>
                    <Badge
                      tone={factorStatusTone(currentFactor.status, hasSevereInFactor)}
                      variant="soft"
                      icon={<FactorStatusIcon status={currentFactor.status} />}
                    >
                      {currentFactor.statusLabel}
                    </Badge>
                    {filteredAttention.length > 0 ? (
                      <Badge
                        tone="neutral"
                        variant="soft"
                        className="border-transparent tabular-nums"
                      >
                        {filteredAttention.length} mục cần chú ý
                      </Badge>
                    ) : null}
                  </div>

                  {selectedDrugFilterChip}
                </div>

                {currentFactor.status === 'chua_co_luat' ? (
                  <EmptyBox
                    icon={MinusCircle}
                    title="Chưa có luật cho yếu tố này"
                    description="Hệ thống chưa có quy tắc kiểm tra tự động cho yếu tố này."
                  />
                ) : (
                  <>
                    <FactorsFindingsTable
                      key={`factors-${detail.ca_id}-${currentFactor.index}`}
                      caId={detail.ca_id}
                      findings={filteredRuleFindings}
                      chiSo={detail.chi_so}
                      nhomLyDo={detail.nhom_ly_do}
                      showDrugColumn
                      open={factorsOpen}
                      onOpenChange={handleFactorsOpenChange}
                      feedbackDrafts={feedbackDrafts}
                      onFeedbackDraftChange={updateFeedbackDraft}
                      isFeedbackSubmitting={isFeedbackSubmitting}
                      getFeedbackError={getFeedbackError}
                      onSubmitFeedback={onSubmitFeedback}
                      onClearFeedbackError={onClearFeedbackError}
                      onOpenEvidence={onOpenEvidence}
                      onAskAboutFinding={onAskAboutFinding}
                      emptyMessage={
                        selectedDrug
                          ? `Không có nhận định cần chú ý cho ${selectedDrug} ở yếu tố ${currentFactor.index} (${currentFactor.title}).`
                          : `Không có mục cần chú ý ở yếu tố ${currentFactor.index} (${currentFactor.title}) trong phạm vi ${detail.nhan_dinh.so_luat_da_chay} luật đã chạy.`
                      }
                    />

                    <AiFindingsSection
                      key={`ai-${detail.ca_id}-${currentFactor.index}`}
                      caId={detail.ca_id}
                      items={filteredAiItems}
                      aiTrangThai={aiTrangThai}
                      chiSo={detail.chi_so}
                      showDrugColumn
                      open={aiOpen}
                      onOpenChange={handleAiOpenChange}
                      nhomLyDo={detail.nhom_ly_do}
                      feedbackDrafts={feedbackDrafts}
                      onFeedbackDraftChange={updateFeedbackDraft}
                      isFeedbackSubmitting={isFeedbackSubmitting}
                      getFeedbackError={getFeedbackError}
                      onSubmitFeedback={onSubmitFeedback}
                      onClearFeedbackError={onClearFeedbackError}
                      onOpenEvidence={onOpenEvidence}
                      onAskAboutFinding={onAskAboutFinding}
                    />
                  </>
                )}
              </section>

              {currentFactor.index === 4 ? (
                <section
                  id="interaction-section"
                  aria-label="Tương tác thuốc"
                  className="flex flex-col gap-2.5"
                >
                  <InteractionSection
                    open={interactionOpen}
                    onOpenChange={setInteractionOpen}
                    choDuyet={detail.chi_tiet.y_lenh.cho_duyet}
                    dangDung={detail.chi_tiet.y_lenh.dang_dung}
                    maTranTuongTac={detail.ma_tran_tuong_tac}
                    nhanDinh={{
                      can_chu_y: allAttention,
                      dat: allPassed,
                      yeu_to_chua_kiem: detail.nhan_dinh.yeu_to_chua_kiem,
                    }}
                    onOpenFinding={handleOpenFinding}
                  />
                </section>
              ) : null}
            </>
          )}
        </TabsContent>
      </div>
    </Tabs>
  )
}
