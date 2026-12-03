import { ChevronRight } from 'lucide-react'
import { useId, useState } from 'react'
import type { BuocAI } from '@/api/types'
import { Button } from '@/components/ui/button'
import { AiStepList } from '@/features/findings/AiStepList'
import { cn } from '@/lib/cn'

/** Nút thu gọn / mở rộng danh sách bước gắn dưới tin nhắn trả lời trong phiên hoặc lịch sử. */
export function AssistantMessageSteps({
  steps,
  defaultExpanded = false,
}: {
  steps: readonly BuocAI[]
  defaultExpanded?: boolean
}) {
  const stepsRegionId = useId()
  const [expanded, setExpanded] = useState<boolean>(defaultExpanded)

  if (steps.length === 0) {
    return null
  }

  return (
    <div className="min-w-0">
      <Button
        variant="ghost"
        size="sm"
        aria-expanded={expanded}
        aria-controls={stepsRegionId}
        onClick={() => setExpanded((prev) => !prev)}
        className="-ml-2 gap-1 px-2 text-xs text-fg-subtle hover:text-fg"
        iconLeft={
          <ChevronRight
            className={cn('size-3.5 transition-transform duration-120', expanded && 'rotate-90')}
            strokeWidth={1.75}
            aria-hidden="true"
          />
        }
      >
        {expanded ? 'Ẩn các bước' : `Xem các bước (${steps.length})`}
      </Button>

      <div
        id={stepsRegionId}
        hidden={!expanded}
        className={expanded ? 'mt-2 pl-1' : undefined}
      >
        {expanded ? <AiStepList steps={steps} liveDeltaMs={0} variant="timeline" /> : null}
      </div>
    </div>
  )
}
