import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from '@/api/index'
import { MOCK_CASE_DETAILS } from '@/api/mockData'
import { addMockBhytLines, buildMockCaseBhyt } from '@/api/mockBhyt'
import type { BangChungBHYTAI, KetQuaBHYTAI } from '@/api/types'
import type { ButtonProps } from '@/components/ui/button'
import { BhytLineBadge, BhytLineDetails } from '../CaseBhytView'
import { clearCaseBhytAi, getCaseBhytAiStore, hasBhytAiLeaves } from '../caseBhytAi'

const ui = vi.hoisted(() => ({ buttons: [] as ButtonProps[], fetch: vi.fn() }))
vi.mock('@/api/index', async () => {
  const { ApiClient } = await import('@/api/client')
  return { apiClient: new ApiClient('/api', ui.fetch) }
})
vi.mock('@/components/ui/button', async (original) => {
  const actual = await original<typeof import('@/components/ui/button')>()
  return { ...actual, Button: (props: ButtonProps) => { ui.buttons.push(props); return <actual.Button {...props} /> } }
})

const bhyt = buildMockCaseBhyt(addMockBhytLines(structuredClone(MOCK_CASE_DETAILS['DEMO-02'])))
const row = bhyt.dong.find((line) => line.chi_tiet_y_lenh_id.endsWith('BHYT-THIEU'))!
const leaves = row.cay_ket_qua!.con
const quote = '<img src=x onerror=alert(1)>' + 'Nội dung giả lập '.repeat(40)
const evidence: BangChungBHYTAI[] = [
  { tieu_chi_id: leaves[0].tieu_chi!.tieu_chi_id, nhan_dinh: 'co_bang_chung', ban_ghi_id: 'DB-GIA-LAP-1', loai_ban_ghi: 'dien_bien', trich_doan: quote, nhan: 'AI tìm thấy, chờ dược sĩ xác nhận' },
  { tieu_chi_id: leaves[1].tieu_chi!.tieu_chi_id, nhan_dinh: 'khong_thay', ban_ghi_id: null, loai_ban_ghi: null, trich_doan: null, nhan: 'AI không thấy trong văn bản tự do' },
]
const data = (trang_thai: KetQuaBHYTAI['trang_thai']): KetQuaBHYTAI => ({
  ca_id: bhyt.ca_id, trang_thai, dong: [{ chi_tiet_y_lenh_id: row.chi_tiet_y_lenh_id, nhom: row.nhom, bang_chung_ai: evidence }],
  canh_bao: ['Bỏ trích dẫn không khớp nguyên văn (giả lập)'], so_lan_goi_llm: 1, mo_hinh: 'gia-lap', thoi_gian_ms: 10,
})
const render = (result = row) => {
  ui.buttons.length = 0
  return renderToStaticMarkup(<MemoryRouter><BhytLineBadge result={result} /><BhytLineDetails result={result} caseResult={bhyt} /></MemoryRouter>)
}
const store = () => getCaseBhytAiStore(apiClient, bhyt.ca_id)
beforeEach(() => { vi.useFakeTimers(); clearCaseBhytAi(apiClient); ui.fetch.mockReset() })
afterEach(() => { clearCaseBhytAi(apiClient); vi.useRealTimers() })

describe('bằng chứng AI dưới lá BHYT', () => {
  it('bấm nút gọi POST một lần, hỏi lại tới xong, ghép trích dẫn mà giữ nhãn dòng', async () => {
    let gets = 0
    ui.fetch.mockImplementation(async (_url, init) => new Response(JSON.stringify(data(
      init?.method === 'POST' ? 'dang_chay' : gets++ === 0 ? 'chua_chay' : 'xong',
    ))))
    await store().load()
    const before = render()
    const button = ui.buttons.find((props) => props.children === 'AI tìm bằng chứng trong diễn biến')!
    expect(button).toBeDefined()
    button.onClick?.({} as React.MouseEvent<HTMLButtonElement>)
    button.onClick?.({} as React.MouseEvent<HTMLButtonElement>)
    expect(render()).toContain('AI đang đọc diễn biến…')
    await vi.advanceTimersByTimeAsync(1500)
    const after = render()
    expect(ui.fetch.mock.calls.filter((call) => call[1]?.method === 'POST')).toHaveLength(1)
    expect(after).toContain('AI tìm thấy, chờ dược sĩ xác nhận')
    expect(after).toContain('AI không thấy trong văn bản tự do')
    expect(after).toContain('DB-GIA-LAP-1')
    expect(after).toContain('Diễn biến')
    expect(after).toContain('line-clamp-6')
    expect(after).not.toContain('<img')
    expect(after).toContain('&lt;img')
    expect(after).toContain('text-neutral-fg')
    expect(after).toContain('Chạy lại')
    expect(before).toContain('BHYT · chưa đủ bằng chứng · nếu đạt 70%')
    expect(after).toContain('BHYT · chưa đủ bằng chứng · nếu đạt 70%')
    expect(after).toContain('Chưa có dữ liệu')
    expect(after).toContain('<details><summary')
    expect(after).toContain('Bỏ trích dẫn không khớp nguyên văn')
  })

  it.each(['loi', 'tat'] as const)('%s giữ nguyên cây và dùng thông báo trung tính', async (status) => {
    ui.fetch.mockResolvedValue(new Response(JSON.stringify(data(status))))
    await store().load()
    const html = render()
    expect(html).toContain('Cây kết quả')
    expect(html).toContain(row.nhan_hien_thi)
    if (status === 'loi') {
      expect(html).toContain('AI chưa đọc được, kết quả theo bộ luật vẫn giữ nguyên')
      expect(html).not.toContain('text-danger-fg')
    } else {
      expect(html).not.toContain('AI tìm bằng chứng trong diễn biến')
      expect(html).toContain('title="Bỏ trích dẫn không khớp nguyên văn (giả lập)"')
    }
    expect(html).not.toContain('DB-GIA-LAP-1')
  })

  it('chỉ gắn vào đúng dòng, nhóm, lá; bỏ nhánh ngoài phạm vi', async () => {
    ui.fetch.mockResolvedValue(new Response(JSON.stringify(data('xong'))))
    await store().load()
    expect(render({ ...row, nhom: 'dang_dung' })).not.toContain('DB-GIA-LAP-1')
    expect(render({ ...row, chi_tiet_y_lenh_id: 'KHAC' })).not.toContain('DB-GIA-LAP-1')
    expect(render({ ...row, cay_ket_qua: { ...row.cay_ket_qua!, ngoai_pham_vi: true } })).not.toContain('DB-GIA-LAP-1')
    expect(render({ ...row, cay_ket_qua: { ...leaves[0], tieu_chi: { ...leaves[0].tieu_chi!, tieu_chi_id: 'KHAC' } } })).not.toContain('DB-GIA-LAP-1')
  })

  it('dòng không có lá cần xem, ngoài phạm vi và tự túc không có nút AI', () => {
    for (const result of [
      { ...row, cay_ket_qua: null },
      { ...row, cay_ket_qua: { ...leaves[0], trang_thai: 'dat' as const } },
      { ...row, cay_ket_qua: { ...row.cay_ket_qua!, ngoai_pham_vi: true } },
      { ...row, ket_luan: 'khong_ap_dung' as const },
      { ...row, ket_luan: 'ngoai_danh_muc' as const },
    ]) {
      expect(hasBhytAiLeaves(result)).toBe(false)
      expect(render(result)).not.toContain('AI tìm bằng chứng trong diễn biến')
    }
  })
})
