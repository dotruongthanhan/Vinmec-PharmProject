import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { MOCK_CASE_DETAILS } from '../api/mockData'
import type { ChiTietCa, MedicalOrder, NhanDinh } from '../api/types'
import { TooltipProvider } from '../components/ui/tooltip'
import { OrderDetailView } from '../features/order-detail/OrderDetailView'
import { UnifiedOrderLinesTable } from '../features/order-detail/UnifiedOrderLinesTable'
import {
  flattenOrderLines,
  lineHighlightSeverity,
  normalizeLineStatus,
  partitionFindingsByLine,
  sortOrderLinesByPriority,
} from '../lib/unifiedOrderLines'
import { loadLineDecisionsJson, saveLineDecisionsJson } from '../lib/prefs'

describe('normalizeLineStatus & flattenOrderLines', () => {
  it('chuẩn hoá đúng 5 nhãn trạng thái dòng thuốc', () => {
    expect(normalizeLineStatus('pending', 'cho_duyet').label).toBe('Chờ duyệt')
    expect(normalizeLineStatus('active', 'dang_thuc_hien').label).toBe('Đang dùng')
    expect(
      normalizeLineStatus('active', 'da_duyet', '2099-01-01T08:00:00+07:00', 0).label,
    ).toBe('Đang chờ')
    expect(normalizeLineStatus('completed', 'hoan_tat').label).toBe('Dùng xong')
    expect(normalizeLineStatus('discontinued', 'ngung').label).toBe('Đã hủy')
  })

  it('chia nhận định đa thuốc vào cả 2 dòng và giữ nhận định chung toàn hồ sơ', () => {
    const base = MOCK_CASE_DETAILS['DEMO-02']
    const orderA: MedicalOrder = {
      y_lenh_id: 'YL-1',
      dot_dieu_tri_id: 'DT-1',
      thoi_diem_ke: '2026-11-10T08:00:00+07:00',
      trang_thai: 'cho_duyet',
      loai: 'thuong_quy',
      vai_tro_nguoi_ke: 'bac_si_dieu_tri',
      khoa_ke_don: 'Tim mạch',
      luong_duyet: 'truc_tiep',
      la_trong_tam: true,
      cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng'],
      dong: [
        {
          Thuốc: 'Amiodarone 200 mg',
          Liều: '200 mg',
          'Tần suất': '2 lần/ngày',
          'Đường dùng': 'Uống',
          'Lịch dùng': '10/11/2026 08:00 (200 mg)',
        },
        {
          Thuốc: 'Digoxin 0.25 mg',
          Liều: '0,25 mg',
          'Tần suất': '1 lần/ngày',
          'Đường dùng': 'Uống',
          'Lịch dùng': '10/11/2026 08:00 (0,25 mg)',
        },
      ],
      dong_meta: [
        {
          chi_tiet_y_lenh_id: 'CT-AMIO',
          trang_thai_dong: 'pending',
          bat_dau: '2026-11-10T08:00:00+07:00',
          ket_thuc: '2026-11-15T08:00:00+07:00',
        },
        {
          chi_tiet_y_lenh_id: 'CT-DIGO',
          trang_thai_dong: 'active',
          bat_dau: '2026-11-01T08:00:00+07:00',
          ket_thuc: null,
        },
      ],
    }

    const detail: ChiTietCa = { ...base, danh_sach_y_lenh: [orderA] }
    const lines = flattenOrderLines(detail)
    expect(lines).toHaveLength(2)

    const interactionFinding: NhanDinh = {
      ...base.nhan_dinh.can_chu_y[0],
      nhan_dinh_id: 'nd-ddi',
      thuoc: 'Amiodarone + Digoxin',
      yeu_to: '4. Tương tác thuốc',
      muc_do_ma: 'nghiem_trong',
      chi_tiet_y_lenh_id: ['CT-AMIO', 'CT-DIGO'],
    }
    const caseWideFinding: NhanDinh = {
      ...base.nhan_dinh.can_chu_y[0],
      nhan_dinh_id: 'nd-allergy-missing',
      thuoc: '',
      yeu_to: '1. Dị ứng, quá mẫn',
      ket_luan_ma: 'khong_du_du_lieu',
      muc_do_ma: null,
      chi_tiet_y_lenh_id: [],
    }

    const part = partitionFindingsByLine(lines, [interactionFinding, caseWideFinding], [])
    expect(part.byLineKey[lines[0].key].attention.map((f) => f.nhan_dinh_id)).toEqual(['nd-ddi'])
    expect(part.byLineKey[lines[1].key].attention.map((f) => f.nhan_dinh_id)).toEqual(['nd-ddi'])
    expect(part.caseWideAttention.map((f) => f.nhan_dinh_id)).toEqual(['nd-allergy-missing'])
    expect(lineHighlightSeverity(part.byLineKey[lines[0].key].attention)).toBe('nghiem_trong')
  })
})

describe('UnifiedOrderLinesTable UI & single-expand accordion', () => {
  it('hiển thị đúng 9 cột (không STT, không Kết quả thẩm định), tô màu cả dòng sáng và chỉ mở tối đa 1 dòng', () => {
    const base = MOCK_CASE_DETAILS['DEMO-02']
    const detail: ChiTietCa = {
      ...base,
      danh_sach_y_lenh: [
        {
          y_lenh_id: 'YL-1',
          dot_dieu_tri_id: 'DT-1',
          thoi_diem_ke: '2026-11-10T05:50:00+07:00',
          trang_thai: 'cho_duyet',
          loai: 'thuong_quy',
          vai_tro_nguoi_ke: 'bac_si_dieu_tri',
          khoa_ke_don: 'Hô hấp',
          luong_duyet: 'truc_tiep',
          la_trong_tam: true,
          cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng'],
          dong: [
            {
              Thuốc: 'Meropenem 1 g',
              Liều: '1,0 g',
              'Tần suất': '3 lần/ngày',
              'Đường dùng': 'truyền tĩnh mạch',
              'Lịch dùng': '10/11/2026 06:00 (1,0 g)',
            },
            {
              Thuốc: 'Paracetamol 500 mg',
              Liều: '500 mg',
              'Tần suất': 'Khi sốt',
              'Đường dùng': 'uống',
              'Lịch dùng': '—',
            },
          ],
          dong_meta: [
            {
              chi_tiet_y_lenh_id: 'CT-1',
              trang_thai_dong: 'pending',
              bat_dau: '2026-11-10T06:00:00+07:00',
              ket_thuc: '2026-11-10T22:00:00+07:00',
            },
            {
              chi_tiet_y_lenh_id: 'CT-2',
              trang_thai_dong: 'discontinued',
              bat_dau: '2026-11-08T08:00:00+07:00',
              ket_thuc: '2026-11-09T08:00:00+07:00',
            },
          ],
        },
      ],
    }

    const lines = flattenOrderLines(detail)
    const meroFinding: NhanDinh = {
      ...base.nhan_dinh.can_chu_y[0],
      chi_tiet_y_lenh_id: ['CT-1'],
    }
    const part = partitionFindingsByLine(lines, [meroFinding], [])

    const html = renderToStaticMarkup(
      <TooltipProvider>
        <MemoryRouter>
          <UnifiedOrderLinesTable
            caId={detail.ca_id}
            lines={lines}
            partitioned={part}
            expandedLineKey={lines[0].key}
            onToggleLine={vi.fn()}
            chiSo={detail.chi_so}
            nhomLyDo={detail.nhom_ly_do}
            feedbackDrafts={{}}
            onFeedbackDraftChange={vi.fn()}
            isFeedbackSubmitting={() => false}
            getFeedbackError={() => null}
            onSubmitFeedback={async () => true}
            onClearFeedbackError={vi.fn()}
            onOpenEvidence={vi.fn()}
            onAskAboutFinding={vi.fn()}
          />
        </MemoryRouter>
      </TooltipProvider>,
    )

    // Đủ 9 cột: bỏ STT và Kết quả thẩm định; Bắt đầu, kết thúc chuyển vào ngăn mở rộng; Lịch dùng cạnh Trạng thái; Quyết định ngoài cùng bên phải
    for (const col of [
      'Mã y lệnh',
      'Tên thuốc',
      'Liều',
      'Tần suất',
      'Đường dùng',
      'Ngày kê',
      'Lịch dùng',
      'Trạng thái',
      'Quyết định',
    ]) {
      expect(html).toContain(col)
    }
    expect(html.indexOf('Trạng thái')).toBeLessThan(html.indexOf('Lịch dùng'))
    expect(html.indexOf('Lịch dùng')).toBeLessThan(html.indexOf('Quyết định'))
    expect(html.indexOf('Bắt đầu, kết thúc')).toBeGreaterThan(html.indexOf('Quyết định'))
    for (const btn of ['Duyệt', 'Giữ', 'Xoá', 'Ghi chú']) {
      expect(html).toContain(btn)
    }
    expect(html).not.toContain('>STT<')
    expect(html).not.toContain('>Kết quả thẩm định<')

    // Dòng nghiêm trọng tô bg-danger-bg chữ text-fg, chỉ có đúng 1 hàng aria-expanded="true"
    expect(html).toContain('bg-danger-bg/85')
    expect((html.match(/<tr[^>]*aria-expanded="true"/g) ?? []).length).toBe(1)
    expect((html.match(/<tr[^>]*aria-expanded="false"/g) ?? []).length).toBe(1)

    // Ngăn mở rộng có đủ Thuốc dùng, Trạng thái, Khoa kê, Luồng, Loại y lệnh, Người kê và nhận định thuốc
    expect(html).toContain('Thuốc dùng')
    expect(html).toContain('Khoa kê')
    expect(html).toContain('Trực tiếp')
    expect(html).toContain('Thường quy')
    expect(html).toContain('Bác sĩ điều trị')
    expect(html).toContain('Nhận định thuốc')
  })

  it('OrderDetailView mặc định mở tab Y lệnh, tách Ma trận tương tác ra tab riêng giữa Y lệnh và Xét nghiệm', () => {
    const demo03 = MOCK_CASE_DETAILS['DEMO-03']
    const detailWithGeneral: ChiTietCa = {
      ...demo03,
      nhan_dinh: {
        ...demo03.nhan_dinh,
        can_chu_y: [
          ...demo03.nhan_dinh.can_chu_y,
          {
            ...demo03.nhan_dinh.can_chu_y[0],
            nhan_dinh_id: 'nhan_dinh_chung_ho_so|DEMO-03',
            thuoc: '',
            chi_tiet_y_lenh_id: [],
            nhan_xet: 'Hồ sơ chưa có thông tin dị ứng toàn bệnh án.',
          },
        ],
      },
    }
    const renderAt = (url: string) =>
      renderToStaticMarkup(
        <TooltipProvider>
          <MemoryRouter initialEntries={[url]}>
            <OrderDetailView
              detail={detailWithGeneral}
              aiTrangThai="tat"
              aiKetQua={null}
              aiThoiGianMs={null}
              aiCanhBao={[]}
              sessionFeedbackForCase={{}}
              onRerunAi={vi.fn()}
              isFeedbackSubmitting={() => false}
              getFeedbackError={() => null}
              onSubmitFeedback={async () => true}
              onClearFeedbackError={vi.fn()}
              onOpenEvidence={vi.fn()}
              onAskAboutFinding={vi.fn()}
            />
          </MemoryRouter>
        </TooltipProvider>,
      )

    const html = renderAt('/app/y-lenh/DEMO-03')

    // 7 tab: Ma trận tương tác nằm giữa Y lệnh và Xét nghiệm
    expect(html).not.toContain('Phiếu điều trị (')
    expect(html).toContain('<span>Thẩm định</span>')
    expect(html).not.toContain('Chọn y lệnh')
    expect(html).not.toContain('Thông tin y lệnh')
    const orderTabIdx = html.indexOf('Y lệnh (')
    const matrixTabIdx = html.indexOf('Ma trận tương tác')
    const labTabIdx = html.indexOf('Xét nghiệm (')
    expect(orderTabIdx).toBeGreaterThan(-1)
    expect(matrixTabIdx).toBeGreaterThan(orderTabIdx)
    expect(labTabIdx).toBeGreaterThan(matrixTabIdx)

    // Tab Y lệnh không còn lồng Ma trận tương tác; Nhận định chung nằm trước Chi tiết y lệnh
    const generalIdx = html.indexOf('Nhận định chung toàn hồ sơ')
    const tableIdx = html.indexOf('Chi tiết y lệnh')
    expect(generalIdx).toBeGreaterThan(-1)
    expect(tableIdx).toBeGreaterThan(generalIdx)
    expect(html).not.toContain('Yếu tố 4 · Tương tác thuốc')

    // Tab Ma trận tương tác (?tab=tuong_tac) hiển thị mục Yếu tố 4 · Tương tác thuốc
    const interactionTabHtml = renderAt('/app/y-lenh/DEMO-03?tab=tuong_tac')
    expect(interactionTabHtml).toContain('Yếu tố 4 · Tương tác thuốc')
  })

  it('sắp xếp các dòng thuốc theo mức ưu tiên Nghiêm trọng → Cần xem → Không đủ dữ liệu → Đạt và lưu quyết định qua prefs', () => {
    const base = MOCK_CASE_DETAILS['DEMO-02']
    const detail: ChiTietCa = {
      ...base,
      danh_sach_y_lenh: [
        {
          y_lenh_id: 'YL-SORT',
          dot_dieu_tri_id: 'DT-SORT',
          thoi_diem_ke: '2026-11-10T08:00:00+07:00',
          trang_thai: 'cho_duyet',
          loai: 'thuong_quy',
          vai_tro_nguoi_ke: 'bac_si_dieu_tri',
          khoa_ke_don: 'Nội tổng quát',
          luong_duyet: 'truc_tiep',
          la_trong_tam: true,
          cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng'],
          dong: [
            { Thuốc: 'Thuốc Đạt', Liều: '1 g', 'Tần suất': '1/ngày', 'Đường dùng': 'Uống', 'Lịch dùng': '08:00' },
            { Thuốc: 'Thuốc Thiếu', Liều: '2 g', 'Tần suất': '1/ngày', 'Đường dùng': 'Uống', 'Lịch dùng': '08:00' },
            { Thuốc: 'Thuốc Cần Xem', Liều: '3 g', 'Tần suất': '1/ngày', 'Đường dùng': 'Uống', 'Lịch dùng': '08:00' },
            { Thuốc: 'Thuốc Nghiêm Trọng', Liều: '4 g', 'Tần suất': '1/ngày', 'Đường dùng': 'IV', 'Lịch dùng': '08:00' },
          ],
          dong_meta: [
            { chi_tiet_y_lenh_id: 'CT-DAT', trang_thai_dong: 'pending', bat_dau: '2026-11-10T08:00:00+07:00', ket_thuc: null },
            { chi_tiet_y_lenh_id: 'CT-THIEU', trang_thai_dong: 'pending', bat_dau: '2026-11-10T08:00:00+07:00', ket_thuc: null },
            { chi_tiet_y_lenh_id: 'CT-CANXEM', trang_thai_dong: 'pending', bat_dau: '2026-11-10T08:00:00+07:00', ket_thuc: null },
            { chi_tiet_y_lenh_id: 'CT-NGHIEMTRONG', trang_thai_dong: 'pending', bat_dau: '2026-11-10T08:00:00+07:00', ket_thuc: null },
          ],
        },
      ],
    }
    const lines = flattenOrderLines(detail)
    const sample = base.nhan_dinh.can_chu_y[0]
    const findings: NhanDinh[] = [
      { ...sample, nhan_dinh_id: 'nd-dat', chi_tiet_y_lenh_id: ['CT-DAT'], ket_luan_ma: 'dat', ket_luan_nhan: 'Đạt', muc_do_ma: null, muc_do_nhan: null },
      { ...sample, nhan_dinh_id: 'nd-thieu', chi_tiet_y_lenh_id: ['CT-THIEU'], ket_luan_ma: 'khong_du_du_lieu', ket_luan_nhan: 'Không đủ dữ liệu', muc_do_ma: null, muc_do_nhan: null },
      { ...sample, nhan_dinh_id: 'nd-cx', chi_tiet_y_lenh_id: ['CT-CANXEM'], ket_luan_ma: 'can_xem', ket_luan_nhan: 'Cần xem', muc_do_ma: 'can_luu_y', muc_do_nhan: 'Cần lưu ý' },
      { ...sample, nhan_dinh_id: 'nd-nt', chi_tiet_y_lenh_id: ['CT-NGHIEMTRONG'], ket_luan_ma: 'can_xem', ket_luan_nhan: 'Cần xem', muc_do_ma: 'nghiem_trong', muc_do_nhan: 'Nghiêm trọng' },
    ]
    const part = partitionFindingsByLine(lines, findings, [])
    const sorted = sortOrderLinesByPriority(lines, part)
    expect(sorted.map((l) => l.tenThuoc)).toEqual([
      'Thuốc Nghiêm Trọng',
      'Thuốc Cần Xem',
      'Thuốc Thiếu',
      'Thuốc Đạt',
    ])

    // Kiểm tra lưu trữ demo trong prefs (khi không có window trả về an toàn null)
    expect(loadLineDecisionsJson()).toBeNull()
    expect(() => saveLineDecisionsJson({ 'DEMO-02': { 'YL-SORT:0': { action: 'duyet', comment: 'OK', updatedAt: '' } } })).not.toThrow()
  })

  it('gắn mọi nhận định tương tác (kể cả cặp thuốc đang dùng) vào đúng dòng thuốc liên quan khi MedicalOrder không có dong_meta', () => {
    const base = MOCK_CASE_DETAILS['DEMO-02']
    const detail: ChiTietCa = {
      ...base,
      danh_sach_y_lenh: [
        {
          y_lenh_id: 'YL-ACT',
          dot_dieu_tri_id: 'DT-1',
          thoi_diem_ke: '2026-11-08T08:00:00+07:00',
          trang_thai: 'dang_thuc_hien',
          loai: 'thuong_quy',
          vai_tro_nguoi_ke: 'bac_si_dieu_tri',
          khoa_ke_don: 'ICU',
          luong_duyet: 'truc_tiep',
          la_trong_tam: false,
          cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng', 'Trạng thái'],
          dong: [
            { Thuốc: 'Noradrenalin 4 mg/4 mL (Norepinephrine)', Liều: '4 mg', 'Tần suất': 'Truyền', 'Đường dùng': 'IV', 'Lịch dùng': '08:00', 'Trạng thái': 'Đang dùng' },
            { Thuốc: 'Lantus 100 IU/mL (Insulin glargine)', Liều: '10 IU', 'Tần suất': '1/ngày', 'Đường dùng': 'TDD', 'Lịch dùng': '21:00', 'Trạng thái': 'Đang dùng' },
          ],
        },
        {
          y_lenh_id: 'YL-STOP',
          dot_dieu_tri_id: 'DT-1',
          thoi_diem_ke: '2026-11-07T08:00:00+07:00',
          trang_thai: 'ngung',
          loai: 'thuong_quy',
          vai_tro_nguoi_ke: 'bac_si_dieu_tri',
          khoa_ke_don: 'ICU',
          luong_duyet: 'truc_tiep',
          la_trong_tam: false,
          cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng', 'Trạng thái'],
          dong: [
            { Thuốc: 'Noradrenalin 4 mg/4 mL (Norepinephrine)', Liều: '4 mg', 'Tần suất': 'Truyền', 'Đường dùng': 'IV', 'Lịch dùng': '08:00', 'Trạng thái': 'Đã ngừng' },
          ],
        },
      ],
      ma_tran_tuong_tac: {
        nguon: 'DDInter 2.0',
        ghi_chu: '',
        thuoc: [
          { chi_tiet_y_lenh_id: 'CT-NOR', ten: 'Noradrenalin 4 mg/4 mL (Norepinephrine)', nhom: 'dang_dung', phan_giai: 'da_phan_giai', hoat_chat: ['Norepinephrine'], ly_do: null },
          { chi_tiet_y_lenh_id: 'CT-LAN', ten: 'Lantus 100 IU/mL (Insulin glargine)', nhom: 'dang_dung', phan_giai: 'da_phan_giai', hoat_chat: ['Insulin glargine'], ly_do: null },
        ],
        cap: [
          { a: 'CT-NOR', b: 'CT-LAN', muc: 'can_luu_y', nhan_dinh_id: 'nd-nor-lan', tom_tat: 'Norepinephrine × insulin glargine: tương tác mức trung bình', ly_do: null },
        ],
        thuc_an: [],
      },
    }
    const lines = flattenOrderLines(detail)
    const activeFinding: NhanDinh = {
      ...base.nhan_dinh.can_chu_y[0],
      nhan_dinh_id: 'nd-nor-lan',
      yeu_to: '4. Tương tác thuốc',
      thuoc: 'Noradrenalin 4 mg/4 mL (Norepinephrine) + Lantus 100 IU/mL (Insulin glargine)',
      chi_tiet_y_lenh_id: ['CT-NOR', 'CT-LAN'],
      muc_do_ma: 'can_luu_y',
      muc_do_nhan: 'Cần lưu ý',
      nhan_xet: 'Norepinephrine × insulin glargine: tương tác mức trung bình',
    }
    const part = partitionFindingsByLine(lines, [activeFinding], [], [], detail.ma_tran_tuong_tac)
    expect(part.caseWideAttention).toEqual([])
    expect(part.byLineKey['YL-ACT::0'].attention.map((f) => f.nhan_dinh_id)).toEqual(['nd-nor-lan'])
    expect(part.byLineKey['YL-ACT::1'].attention.map((f) => f.nhan_dinh_id)).toEqual(['nd-nor-lan'])
    expect(part.byLineKey['YL-STOP::0'].attention).toEqual([])
  })
})
