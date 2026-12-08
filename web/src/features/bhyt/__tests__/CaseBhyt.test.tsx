import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { MockClient } from '@/api/mock'
import { MOCK_CASE_DETAILS } from '@/api/mockData'
import { addMockBhytLines, buildMockCaseBhyt } from '@/api/mockBhyt'
import type { KetQuaDongBHYT, NutKetQua } from '@/api/types'
import { TooltipProvider } from '@/components/ui/tooltip'
import { UnifiedOrderLinesTable } from '@/features/order-detail/UnifiedOrderLinesTable'
import { flattenOrderLines, partitionFindingsByLine } from '@/lib/unifiedOrderLines'
import { BhytLineBadge, BhytLineDetails } from '../CaseBhytView'
import { findLineBhyt } from '../caseBhyt'

const detail = addMockBhytLines(structuredClone(MOCK_CASE_DETAILS['DEMO-02']))
const bhyt = buildMockCaseBhyt(detail)
const result = bhyt.dong.find((row) => row.ket_luan === 'dat')!
const render = (node: React.ReactNode) => renderToStaticMarkup(<MemoryRouter>{node}</MemoryRouter>)

describe('nhãn BHYT', () => {
  it.each([
    ['dat', 'BHYT 70% · đủ điều kiện ghi trong DM'],
    ['can_xem', 'BHYT · chưa đạt điều kiện'],
    ['khong_du_du_lieu', 'BHYT · chưa đủ bằng chứng · nếu đạt 70%'],
    ['ngoai_danh_muc', 'Ngoài danh mục BHYT'],
  ] as const)('hiện đúng chữ cho %s, trung tính khi chưa duyệt', (ket_luan, label) => {
    const html = render(<BhytLineBadge result={{ ...result, ket_luan, ty_le_neu_dat: 70 }} />)
    expect(html).toContain(label)
    expect(html).toContain(`title="${result.tom_tat}"`)
    expect(html).toContain('aria-label="Dữ liệu chưa được dược sĩ duyệt"')
    expect(html).not.toContain('text-success-fg')
    expect(html).not.toContain('>Đạt<')
    expect(html).not.toContain('<button')
  })

  it('ẩn nhãn không áp dụng, không tự gán tỷ lệ khi thiếu', () => {
    expect(render(<BhytLineBadge result={{ ...result, ket_luan: 'khong_ap_dung' }} />)).toBe('')
    expect(render(<BhytLineBadge result={{ ...result, ket_luan: 'khong_du_du_lieu', ty_le_neu_dat: null }} />)).not.toContain('nếu đạt')
    expect(render(<BhytLineBadge result={{ ...result, ty_le_thanh_toan: null }} />)).not.toContain('70%')
  })

  it('ghép đúng mã chi tiết và nhóm, không ghép theo tên thuốc', () => {
    const activeDetail = structuredClone(detail)
    const focus = activeDetail.danh_sach_y_lenh!.find((order) => order.la_trong_tam)!
    focus.trang_thai = 'cho_duyet'
    focus.dong_meta = focus.dong_meta!.map((meta) => ({ ...meta, trang_thai_dong: 'active' }))
    const line = flattenOrderLines(activeDetail).find((item) => item.laTrongTam)!
    expect(line.trangThaiCode).toBe('cho_duyet')
    expect(line.trangThaiLabel).toBe('Chờ duyệt')
    const other: KetQuaDongBHYT = { ...result, chi_tiet_y_lenh_id: line.chiTietYLenhId!, nhom: 'dang_dung' }
    const pending: KetQuaDongBHYT = { ...other, nhom: 'cho_duyet', tom_tat: 'Đúng nhóm' }
    expect(findLineBhyt(line, { ...bhyt, dong: [other, pending] })).toBe(pending)
    expect(findLineBhyt({ ...line, laTrongTam: false, trangThaiCode: 'dang_dung' }, { ...bhyt, dong: [other, pending] })).toBe(other)
    expect(findLineBhyt({ ...line, chiTietYLenhId: null }, bhyt)).toBeNull()
    expect(findLineBhyt({ ...line, laTrongTam: false, trangThaiCode: 'dung_xong' }, bhyt)).toBeNull()
  })

  it.each(['Chưa có dữ liệu BHYT', 'Không tải được dữ liệu BHYT', 'Không tìm thấy ca'])('giữ bảng khi %s, hiện — kèm lý do', (reason) => {
    const lines = flattenOrderLines(detail)
    const html = renderToStaticMarkup(<TooltipProvider><MemoryRouter>
      <UnifiedOrderLinesTable caId={detail.ca_id} lines={lines}
        bhyt={{ data: null, loading: false, reason, status: 503 }}
        partitioned={partitionFindingsByLine(lines, detail.nhan_dinh.can_chu_y, detail.nhan_dinh.dat)}
        expandedLineKey={null} onToggleLine={vi.fn()} chiSo={detail.chi_so} nhomLyDo={[]}
        feedbackDrafts={{}} onFeedbackDraftChange={vi.fn()} isFeedbackSubmitting={() => false}
        getFeedbackError={() => null} onSubmitFeedback={async () => true} onClearFeedbackError={vi.fn()}
        onOpenEvidence={vi.fn()} onAskAboutFinding={vi.fn()} />
    </MemoryRouter></TooltipProvider>)
    expect(html).toContain('Meropenem 1 g')
    expect(html).toContain(`title="${reason}"`)
    expect(html).toContain('>—</span>')
    expect((html.match(/<th\b/g) ?? [])).toHaveLength(9)
    expect(html).toContain('data-severity="nghiem_trong"')
  })
})

describe('chi tiết BHYT trong ngăn mở rộng', () => {
  const leaf: NutKetQua = {
    ...result.cay_ket_qua!,
    bang_chung: [{ loai: 'xet_nghiem', ban_ghi_id: null, mo_ta: 'Albumin 2,3 g/dl', sau_khi_dung: true }],
  }
  const tree: NutKetQua = {
    ...leaf, phep: 'tat_ca', tieu_chi: null,
    con: [
      { ...leaf, phep: 'mot_trong', con: [leaf] },
      { ...leaf, phep: 'mien_khi', con: [leaf] },
      { ...leaf, phep: 'chi_ap_dung_tai', noi_dung: { hang: ['II'] }, ngoai_pham_vi: true, con: [leaf] },
    ],
  }

  it('hiện nguyên văn, phép bằng chữ, trạng thái, bằng chứng, nguồn, cơ sở và link nội bộ', () => {
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: tree, dong_ung_vien: ['DONG-1', 'DONG-2'] }} caseResult={bhyt} />)
    for (const text of [
      'Điều kiện thanh toán BHYT', result.nhan_hien_thi, '70%', 'chưa tính mức hưởng của thẻ',
      'Phụ lục I · STT 463 · Tiêm truyền', result.dong_danh_muc!.ghi_chu_nguyen_van!,
      'Cây kết quả', 'Cần tất cả', 'Chỉ cần một', 'Bắt buộc:', 'được miễn khi:', 'Chỉ áp dụng tại',
      'Không áp dụng tại cơ sở này', 'Albumin 2,3 g/dl', 'có sau khi dùng',
      'DONG-1', 'DONG-2', bhyt.mien_tru, bhyt.co_so.ten_hien_thi, result.luu_y[0],
    ]) expect(html).toContain(text)
    expect(html).toContain('href="/app/bhyt/albumin_human_usp"')
    expect(html).not.toContain('target="_blank"')
    expect(html).toMatch(/<details[^>]*><summary[^>]*>[^]*?Không áp dụng tại cơ sở này/)
  })

  it('nhánh ngoài phạm vi đóng mặc định; nút gập dùng summary tương tác bàn phím', () => {
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: { ...tree, ngoai_pham_vi: true } }} caseResult={bhyt} />)
    expect(html.match(/<details[^>]*>/)?.[0]).not.toContain('open=')
    expect(html).toContain('<summary')
  })

  it.each(['tat_ca', 'mot_trong', 'mien_khi', 'chi_ap_dung_tai', 'tieu_chi'] as const)('hiện phạm vi nơi dùng cụ thể trên nút %s', (phep) => {
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: {
      ...leaf, phep, noi_dung: { hang: ['DB_I', 'II'], loai_benh_vien: ['ung_buou'] },
    } }} caseResult={bhyt} />)
    expect(html).toContain('Nhánh này chỉ áp dụng tại')
    expect(html).toContain('Hạng ĐB, I')
    expect(html).toContain('Hạng II')
    expect(html).toContain('Ung bướu')
  })

  it.each([
    ['da_khoa', 'Đa khoa'],
    ['ung_buou', 'Ung bướu'],
    ['tam_than', 'Tâm thần'],
    ['lao_benh_phoi', 'Lao và bệnh phổi'],
    ['lao_khoa', 'Lao'],
    ['nhi', 'Nhi'],
    ['phu_san', 'Phụ sản'],
  ])('hiện tên loại bệnh viện %s trong phạm vi nhánh', (code, label) => {
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: {
      ...leaf, noi_dung: { loai_benh_vien: [code] },
    } }} caseResult={bhyt} />)
    expect(html.replace(/<[^>]*>/g, '')).toContain(`Loại bệnh viện: ${label}`)
  })

  it.each(['chuyen_khoa_khac', 'toString'])('mã lạ %s chỉ nằm trong title, chữ chính là Loại khác', (code) => {
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: {
      ...leaf, noi_dung: { loai_benh_vien: [code] },
    } }} caseResult={bhyt} />)
    expect(html).toContain(`title="${code}"`)
    const text = html.replace(/<[^>]*>/g, '')
    expect(text).toContain('Loại bệnh viện: Loại khác')
    expect(text).not.toContain(code)
  })

  it('miễn khi phân biệt đúng điều kiện phải có và căn cứ được miễn', () => {
    const exemption = { ...leaf, tieu_chi: { ...leaf.tieu_chi!, mo_ta: 'Trường hợp cấp cứu' } }
    const required = { ...leaf, tieu_chi: { ...leaf.tieu_chi!, mo_ta: 'Có biên bản hội chẩn trước khi dùng' } }
    const html = render(<BhytLineDetails result={{ ...result, cay_ket_qua: {
      ...tree, phep: 'mien_khi', con: [exemption, required],
    } }} caseResult={bhyt} />)
    expect(html).toContain('Bắt buộc: Có biên bản hội chẩn trước khi dùng; được miễn khi: Trường hợp cấp cứu')
    expect(html).not.toContain('Phải có Có')
    expect(html).toContain('Căn cứ miễn')
    expect(html).toContain('Điều kiện bắt buộc')
  })

  it('dài chỉ thu gọn bằng CSS; HTML từ API được hiển thị như văn bản', () => {
    const quote = '<img src=x onerror=alert(1)>'.repeat(30)
    const html = render(<BhytLineDetails result={{ ...result, dong_danh_muc: { ...result.dong_danh_muc!, ghi_chu_nguyen_van: quote } }} caseResult={bhyt} />)
    expect(html).toContain('line-clamp-6')
    expect(html).toContain('Xem toàn bộ ghi chú')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
    expect(html.match(/&lt;img/g)).toHaveLength(30)
  })

  it('không áp dụng chỉ hiện một câu; tỷ lệ kết luận chỉ xuất hiện khi dat', () => {
    const html = render(<BhytLineDetails result={{ ...result, ket_luan: 'khong_ap_dung' }} caseResult={bhyt} />)
    expect(html).toContain(result.tom_tat)
    expect(html).not.toContain('Cây kết quả')
    expect(html).not.toContain('70%')
    expect(html).not.toContain('<a')
    const missing = render(<BhytLineDetails result={{ ...result, ket_luan: 'khong_du_du_lieu', cay_ket_qua: null, dong_danh_muc: null }} caseResult={bhyt} />)
    expect(missing).not.toContain('70%')
  })

  it('mọi kết quả mock gắn với một dòng của ca mà MockClient trả về', async () => {
    const client = new MockClient({ delayMs: 0 })
    for (const id of Object.keys(MOCK_CASE_DETAILS)) {
      const [caseDetail, caseBhyt] = await Promise.all([client.getCase(id), client.getCaseBhyt(id)])
      const lines = flattenOrderLines(caseDetail)
      expect(caseBhyt.dong.every((row) => lines.some((line) => line.chiTietYLenhId === row.chi_tiet_y_lenh_id))).toBe(true)
    }
  })
})
