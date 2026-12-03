import {
  Circle,
  CircleAlert,
  CircleCheck,
  CircleSlash,
  LoaderCircle,
} from 'lucide-react'
import { useState } from 'react'
import type { BuocAI, ThongTinBuocAI, TrangThaiBuocAI } from '@/api/types'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { AI_STEP_STATUS_LABELS, formatAiDuration } from '@/lib/aiReview'
import { cn } from '@/lib/cn'

/** Ánh xạ danh sách bước sang bản đồ mã bước → trạng thái để theo dõi đổi trạng thái. */
// oxlint-disable-next-line react/only-export-components
export function toStepStatusMap(steps: readonly BuocAI[]): Record<string, TrangThaiBuocAI> {
  const map: Record<string, TrangThaiBuocAI> = {}
  for (const step of steps) {
    map[step.ma] = step.trang_thai
  }
  return map
}

/** Biểu tượng trạng thái cho từng bước AI (luôn đi kèm chữ ẩn cho trình đọc màn hình). */
export function AiStepStatusIcon({ status }: { status: TrangThaiBuocAI }) {
  switch (status) {
    case 'cho':
      return <Circle className="size-4 shrink-0 text-fg-subtle" strokeWidth={1.75} aria-hidden="true" />
    case 'dang_chay':
      return (
        <LoaderCircle
          className="size-4 shrink-0 text-ai-fg motion-safe:animate-spin"
          strokeWidth={1.75}
          aria-hidden="true"
        />
      )
    case 'xong':
      return <CircleCheck className="size-4 shrink-0 text-success-fg" strokeWidth={1.75} aria-hidden="true" />
    case 'loi':
      return <CircleAlert className="size-4 shrink-0 text-warning-fg" strokeWidth={1.75} aria-hidden="true" />
    case 'bo_qua':
      return <CircleSlash className="size-4 shrink-0 text-fg-disabled" strokeWidth={1.75} aria-hidden="true" />
  }
}

export interface AiStepListProps {
  steps: readonly BuocAI[]
  liveDeltaMs?: number
  /**
   * `card`: danh sách phẳng cho bảng nhận định. `timeline`: dòng thời gian không khung, có đường
   * dọc nối các bước, chi tiết nằm dưới tên bước (dùng trong khung hỏi đáp, hiện dần theo bước).
   */
  variant?: 'card' | 'timeline'
}

/** Danh sách các bước tiến trình AI dùng chung cho cả bảng nhận định và khung hỏi đáp. */
export function AiStepList({ steps, liveDeltaMs = 0, variant = 'card' }: AiStepListProps) {
  const timeline = variant === 'timeline'
  const [selectedStepInfo, setSelectedStepInfo] = useState<ThongTinBuocAI | null>(null)

  return (
    <>
      <ol className={cn('flex flex-col', timeline ? 'gap-0' : 'gap-2')}>
        {steps.map((step, index) => {
          const nguonList = Array.isArray(step.nguon) ? step.nguon : []
          const isRunning = step.trang_thai === 'dang_chay'
          const isSkipped = step.trang_thai === 'bo_qua'
          const isError = step.trang_thai === 'loi'
          const rawDurationMs =
            isRunning && (step.thoi_gian_ms !== null || liveDeltaMs > 0)
              ? (step.thoi_gian_ms ?? 0) + liveDeltaMs
              : step.thoi_gian_ms
          const durationText =
            step.trang_thai === 'cho' || isSkipped ? '' : formatAiDuration(rawDurationMs)
          const stepInfo = step.thong_tin_them ?? null

          if (timeline) {
            const isLast = index === steps.length - 1
            return (
              <li
                key={`${step.ma || 'buoc'}-${index}`}
                className={cn('flex items-stretch gap-2.5 text-sm', isSkipped && 'opacity-55')}
              >
                <div className="flex w-4 shrink-0 flex-col items-center">
                  <span className="mt-0.5 inline-flex shrink-0 items-center">
                    <AiStepStatusIcon status={step.trang_thai} />
                  </span>
                  {isLast ? null : (
                    <span aria-hidden="true" className="mt-1 w-px flex-1 bg-line" />
                  )}
                </div>

                <div className={cn('min-w-0 flex-1', isLast ? 'pb-0' : 'pb-3')}>
                  <div className="flex items-baseline justify-between gap-2">
                    <span
                      className={cn(
                        'font-medium break-words',
                        isSkipped ? 'text-fg-muted' : isRunning ? 'text-fg' : 'text-fg-muted',
                      )}
                    >
                      {step.ten}
                      <span className="sr-only"> ({AI_STEP_STATUS_LABELS[step.trang_thai]})</span>
                    </span>
                    {durationText ? (
                      <span
                        aria-hidden={isRunning ? 'true' : undefined}
                        className="shrink-0 text-xs text-fg-subtle tabular-nums"
                      >
                        {durationText}
                      </span>
                    ) : null}
                  </div>

                  {step.chi_tiet ? (
                    <p className="mt-0.5 text-xs text-fg-subtle break-words">{step.chi_tiet}</p>
                  ) : null}

                  {nguonList.length > 0 ? (
                    <p className="mt-0.5 text-xs text-fg-subtle break-words">
                      {nguonList.map((src) => `${src.nhan} ${src.so_doan} đoạn`).join(' · ')}
                    </p>
                  ) : null}

                  {isError && step.ly_do ? (
                    <p className="mt-1 text-xs text-warning-fg whitespace-pre-wrap break-words">
                      {step.ly_do}
                    </p>
                  ) : null}
                  {isError && step.goi_y ? (
                    <p className="mt-0.5 text-xs text-fg-muted whitespace-pre-wrap break-words">
                      {step.goi_y}
                    </p>
                  ) : null}

                  {stepInfo ? (
                    <button
                      type="button"
                      onClick={() => setSelectedStepInfo(stepInfo)}
                      className="mt-1 inline-flex cursor-pointer items-center text-xs font-medium text-primary underline underline-offset-2 hover:text-primary/80"
                    >
                      Xem thêm
                    </button>
                  ) : null}
                </div>
              </li>
            )
          }

          return (
            <li
              key={`${step.ma || 'buoc'}-${index}`}
              className={cn(
                'flex items-start justify-between gap-2 text-sm',
                isSkipped && 'opacity-55',
              )}
            >
              <div className="flex min-w-0 flex-1 items-start gap-2">
                <span className="mt-0.5 inline-flex shrink-0 items-center">
                  <AiStepStatusIcon status={step.trang_thai} />
                </span>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                    <span
                      className={cn(
                        'font-medium break-words',
                        isSkipped ? 'text-fg-muted' : 'text-fg',
                      )}
                    >
                      {step.ten}
                      <span className="sr-only"> ({AI_STEP_STATUS_LABELS[step.trang_thai]})</span>
                    </span>
                    {step.chi_tiet ? (
                      <span className="text-xs text-fg-muted break-words">{step.chi_tiet}</span>
                    ) : null}
                  </div>

                  {nguonList.length > 0 ? (
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      {nguonList.map((src, srcIdx) => (
                        <span
                          key={`${src.nhan}-${srcIdx}`}
                          className="inline-flex max-w-full items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 text-2xs font-medium text-fg-muted tabular-nums"
                        >
                          <span className="break-words">{src.nhan}</span>
                          <span>{src.so_doan}</span>
                        </span>
                      ))}
                    </div>
                  ) : null}

                  {isError && step.ly_do ? (
                    <p className="mt-1 text-xs text-warning-fg whitespace-pre-wrap break-words">
                      {step.ly_do}
                    </p>
                  ) : null}
                  {isError && step.goi_y ? (
                    <p className="mt-0.5 text-xs text-fg-muted whitespace-pre-wrap break-words">
                      {step.goi_y}
                    </p>
                  ) : null}
                </div>
              </div>

              {durationText ? (
                <span
                  aria-hidden={isRunning ? 'true' : undefined}
                  className="shrink-0 pt-0.5 text-xs text-fg-subtle tabular-nums"
                >
                  {durationText}
                </span>
              ) : null}
            </li>
          )
        })}
      </ol>

      <Dialog
        open={selectedStepInfo !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedStepInfo(null)
        }}
      >
        <DialogContent variant="record" aria-describedby={selectedStepInfo?.mo_ta ? 'step-info-desc' : undefined}>
          {selectedStepInfo ? (
            <>
              <DialogHeader>
                <DialogTitle>{selectedStepInfo.tieu_de}</DialogTitle>
                {selectedStepInfo.mo_ta ? (
                  <DialogDescription id="step-info-desc">{selectedStepInfo.mo_ta}</DialogDescription>
                ) : null}
              </DialogHeader>
              <DialogBody className="flex min-w-0 max-w-full flex-col gap-4">
                {selectedStepInfo.muc.length > 0 ? (
                  <dl className="divide-y divide-line rounded-md border border-line px-3">
                    {selectedStepInfo.muc.map((item, idx) => (
                      <div
                        key={`${item.nhan}-${idx}`}
                        className="grid grid-cols-[130px_minmax(0,1fr)] gap-3 py-2 text-sm"
                      >
                        <dt className="font-medium text-fg-muted break-words">{item.nhan}</dt>
                        <dd className="min-w-0 text-fg whitespace-pre-wrap break-words">
                          {item.gia_tri}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : null}
                {selectedStepInfo.noi_dung ? (
                  <div className="rounded-md border border-line bg-surface-muted/40 p-3 text-sm leading-relaxed whitespace-pre-wrap break-words text-fg">
                    {selectedStepInfo.noi_dung}
                  </div>
                ) : null}
              </DialogBody>
              <DialogFooter>
                <Button variant="secondary" onClick={() => setSelectedStepInfo(null)}>
                  Đóng
                </Button>
              </DialogFooter>
            </>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  )
}
