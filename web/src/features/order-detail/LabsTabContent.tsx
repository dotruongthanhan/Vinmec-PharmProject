import { ArrowDown, ArrowUp, ChevronRight, FileText } from 'lucide-react'
import { Fragment, useState } from 'react'
import type { ChiTietXetNghiemDong } from '@/api/types'
import { Badge } from '@/components/ui/badge'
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
import { SingleLabTrendChart } from '@/features/charts/LabTrendChart'
import { cn } from '@/lib/cn'
import { formatClinicalText, formatReadableDateTime, parseTrendValue } from '@/lib/displayFormat'
import { parseVietnameseNumber } from '@/lib/labChart'

export interface LabsTabContentProps {
  labs: readonly ChiTietXetNghiemDong[]
  orderTimeText?: string | null
}

function labAssessmentLabel(lab: ChiTietXetNghiemDong): string {
  const parsedValue = parseTrendValue(lab.gia_tri_text)
  const dir = parseTrendValue(lab.huong ?? '').direction ?? parsedValue.direction
  if (!lab.ngoai_nguong) {
    return 'Trong tham chiếu'
  }
  if (dir === 'up') return 'Cao hơn tham chiếu'
  if (dir === 'down') return 'Thấp hơn tham chiếu'
  return 'Ngoài tham chiếu'
}

/** Tab Xét nghiệm: bảng phẳng theo từng lần đo (7 cột), bấm hàng mở rộng đồ thị diễn biến ngay bên dưới chỉ số đó. */
export function LabsTabContent({ labs, orderTimeText }: LabsTabContentProps) {
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null)

  if (labs.length === 0) {
    return (
      <div className="rounded-md border border-line bg-surface">
        <EmptyState
          icon={FileText}
          title="Chưa có kết quả xét nghiệm"
          description="Ca bệnh này chưa ghi nhận dữ liệu xét nghiệm cận lâm sàng."
        />
      </div>
    )
  }

  const toggleRow = (idx: number) => {
    setSelectedIndex((prev) => (prev === idx ? null : idx))
  }

  return (
    <div className="flex flex-col gap-5">
      <section aria-label="Bảng xét nghiệm" className="flex flex-col gap-2.5">
        <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-base font-semibold tracking-tight text-fg">Kết quả xét nghiệm</h2>
          <p className="min-w-0 break-words text-xs text-fg-subtle">Bấm vào một hàng để xem đồ thị diễn biến chỉ số</p>
        </div>

        <DataTable className="ui3-labs-table" wrapperClassName="overflow-x-hidden">
          <DataTableHeader>
            <tr>
              <DataTableHead className="w-10">STT</DataTableHead>
              <DataTableHead>Chỉ số xét nghiệm</DataTableHead>
              <DataTableHead className="ui3-labs-wide">Đơn vị</DataTableHead>
              <DataTableHead align="right">Kết quả</DataTableHead>
              <DataTableHead className="ui3-labs-wide">Khoảng tham chiếu</DataTableHead>
              <DataTableHead>Thời gian đo</DataTableHead>
              <DataTableHead>Đánh giá</DataTableHead>
            </tr>
          </DataTableHeader>
          <DataTableBody>
            {labs.map((lab, idx) => {
              const isSelected = selectedIndex === idx
              const isNumeric = parseVietnameseNumber(lab.gia_tri_text) !== null
              const parsedValue = parseTrendValue(lab.gia_tri_text)
              const dir = parseTrendValue(lab.huong ?? '').direction ?? parsedValue.direction
              const Arrow = dir === 'up' ? ArrowUp : dir === 'down' ? ArrowDown : null

              return (
                <Fragment key={`${lab.ten}-${lab.thoi_diem_text}-${idx}`}>
                  <DataTableRow
                    tabIndex={0}
                    aria-selected={isSelected}
                    aria-expanded={isSelected}
                    data-selected={isSelected ? 'true' : undefined}
                    onClick={() => toggleRow(idx)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        toggleRow(idx)
                      }
                    }}
                    className={cn(
                      'cursor-pointer',
                      isSelected && 'bg-primary-soft/65 hover:bg-primary-soft border-l-2 border-l-primary font-bold',
                    )}
                  >
                    <DataTableCell className={cn('text-fg-subtle', isSelected && 'font-bold text-fg')}>
                      {idx + 1}
                    </DataTableCell>
                    <DataTableCell className={cn('font-medium', isSelected && 'font-bold')}>
                      <span className="inline-flex items-center gap-1.5">
                        <ChevronRight
                          className={cn(
                            'size-3.5 shrink-0 text-fg-subtle transition-transform duration-150',
                            isSelected && 'rotate-90 text-primary',
                          )}
                          strokeWidth={2}
                          aria-hidden="true"
                        />
                        <span>{lab.ten}</span>
                      </span>
                    </DataTableCell>
                    <DataTableCell className={cn('ui3-labs-wide text-fg-subtle', isSelected && 'font-bold text-fg')}>
                      {formatClinicalText(lab.don_vi || '—')}
                    </DataTableCell>
                    <DataTableCell
                      align="right"
                      className={cn(
                        'break-words',
                        lab.ngoai_nguong && 'bg-danger-bg/60 font-semibold text-danger-fg',
                        isSelected && 'font-bold',
                      )}
                    >
                      <span className="inline-flex items-center justify-end gap-1">
                        {lab.ngoai_nguong && Arrow ? (
                          <Arrow className="size-3.5" strokeWidth={2} aria-hidden="true" />
                        ) : null}
                        {formatClinicalText(parsedValue.text)} <span className="ui3-labs-compact">{formatClinicalText(lab.don_vi || '—')}</span>
                      </span>
                      <div className="ui3-labs-compact text-xs text-fg-muted">{formatClinicalText(lab.khoang_tham_chieu || '—')}</div>
                    </DataTableCell>
                    <DataTableCell className={cn('ui3-labs-wide text-fg-muted tabular-nums', isSelected && 'font-bold text-fg')}>
                      {formatClinicalText(lab.khoang_tham_chieu || '—')}
                    </DataTableCell>
                    <DataTableCell className={cn('break-words tabular-nums', isSelected && 'font-bold')}>
                      {formatReadableDateTime(lab.thoi_diem_text)}
                    </DataTableCell>
                    <DataTableCell className={cn('break-words whitespace-normal', isSelected && 'font-bold')}>
                      {lab.ngoai_nguong ? (
                        <Badge tone="danger" variant="soft" className="max-w-full whitespace-normal">
                          {labAssessmentLabel(lab)}
                        </Badge>
                      ) : (
                        <span className={cn('text-xs text-fg-subtle', isSelected && 'font-bold text-fg')}>
                          Trong tham chiếu
                        </span>
                      )}
                    </DataTableCell>
                  </DataTableRow>

                  {isSelected ? (
                    <tr className="border-b border-line bg-surface-muted/40">
                      {([['wide', 7], ['compact', 5]] as const).map(([mode, span]) => (
                        <td key={mode} colSpan={span} className={`ui3-labs-detail-${mode} !p-0`}>
                          <div
                            className="ui3-expanded p-3"
                            aria-label={`Diễn biến ${lab.ten} của bệnh nhân`}
                          >
                            {isNumeric ? (
                              <SingleLabTrendChart
                                xetNghiem={labs}
                                metricName={lab.ten}
                                orderTimeText={orderTimeText}
                                selectedMatch={{
                                  thoiDiemText: lab.thoi_diem_text,
                                  giaTriText: lab.gia_tri_text,
                                }}
                                onClose={() => setSelectedIndex(null)}
                              />
                            ) : (
                              <InlineAlert tone="neutral" title={`Diễn biến ${lab.ten} của bệnh nhân`}>
                                Kết quả định tính ({formatClinicalText(lab.gia_tri_text)}) không có trục số để vẽ đồ thị.
                              </InlineAlert>
                            )}
                          </div>
                        </td>
                      ))}
                    </tr>
                  ) : null}
                </Fragment>
              )
            })}
          </DataTableBody>
        </DataTable>
      </section>
    </div>
  )
}
