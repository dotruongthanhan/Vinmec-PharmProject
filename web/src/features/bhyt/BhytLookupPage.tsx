import { Search, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ApiError, apiClient } from '@/api/index'
import type { DanhSachVanBanBHYT } from '@/api/types'
import { LookupWorkspace } from '@/app/LookupWorkspace'
import { EmptyState } from '@/components/ui/empty-state'
import { InlineAlert } from '@/components/ui/inline-alert'
import { Skeleton } from '@/components/ui/skeleton'
import { BhytSection } from '@/features/lookup/BhytSection'
import { DrugNameCombobox } from '@/features/lookup/DrugNameCombobox'
import { ErrorState } from '@/features/states/StateViews'
import { MAX_DRUG_NAME_LENGTH } from '@/lib/lookup'
import { useLoad } from '@/state/useLoad'

interface LegalData extends DanhSachVanBanBHYT { chua_nap?: boolean }

export function BhytLookupHeader({ data, loading, error, onRetry }: {
  data: LegalData | null
  loading: boolean
  error: string | null
  onRetry: () => void
}) {
  return (
    <header className="flex min-w-0 flex-col gap-2">
      <h1 className="text-lg font-semibold tracking-tight text-fg">Tra cứu BHYT</h1>
      {loading ? <div aria-busy="true" aria-label="Đang tải văn bản BHYT"><Skeleton className="h-5 w-full" /></div>
        : data?.chua_nap || (data && !data.dang_dung) ? <InlineAlert tone="neutral" role="status" title="Chưa có dữ liệu BHYT">Danh mục thuốc BHYT chưa được nạp vào hệ thống.</InlineAlert>
          : error ? <ErrorState title="Không tải được văn bản BHYT" message={error} onRetry={onRetry} />
            : data?.dang_dung ? <p className="text-sm text-fg-muted">Căn cứ: {data.dang_dung.so_hieu}{data.dang_dung.hieu_luc_tu ? ` · hiệu lực từ ${data.dang_dung.hieu_luc_tu}` : ''}</p> : null}
      <p className="text-sm text-fg-muted">Cơ sở: Bệnh viện X giả lập hạng I</p>
      <p className="text-xs text-fg-subtle">Thông tin tham khảo theo văn bản, không thay giám định của BHXH. Tỷ lệ chưa tính mức hưởng của thẻ.</p>
    </header>
  )
}

/** Trang tra cứu độc lập, dùng nguyên khối BHYT của trang thuốc. */
export default function BhytLookupPage() {
  const { hoat_chat_id: hoatChatId = '' } = useParams<{ hoat_chat_id: string }>()
  const navigate = useNavigate()
  const [draft, setDraft] = useState('')
  const legal = useLoad<LegalData>(async (signal) => {
    try {
      return await apiClient.getBhytVanBan({ signal })
    } catch (error) {
      if (error instanceof ApiError && error.status === 503 && error.ma === 'bhyt_chua_nap') {
        return { dang_dung: null, khac: [], chua_nap: true }
      }
      throw error
    }
  }, 'bhyt-van-ban', 'Không tải được văn bản BHYT.')

  return (
    <LookupWorkspace section="bhyt" breadcrumbLabel="Tra cứu BHYT" backTo="/app/bhyt">
      <div className="flex min-w-0 flex-col gap-4 [overflow-wrap:anywhere]">
        <BhytLookupHeader data={legal.data} loading={legal.loading} error={legal.error} onRetry={legal.reload} />
        <DrugNameCombobox
          type="search"
          value={draft}
          onValueChange={(value) => { if (value.length <= MAX_DRUG_NAME_LENGTH) setDraft(value) }}
          onSelect={(item) => {
            const firstId = item.hoat_chat_ids[0]
            if (firstId) {
              setDraft(item.gia_tri_gui)
              navigate(`/app/bhyt/${encodeURIComponent(firstId)}`)
            }
          }}
          ariaLabel="Tìm thuốc để tra cứu BHYT"
          placeholder="Tìm hoạt chất, tên Việt, biệt dược…"
          className="relative flex w-full max-w-xl items-center"
          leadingIcon={<Search className="pointer-events-none absolute left-2.5 size-3.5 text-fg-subtle" strokeWidth={1.75} aria-hidden="true" />}
          inputClassName="h-9 w-full rounded-sm border border-line-strong bg-surface pl-8 pr-3 text-sm text-fg placeholder:text-fg-subtle focus:border-primary"
        />
        {hoatChatId ? <BhytSection key={hoatChatId} hoatChatId={hoatChatId} notFoundTitle="Không tìm thấy hoạt chất" />
          : <div className="rounded-md border border-line bg-surface"><EmptyState role="status" icon={ShieldCheck} title="Chọn thuốc để tra cứu BHYT" description="Tìm và chọn một hoạt chất để xem danh mục và điều kiện thanh toán." /></div>}
      </div>
    </LookupWorkspace>
  )
}
