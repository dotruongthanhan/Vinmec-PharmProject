import { createElement, type ReactNode } from 'react'
import { renderToStaticMarkup as renderMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { TooltipProvider } from '../components/ui/tooltip'
import { MinhHoaChat } from '../features/assistant/MinhHoaChat'
import { HinhNhieuXetNghiem } from '../features/minh-hoa/HinhNhieuXetNghiem'
import { KhungMinhHoa } from '../features/minh-hoa/KhungMinhHoa'
import type { BoDuLieu, DacTaMinhHoa, GiaTriO } from '../features/minh-hoa/nguPhap'
import { tachNhieuXetNghiem } from '../features/minh-hoa/nhieuXetNghiem'

const renderToStaticMarkup = (node: ReactNode) =>
  renderMarkup(createElement(TooltipProvider, null, node))

const COT_XN: BoDuLieu['cot'] = [
  { ten: 'thoi_diem', kieu: 'thoi_gian', don_vi: null },
  { ten: 'ma_xet_nghiem', kieu: 'danh_muc', don_vi: null },
  { ten: 'ten_xet_nghiem', kieu: 'danh_muc', don_vi: null },
  { ten: 'gia_tri', kieu: 'dinh_luong', don_vi: null },
  { ten: 'don_vi', kieu: 'danh_muc', don_vi: null },
  { ten: 'nguong_duoi', kieu: 'dinh_luong', don_vi: null },
  { ten: 'nguong_tren', kieu: 'dinh_luong', don_vi: null },
  { ten: 'ngoai_nguong', kieu: 'logic', don_vi: null },
  { ten: 'creatinin_tang_nhanh', kieu: 'logic', don_vi: null },
]

function taoDacTa(overrides: Partial<DacTaMinhHoa> = {}): DacTaMinhHoa {
  return {
    phien_ban: 'mh-0',
    tieu_de: 'Diễn tiến creatinin',
    lop: [
      {
        dau: 'duong',
        du_lieu: 'xn',
        ma_hoa: {
          x: { cot: 'thoi_diem' },
          y: { cot: 'gia_tri' },
        },
      },
    ],
    nguon: ['XN-01'],
    ...overrides,
  }
}

function taoBoDuLieu(dong: readonly Record<string, GiaTriO>[]): BoDuLieu[] {
  return [{ ma: 'xn', ten: 'Xét nghiệm', cot: COT_XN, dong }]
}

describe('tachNhieuXetNghiem và HinhNhieuXetNghiem', () => {
  it('trả null khi chỉ có 1 chỉ số xét nghiệm (giữ hình cũ y nguyên)', () => {
    const boDuLieu = taoBoDuLieu([
      {
        thoi_diem: '2026-12-01T08:00:00+07:00',
        ma_xet_nghiem: 'creatinin',
        ten_xet_nghiem: 'Creatinin máu',
        gia_tri: 88,
        don_vi: 'µmol/L',
        nguong_duoi: 62,
        nguong_tren: 106,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      },
      {
        thoi_diem: '2026-12-02T08:00:00+07:00',
        ma_xet_nghiem: 'creatinin',
        ten_xet_nghiem: 'Creatinin máu',
        gia_tri: 138,
        don_vi: 'µmol/L',
        nguong_duoi: 62,
        nguong_tren: 106,
        ngoai_nguong: true,
        creatinin_tang_nhanh: true,
      },
    ])

    expect(tachNhieuXetNghiem(taoDacTa(), boDuLieu)).toBeNull()
  })

  it('trả null khi lớp đã có bộ lọc loc theo tham số', () => {
    const boDuLieu = taoBoDuLieu([
      {
        thoi_diem: '2026-12-01T08:00:00+07:00',
        ma_xet_nghiem: 'creatinin',
        ten_xet_nghiem: 'Creatinin máu',
        gia_tri: 90,
        don_vi: 'µmol/L',
        nguong_duoi: 62,
        nguong_tren: 106,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      },
      {
        thoi_diem: '2026-12-01T08:00:00+07:00',
        ma_xet_nghiem: 'kali',
        ten_xet_nghiem: 'Kali máu',
        gia_tri: 4.5,
        don_vi: 'mmol/L',
        nguong_duoi: 3.5,
        nguong_tren: 5.1,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      },
    ])
    const dacTa = taoDacTa({
      tham_so: [
        {
          ma: 'chi_so',
          loai: 'chon_mot',
          nhan: 'Chỉ số',
          gia_tri_tu: { ds: 'xn', cot: 'ma_xet_nghiem' },
        },
      ],
      lop: [
        {
          dau: 'duong',
          du_lieu: 'xn',
          loc: [{ cot: 'ma_xet_nghiem', bang_tham_so: 'chi_so' }],
          ma_hoa: { x: { cot: 'thoi_diem' }, y: { cot: 'gia_tri' } },
        },
      ],
    })

    expect(tachNhieuXetNghiem(dacTa, boDuLieu)).toBeNull()
  })

  it('tách 8 chỉ số khác đơn vị thành 8 chuỗi riêng, không trộn, bỏ giá trị null và render đủ tên + đơn vị + tiêu đề mới', () => {
    const chiSo = [
      { ma: 'creatinin', ten: 'Creatinin máu', dv: 'µmol/L', v1: 88, v2: 138, duoi: 62, tren: 106, ngoai2: true },
      { ma: 'kali', ten: 'Kali máu', dv: 'mmol/L', v1: 4.5, v2: 4.7, duoi: 3.5, tren: 5.1, ngoai2: false },
      { ma: 'natri', ten: 'Natri máu', dv: 'mEq/L', v1: 136, v2: 140, duoi: 135, tren: 145, ngoai2: false },
      { ma: 'ast', ten: 'AST', dv: 'U/L', v1: 28, v2: 45, duoi: null, tren: 40, ngoai2: true },
      { ma: 'crp', ten: 'CRP', dv: 'mg/L', v1: 12.4, v2: 8.2, duoi: null, tren: 5, ngoai2: true },
      { ma: 'hb', ten: 'Hemoglobin', dv: 'g/L', v1: 125, v2: 121, duoi: 120, tren: 160, ngoai2: false },
      { ma: 'wbc', ten: 'Bạch cầu', dv: 'G/L', v1: 11.2, v2: 9.4, duoi: 4, tren: 10, ngoai2: false },
      { ma: 'inr', ten: 'INR', dv: 'ratio', v1: 1.1, v2: null, duoi: 0.8, tren: 1.2, ngoai2: false },
    ]

    const dong: Record<string, GiaTriO>[] = []
    for (const cs of chiSo) {
      // Cố ý đưa thời điểm mới trước để kiểm tra sắp xếp tăng dần theo thời gian
      dong.push({
        thoi_diem: '2026-12-03T10:30:00+07:00',
        ma_xet_nghiem: cs.ma,
        ten_xet_nghiem: cs.ten,
        gia_tri: cs.v2,
        don_vi: cs.dv,
        nguong_duoi: cs.duoi,
        nguong_tren: cs.tren,
        ngoai_nguong: cs.ngoai2,
        creatinin_tang_nhanh: false,
      })
      dong.push({
        thoi_diem: '2026-12-01T08:15:00+07:00',
        ma_xet_nghiem: cs.ma,
        ten_xet_nghiem: cs.ten,
        gia_tri: cs.v1,
        don_vi: cs.dv,
        nguong_duoi: cs.duoi,
        nguong_tren: cs.tren,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      })
    }

    const dacTa = taoDacTa()
    const boDuLieu = taoBoDuLieu(dong)
    const ketQua = tachNhieuXetNghiem(dacTa, boDuLieu)

    expect(ketQua).not.toBeNull()
    expect(ketQua?.tieuDe).toBe('Diễn tiến 8 chỉ số xét nghiệm')
    expect(ketQua?.chuoi).toHaveLength(8)

    // Không trộn chỉ số, đúng thứ tự xuất hiện và sắp điểm theo thời gian
    expect(ketQua?.chuoi.map((c) => c.ma)).toEqual(chiSo.map((c) => c.ma))
    expect(ketQua?.chuoi[0].diem.map((d) => d.giaTri)).toEqual([88, 138])
    // Giá trị null bị bỏ (INR chỉ còn 1 điểm)
    expect(ketQua?.chuoi[7].diem).toHaveLength(1)
    expect(ketQua?.chuoi[7].diem[0].giaTri).toBe(1.1)
    // 8 chuỗi đầu dùng --color-chuoi-1..8, không nét đứt
    expect(ketQua?.chuoi.map((c) => c.mau)).toEqual([
      'var(--color-chuoi-1)',
      'var(--color-chuoi-2)',
      'var(--color-chuoi-3)',
      'var(--color-chuoi-4)',
      'var(--color-chuoi-5)',
      'var(--color-chuoi-6)',
      'var(--color-chuoi-7)',
      'var(--color-chuoi-8)',
    ])
    expect(ketQua?.chuoi.every((c) => !c.netDut)).toBe(true)

    // Render qua KhungMinhHoa: có đủ tên + đơn vị, tiêu đề mới, không còn "Diễn tiến creatinin"
    const html = renderToStaticMarkup(createElement(KhungMinhHoa, { dacTa, boDuLieu }))
    expect(html).toContain('Diễn tiến 8 chỉ số xét nghiệm')
    expect(html).not.toContain('Diễn tiến creatinin')
    for (const cs of chiSo) {
      expect(html).toContain(`${cs.ten} (${cs.dv})`)
    }
    expect(html).toContain('1 lần đo')
    expect(html).toContain('ngoài ngưỡng')
    expect(html).toContain('var(--color-danger-solid)')
    expect(html).toContain('Minh hoạ, không phải khuyến cáo')

    // Thẻ "Mở hình" cũ trong MinhHoaChat cũng dùng tiêu đề mới
    const chatCardHtml = renderToStaticMarkup(
      createElement(MinhHoaChat, {
        cu: true,
        khoi: {
          ma: 'mh-xn',
          phien_ban: 'mh-0',
          dac_ta: dacTa,
          bo_du_lieu: boDuLieu,
          cong_thuc_hien_thi: null,
          nguon: ['XN-01'],
        },
      }),
    )
    expect(chatCardHtml).toContain('Diễn tiến 8 chỉ số xét nghiệm')
    expect(chatCardHtml).not.toContain('Diễn tiến creatinin')
  })

  it('tách riêng hai chuỗi khi cùng mã xét nghiệm nhưng khác đơn vị', () => {
    const boDuLieu = taoBoDuLieu([
      {
        thoi_diem: '2026-12-01T08:00:00+07:00',
        ma_xet_nghiem: 'creatinin',
        ten_xet_nghiem: 'Creatinin máu',
        gia_tri: 95,
        don_vi: 'µmol/L',
        nguong_duoi: 62,
        nguong_tren: 106,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      },
      {
        thoi_diem: '2026-12-02T08:00:00+07:00',
        ma_xet_nghiem: 'creatinin',
        ten_xet_nghiem: 'Creatinin máu',
        gia_tri: 1.2,
        don_vi: 'mg/dL',
        nguong_duoi: 0.7,
        nguong_tren: 1.2,
        ngoai_nguong: false,
        creatinin_tang_nhanh: false,
      },
    ])

    const ketQua = tachNhieuXetNghiem(taoDacTa(), boDuLieu)
    expect(ketQua).not.toBeNull()
    expect(ketQua?.chuoi).toHaveLength(2)
    expect(ketQua?.chuoi[0].donVi).toBe('µmol/L')
    expect(ketQua?.chuoi[0].diem.map((d) => d.giaTri)).toEqual([95])
    expect(ketQua?.chuoi[1].donVi).toBe('mg/dL')
    expect(ketQua?.chuoi[1].diem.map((d) => d.giaTri)).toEqual([1.2])
  })

  it('chuỗi thứ 9 dùng lại màu 1 nhưng nét đứt', () => {
    const dong: Record<string, GiaTriO>[] = []
    for (let i = 1; i <= 9; i++) {
      dong.push(
        {
          thoi_diem: '2026-12-01T08:00:00+07:00',
          ma_xet_nghiem: `xn_${i}`,
          ten_xet_nghiem: `Chỉ số ${i}`,
          gia_tri: i * 10,
          don_vi: `u${i}`,
          nguong_duoi: null,
          nguong_tren: null,
          ngoai_nguong: false,
          creatinin_tang_nhanh: false,
        },
        {
          thoi_diem: '2026-12-02T08:00:00+07:00',
          ma_xet_nghiem: `xn_${i}`,
          ten_xet_nghiem: `Chỉ số ${i}`,
          gia_tri: i * 10 + 2,
          don_vi: `u${i}`,
          nguong_duoi: null,
          nguong_tren: null,
          ngoai_nguong: false,
          creatinin_tang_nhanh: false,
        },
      )
    }

    const ketQua = tachNhieuXetNghiem(taoDacTa(), taoBoDuLieu(dong))
    expect(ketQua).not.toBeNull()
    if (!ketQua) return
    expect(ketQua.chuoi).toHaveLength(9)
    expect(ketQua.chuoi[8].mau).toBe('var(--color-chuoi-1)')
    expect(ketQua.chuoi[8].netDut).toBe(true)

    const html = renderToStaticMarkup(
      createElement(HinhNhieuXetNghiem, { moHinh: ketQua, chieuRong: 900, toanMan: true }),
    )
    expect(html).toContain('stroke-dasharray="5 3"')
  })
})
