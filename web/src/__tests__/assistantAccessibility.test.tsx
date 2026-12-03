import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MockClient } from '../api/mock'
import { TooltipProvider } from '../components/ui/tooltip'
import { AssistantPanel } from '../features/assistant/AssistantPanel'

describe('trợ năng khung trợ lý', () => {
  it('nút và tab có tên truy cập', () => {
    const html = renderToStaticMarkup(<TooltipProvider><AssistantPanel
      client={new MockClient()} detail={null} history={[]} onOpenHistory={() => {}}
      attentionFindings={[]} messages={[{ id: '1', vai: 'he_thong', tra_loi: {
        trang_thai: 'ok', noi_dung: 'Kết quả [1].', cong_cu_da_goi: ['tra_thuoc'],
        trich_dan: [{ so: 1, loai_ma: 'tai_lieu', nhan: 'Nguồn giả lập', ban_ghi_id: null }],
        thoi_gian_ms: 1,
      } }]} sending={false} lastStatus="ok" focusedFinding={null}
      onClearFocusedFinding={() => {}} onSend={async () => {}} onStop={() => {}}
      onRetryLast={async () => {}} onClear={() => {}} onClose={() => {}} onOpenEvidence={() => {}}
    /></TooltipProvider>)
    const controls = [...html.matchAll(/<button\b([^>]*)>([\s\S]*?)<\/button>/g)]
    expect(controls.length).toBeGreaterThan(0)
    for (const [, attrs, body] of controls) {
      const text = body.replace(/<svg\b[\s\S]*?<\/svg>/g, '').replace(/<[^>]*>/g, '').trim()
      expect(Boolean(/aria-label="[^"]+"|aria-labelledby="[^"]+"/.test(attrs) || text)).toBe(true)
    }
  })
})
