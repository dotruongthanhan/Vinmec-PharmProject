import { describe, expect, it } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { VeSvg } from '../VeSvg'
import {
  dinhDangGiaTri,
  dungMoHinh,
  taoTrangThaiMacDinh,
} from '../dungMoHinh'
import type { PhanTuCot, PhanTuDai, PhanTuDiem, PhanTuDuong, PhanTuO } from '../dungMoHinh'
import type { BoDuLieu, DacTaMinhHoa, TepMauMinhHoa } from '../nguPhap'
import meropenemJson from '../mau/lieu-meropenem-crcl.json'
import tuongTacJson from '../mau/ma-tran-tuong-tac.json'
import thongKeJson from '../mau/thong-ke-thang.json'
import doanCases from './fixtures/doan.json'

it('định dạng logic mặc định theo nghĩa chung', () => {
  expect(dinhDangGiaTri(true)).toBe('Có')
  expect(dinhDangGiaTri(false)).toBe('Không')
})

it('dựng đoạn đang dùng đến hết miền thời gian và giữ giờ trên trục', () => {
  const sample = doanCases[0]
  const model = dungMoHinh(sample.dac_ta as DacTaMinhHoa, [sample.bo_du_lieu as unknown as BoDuLieu], {})
  const segment = model.phanTu.find((item) => item.loai === 'doan')
  expect(segment).toBeDefined()
  if (segment?.loai === 'doan') {
    expect(segment.dangDung).toBe(true)
    expect(segment.x2).toBe(model.vungVe.phai)
  }
  expect(model.trucX?.vach[0].nhan).toContain('08:00')
})

const MAU_MEROPENEM = meropenemJson as unknown as TepMauMinhHoa
const MAU_TUONG_TAC = tuongTacJson as unknown as TepMauMinhHoa
const MAU_THONG_KE = thongKeJson as unknown as TepMauMinhHoa

function thuThapCacSoTrongBoDuLieu(boDuLieu: readonly BoDuLieu[]): Set<string> {
  const tap = new Set<string>()
  const themSoTuChuoi = (text: string) => {
    const matches = text.match(/\d+(?:[.,]\d+)?/g)
    if (!matches) return
    for (const token of matches) {
      tap.add(token)
      tap.add(token.replace(',', '.'))
      tap.add(token.replace('.', ','))
    }
  }
  for (const ds of boDuLieu) {
    for (const row of ds.dong) {
      for (const val of Object.values(row)) {
        if (typeof val === 'number') {
          for (const fmt of [undefined, '0', '0.0', '0.00'] as const) {
            themSoTuChuoi(dinhDangGiaTri(val, fmt))
          }
          themSoTuChuoi(String(val))
        } else if (typeof val === 'string') {
          themSoTuChuoi(val)
        }
      }
    }
  }
  return tap
}

function kiemMoiSoDenTuDuLieu(cacChuoi: readonly string[], boDuLieu: readonly BoDuLieu[]): void {
  const tapHopLe = thuThapCacSoTrongBoDuLieu(boDuLieu)
  for (const chuoi of cacChuoi) {
    const matches = chuoi.match(/\d+(?:[.,]\d+)?/g) ?? []
    for (const token of matches) {
      expect(tapHopLe.has(token), `Số "${token}" trong "${chuoi}" không có trong bộ dữ liệu`).toBe(true)
    }
  }
}

describe('dungMoHinh – meropenem theo CrCl (DEMO-02)', () => {
  const dacTa = MAU_MEROPENEM.dac_ta as DacTaMinhHoa
  const boDuLieu = MAU_MEROPENEM.bo_du_lieu
  const ds2 = boDuLieu.find((d) => d.ma === 'ds-2')!
  const ds3 = boDuLieu.find((d) => d.ma === 'ds-3')!
  const creatininCa = Number(ds3.dong[0].creatinin)

  it('đặt creatinin bằng giá trị của ca thì điểm khớp ds-2, không hiện giả định và so_hien khớp khuyen_cao', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    expect(macDinh.cr).toBe(creatininCa)
    expect(macDinh.cn).toBe('thuc_te')

    const mh = dungMoHinh(dacTa, boDuLieu, macDinh)
    expect(mh.laGiaDinh).toBe(false)

    const dongKhop = ds2.dong.find(
      (r) => r.creatinin === creatininCa && r.loai_can_nang === 'thuc_te',
    )
    expect(dongKhop).toBeDefined()

    const cacDiem = mh.phanTu.filter((p): p is PhanTuDiem => p.loai === 'diem')
    expect(cacDiem).toHaveLength(1)
    expect(cacDiem[0].giaTriX).toBe(dongKhop!.crcl)
    expect(cacDiem[0].laGiaDinh).toBe(false)
    expect(cacDiem[0].nhan).toBeNull()

    const mucLieu = mh.soHien.find((item) => item.nhan === 'Mức liều')
    expect(mucLieu?.giaTri).toBe(dongKhop!.khuyen_cao)

    kiemMoiSoDenTuDuLieu(
      [
        mh.tieuDe,
        mh.phuDe,
        ...mh.soHien.map((s) => `${s.nhan}: ${s.giaTri}`),
        ...cacDiem.map((d) => d.giaTriChu),
      ],
      boDuLieu,
    )
  })

  it('kéo creatinin tới 120 thì điểm sang mức liều khác đúng theo ds-2 và hiện nhãn giả định', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    const mhCa = dungMoHinh(dacTa, boDuLieu, macDinh)
    const mh120 = dungMoHinh(dacTa, boDuLieu, { ...macDinh, cr: 120 })

    const dong120 = ds2.dong.find((r) => r.creatinin === 120 && r.loai_can_nang === 'thuc_te')
    expect(dong120).toBeDefined()

    const diem120 = mh120.phanTu.find((p): p is PhanTuDiem => p.loai === 'diem')!
    expect(diem120.giaTriX).toBe(dong120!.crcl)
    expect(diem120.laGiaDinh).toBe(true)
    expect(diem120.nhan).toBe('giả định')
    expect(mh120.laGiaDinh).toBe(true)

    const mucLieuCa = mhCa.soHien.find((item) => item.nhan === 'Mức liều')?.giaTri
    const mucLieu120 = mh120.soHien.find((item) => item.nhan === 'Mức liều')?.giaTri
    expect(mucLieu120).toBe(dong120!.khuyen_cao)
    expect(mucLieu120).not.toBe(mucLieuCa)

    kiemMoiSoDenTuDuLieu(
      [mh120.tieuDe, mh120.phuDe, ...mh120.soHien.map((s) => `${s.nhan}: ${s.giaTri}`)],
      boDuLieu,
    )
  })

  it('đổi loai_can_nang sang ly_tuong và hieu_chinh thì CrCl đổi theo đúng dòng trong ds-2', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    for (const loai of ['ly_tuong', 'hieu_chinh'] as const) {
      const dong = ds2.dong.find((r) => r.creatinin === creatininCa && r.loai_can_nang === loai)
      expect(dong).toBeDefined()

      const mh = dungMoHinh(dacTa, boDuLieu, { ...macDinh, cn: loai })
      const diem = mh.phanTu.find((p): p is PhanTuDiem => p.loai === 'diem')!
      expect(diem.giaTriX).toBe(dong!.crcl)
      expect(mh.soHien.find((item) => item.nhan === 'Mức liều')?.giaTri).toBe(dong!.khuyen_cao)
    }
  })

  it('mọi dòng ds-2 đều có điểm nằm trong đúng dải có khuyen_cao trùng với dòng đó', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    const mhGoc = dungMoHinh(dacTa, boDuLieu, macDinh)
    const cacDaiGoc = mhGoc.phanTu.filter((p): p is PhanTuDai => p.loai === 'dai')
    expect(cacDaiGoc.length).toBeGreaterThanOrEqual(4)
    expect(cacDaiGoc.some((d) => d.khoangChu === '26–50')).toBe(true)

    for (const row of ds2.dong) {
      const cr = Number(row.creatinin)
      const cn = String(row.loai_can_nang)
      const mh = dungMoHinh(dacTa, boDuLieu, { ...macDinh, cr, cn })
      const cacDai = mh.phanTu.filter((p): p is PhanTuDai => p.loai === 'dai')
      const diem = mh.phanTu.find((p): p is PhanTuDiem => p.loai === 'diem')
      expect(diem).toBeDefined()

      const daiKhop = cacDai.find((d) => d.nhan === row.khuyen_cao)
      expect(
        daiKhop,
        `Không tìm thấy dải cho khuyến cáo "${String(row.khuyen_cao)}" tại creatinin=${cr}, cn=${cn}`,
      ).toBeDefined()
      expect(
        diem!.cx,
        `Điểm CrCl=${String(row.crcl)} (cx=${diem!.cx}) lệch trái dải "${daiKhop!.khoangChu}" [${daiKhop!.x}, ${daiKhop!.x + daiKhop!.rong}]`,
      ).toBeGreaterThanOrEqual(daiKhop!.x - 0.01)
      expect(
        diem!.cx,
        `Điểm CrCl=${String(row.crcl)} (cx=${diem!.cx}) lệch phải dải "${daiKhop!.khoangChu}" [${daiKhop!.x}, ${daiKhop!.x + daiKhop!.rong}]`,
      ).toBeLessThanOrEqual(daiKhop!.x + daiKhop!.rong + 0.01)
    }
  })
})

describe('dungMoHinh – ma trận tương tác thuốc', () => {
  const dacTa = MAU_TUONG_TAC.dac_ta as DacTaMinhHoa
  const boDuLieu = MAU_TUONG_TAC.bo_du_lieu
  const ds1 = boDuLieu.find((d) => d.ma === 'ds-1')!

  it('sinh đúng số ô bằng số cặp trong ds-1', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    const mh = dungMoHinh(dacTa, boDuLieu, macDinh)
    const cacO = mh.phanTu.filter((p): p is PhanTuO => p.loai === 'o')
    expect(cacO).toHaveLength(ds1.dong.length)
  })

  it('ô ma trận co giãn theo bề rộng khung trong khoảng 32–72 px và căn giữa khi toàn màn', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    const mhHep = dungMoHinh(dacTa, boDuLieu, macDinh, { rong: 320 })
    const mhToanMan = dungMoHinh(dacTa, boDuLieu, macDinh, { rong: 960 })

    const oHep = mhHep.phanTu.filter((p): p is PhanTuO => p.loai === 'o')
    const oToanMan = mhToanMan.phanTu.filter((p): p is PhanTuO => p.loai === 'o')
    expect(oHep.length).toBeGreaterThan(0)
    expect(oToanMan.length).toBeGreaterThan(0)

    const kichThuocHep = oHep[0].rong + 4
    const kichThuocToanMan = oToanMan[0].rong + 4
    expect(kichThuocHep).toBeGreaterThanOrEqual(32)
    expect(kichThuocHep).toBeLessThanOrEqual(72)
    expect(kichThuocToanMan).toBeGreaterThanOrEqual(32)
    expect(kichThuocToanMan).toBeLessThanOrEqual(72)
    expect(kichThuocToanMan).toBeGreaterThanOrEqual(kichThuocHep)

    const rongLuoiToanMan = mhToanMan.vungVe.phai - mhToanMan.vungVe.trai
    if (rongLuoiToanMan < 960 - 192) {
      const leTrai = mhToanMan.vungVe.trai
      const lePhai = mhToanMan.rong - mhToanMan.vungVe.phai
      expect(leTrai).toBeGreaterThan(136)
      expect(Math.abs(leTrai - lePhai)).toBeLessThanOrEqual(90)
    }
  })

  it('lọc theo mức độ chỉ giữ lại đúng các cặp thuộc mức độ đó', () => {
    const macDinh = taoTrangThaiMacDinh(dacTa, boDuLieu)
    const cacMucCoThat = [...new Set(ds1.dong.map((row) => String(row.muc_do)))]
    expect(cacMucCoThat.length).toBeGreaterThan(0)

    for (const muc of cacMucCoThat) {
      const kyVong = ds1.dong.filter((row) => row.muc_do === muc)
      const mh = dungMoHinh(dacTa, boDuLieu, { ...macDinh, loc_muc: [muc] })
      const cacO = mh.phanTu.filter((p): p is PhanTuO => p.loai === 'o')
      expect(cacO).toHaveLength(kyVong.length)
      expect(cacO.every((item) => item.mucDo === muc)).toBe(true)
    }
  })
})

describe('dungMoHinh – thống kê tháng giả lập', () => {
  const danhSachDacTa = MAU_THONG_KE.dac_ta as readonly DacTaMinhHoa[]
  const boDuLieu = MAU_THONG_KE.bo_du_lieu

  it('hình đường bật/tắt khoa giữ đúng các khoa đang bật', () => {
    const dacTaDuong = danhSachDacTa[0]
    const macDinh = taoTrangThaiMacDinh(dacTaDuong, boDuLieu)
    const mhDayDu = dungMoHinh(dacTaDuong, boDuLieu, macDinh)
    const duongDayDu = mhDayDu.phanTu.filter((p): p is PhanTuDuong => p.loai === 'duong')
    expect(duongDayDu).toHaveLength(4)

    const mhHaiKhoa = dungMoHinh(dacTaDuong, boDuLieu, {
      ...macDinh,
      chon_khoa: ['Khoa A', 'Khoa C'],
    })
    const duongHaiKhoa = mhHaiKhoa.phanTu.filter((p): p is PhanTuDuong => p.loai === 'duong')
    expect(duongHaiKhoa.map((d) => d.nhom).sort()).toEqual(['Khoa A', 'Khoa C'])
  })

  it('hình cột vẽ đúng tổng theo khoa và trục Y bắt đầu từ 0', () => {
    const dacTaCot = danhSachDacTa[1]
    const macDinh = taoTrangThaiMacDinh(dacTaCot, boDuLieu)
    const mh = dungMoHinh(dacTaCot, boDuLieu, macDinh)
    const cacCot = mh.phanTu.filter((p): p is PhanTuCot => p.loai === 'cot')
    expect(cacCot).toHaveLength(4)
    expect(mh.trucY?.vach[0]?.nhan).toBe('0')
  })
})


it('nhãn thời gian và chú giải của biểu đồ creatinin', () => {
  const data: BoDuLieu[] = [
    { ma: 'ds-1', cot: [{ ten: 'thoi_diem', kieu: 'thoi_gian', don_vi: null }, { ten: 'gia_tri', kieu: 'dinh_luong', don_vi: 'µmol/L', nhan: 'Creatinin' }], dong: [
      { thoi_diem: '2026-11-07T05:30:00+07:00', gia_tri: 150 },
      { thoi_diem: '2026-11-10T05:30:00+07:00', gia_tri: 212 },
    ] },
    { ma: 'ds-2', cot: [{ ten: 'thoi_diem', kieu: 'thoi_gian', don_vi: null }, { ten: 'nhan', kieu: 'danh_muc', don_vi: null }], dong: [{ thoi_diem: '2026-11-06T10:00:00+07:00', nhan: 'Vào viện' }] },
  ]
  const spec = { phien_ban: 'mh-1', tieu_de: 'Diễn tiến', nguon: [], lop: [
    { dau: 'duong', du_lieu: 'ds-1', ma_hoa: { x: { cot: 'thoi_diem' }, y: { cot: 'gia_tri' } } },
    { dau: 'quy_tac', du_lieu: 'ds-2', ma_hoa: { x: { cot: 'thoi_diem' } } },
  ] } as DacTaMinhHoa
  const model = dungMoHinh(spec, data, {})
  const ticks = model.trucX?.vach ?? []
  expect(ticks.every((tick, i) => i === 0 || tick.toaDo - ticks[i - 1].toaDo >= 85)).toBe(true)
  expect(ticks.every((tick) => /^\d{2}\/\d{2} \d{2}:\d{2}$/.test(tick.nhan))).toBe(true)
  expect(model.chuGiai.map((item) => item.nhan)).toEqual(expect.arrayContaining(['Creatinin', '1. Vào viện']))
  expect(model.trucY?.tieuDe).toBe('Creatinin (µmol/L)')
})


it('đặt năm mốc tham chiếu đúng thang thời gian và nhãn không giao nhau', () => {
  const times = ['2026-11-06T10:00:00+07:00', '2026-11-07T05:30:00+07:00', '2026-11-10T05:30:00+07:00', '2026-11-10T05:40:00+07:00', '2026-11-10T05:50:00+07:00']
  const data: BoDuLieu[] = [
    { ma: 'ds-1', cot: [{ ten: 'thoi_diem', kieu: 'thoi_gian', don_vi: null }, { ten: 'gia_tri', kieu: 'dinh_luong', don_vi: 'umol/L', nhan: 'Giá trị' }], dong: [{ thoi_diem: times[1], gia_tri: 150 }, { thoi_diem: times[2], gia_tri: 212 }] },
    { ma: 'ds-2', cot: [{ ten: 'thoi_diem', kieu: 'thoi_gian', don_vi: null }, { ten: 'nhan', kieu: 'danh_muc', don_vi: null }], dong: times.map((thoi_diem, i) => ({ thoi_diem, nhan: `Mốc ${i + 1}` })) },
  ]
  const spec = { phien_ban: 'mh-1', tieu_de: 'Diễn tiến', nguon: [], truc: { y: { tieu_de: 'Giá trị' } }, lop: [
    { dau: 'duong', du_lieu: 'ds-1', ma_hoa: { x: { cot: 'thoi_diem' }, y: { cot: 'gia_tri' } } },
    ...times.map((_, i) => ({ dau: 'quy_tac', du_lieu: 'ds-2', ma_hoa: { x: { o: { ds: 'ds-2', cot: 'thoi_diem', dong: i } } } })),
  ] } as DacTaMinhHoa
  const model = dungMoHinh(spec, data, {})
  const marks = model.phanTu.filter((p) => p.loai === 'quy_tac')
  expect(marks).toHaveLength(5)
  expect(marks.every((p, i) => p.x1 >= model.vungVe.trai && p.x1 <= model.vungVe.phai && (i === 0 || p.x1 > marks[i - 1].x1))).toBe(true)
  expect(model.trucY?.tieuDe).toBe('Giá trị (umol/L)')
  expect(model.trucY?.tieuDe).not.toBe('Giá trị')
  const svg = renderToStaticMarkup(createElement(VeSvg, { moHinh: model }))
  expect(svg).toContain('Giá trị (umol/L)')
  for (const mark of marks) {
    expect(svg).toContain(`x1="${mark.x1}" y1="${mark.y1}" x2="${mark.x2}"`)
  }
  expect(model.chuGiai.map((x) => x.nhan)).toEqual(expect.arrayContaining(times.map((_, i) => `${i + 1}. Mốc ${i + 1}`)))
  for (let i = 0; i < marks.length; i++) for (let j = 0; j < i; j++) {
    expect(Math.abs(marks[i].xNhan - marks[j].xNhan) >= 20 || Math.abs(marks[i].yNhan - marks[j].yNhan) >= 14).toBe(true)
  }
})


it('bỏ số không thừa sau khi làm tròn', () => {
  expect(dinhDangGiaTri(15.998755241090146, '0.0')).toBe('16')
  expect(dinhDangGiaTri(15.5, '0.0')).toBe('15,5')
  expect(dinhDangGiaTri(15.5, '0.00')).toBe('15,5')
})

it('dải không mã hóa màu không tạo chú giải và nhãn không mất chữ', () => {
  const dacTa = {
    phien_ban: 'mh-1', tieu_de: 'Thang liều',
    lop: [{ dau: 'dai', du_lieu: 'ds-1', ma_hoa: { x_tu: { cot: 'tu' }, x_den: { cot: 'den' }, nhan: { cot: 'nhan' } } }],
    nguon: [],
  } as unknown as DacTaMinhHoa
  const label = 'Một nửa liều khuyến cáo, mỗi 12 giờ'
  const ds = [{ ma: 'ds-1', cot: [{ ten: 'tu', kieu: 'dinh_luong', don_vi: null }, { ten: 'den', kieu: 'dinh_luong', don_vi: null }, { ten: 'nhan', kieu: 'danh_muc', don_vi: null }, { ten: 'can_chinh', kieu: 'logic', don_vi: null }], dong: [{ tu: 0, den: 10, nhan: label, can_chinh: true }, { tu: 10, den: 25, nhan: label, can_chinh: true }, { tu: 25, den: 50, nhan: label, can_chinh: false }, { tu: 50, den: 80, nhan: label, can_chinh: false }] }] as BoDuLieu[]
  const model = dungMoHinh(dacTa, ds, {})
  expect(model.chuGiai).toEqual([])
  const html = renderToStaticMarkup(createElement(VeSvg, { moHinh: model }))
  const parts = [...html.matchAll(/<tspan[^>]*>(.*?)<\/tspan>/g)].map((m) => m[1].trim())
  expect(parts.length).toBeGreaterThan(1)
  expect(parts.join(' ')).toBe(Array(4).fill(label).join(' '))
})


it('s? CrCl của ca v? giờ ??nh d?ng ??nh d?ng th?ng nh?t', () => {
  const value = 15.998755241090146
  const ds: BoDuLieu[] = [
    { ma: 'ds-1', cot: [
      { ten: 'bien_ve_tu', kieu: 'dinh_luong', don_vi: null }, { ten: 'bien_ve_den', kieu: 'dinh_luong', don_vi: null },
      { ten: 'khuyen_cao', kieu: 'danh_muc', don_vi: null }, { ten: 'can_chinh', kieu: 'logic', don_vi: null, nhan_dung: 'Cần chỉnh liều', nhan_sai: 'Không cần chỉnh' },
      { ten: 'bao_gom_tu', kieu: 'logic', don_vi: null }, { ten: 'bao_gom_den', kieu: 'logic', don_vi: null },
    ], dong: [
      { bien_ve_tu: null, bien_ve_den: 10, khuyen_cao: 'Một nửa liều khuyến cáo, mỗi 24 giờ', can_chinh: true, bao_gom_tu: false, bao_gom_den: true },
      { bien_ve_tu: 10, bien_ve_den: 25, khuyen_cao: 'Một nửa liều khuyến cáo, mỗi 12 giờ', can_chinh: true, bao_gom_tu: false, bao_gom_den: true },
      { bien_ve_tu: 25, bien_ve_den: 50, khuyen_cao: 'Liều khuyến cáo, mỗi 12 giờ', can_chinh: false, bao_gom_tu: false, bao_gom_den: true },
      { bien_ve_tu: 50, bien_ve_den: null, khuyen_cao: 'Liều khuyến cáo, mỗi 8 giờ', can_chinh: false, bao_gom_tu: false, bao_gom_den: false },
    ] },
    { ma: 'ds-2', cot: [{ ten: 'gia_tri', kieu: 'dinh_luong', don_vi: 'mL/min' }], dong: [{ gia_tri: value }] },
    { ma: 'ds-4', cot: [{ ten: 'creatinin', kieu: 'dinh_luong', don_vi: null }, { ten: 'loai_can_nang', kieu: 'danh_muc', don_vi: null }, { ten: 'crcl', kieu: 'dinh_luong', don_vi: 'mL/min' }], dong: [{ creatinin: 212, loai_can_nang: 'thuc_te', crcl: value }] },
  ]
  const khoang = { ds: 'ds-1', cot: 'khuyen_cao', tu: 'bien_ve_tu', den: 'bien_ve_den', bao_gom_tu: 'bao_gom_tu', bao_gom_den: 'bao_gom_den', gia_tri: { ds: 'ds-4', cot: 'crcl', theo_tham_so: true } }
  const dacTa: DacTaMinhHoa = {
    phien_ban: 'mh-1', tieu_de: 'Thang liều', nguon: [],
    lop: [
      { dau: 'dai', du_lieu: 'ds-1', ma_hoa: { x_tu: { cot: 'bien_ve_tu' }, x_den: { cot: 'bien_ve_den' }, nhan: { cot: 'khuyen_cao' } } },
      { dau: 'diem', du_lieu: 'ds-4', loc: [{ cot: 'creatinin', bang_tham_so: 'cr' }, { cot: 'loai_can_nang', bang_tham_so: 'cn' }], ma_hoa: { x: { cot: 'crcl' } } },
      { dau: 'diem', du_lieu: 'ds-2', ma_hoa: { x: { cot: 'gia_tri' }, nhan: { chu: 'CrCl của ca' } } },
    ],
    phu_de: [{ chu: 'CrCl của ca: ' }, { o: { ds: 'ds-2', cot: 'gia_tri', dong: 0, dinh_dang: '0.0' } }, { o_theo_khoang: khoang }],
    so_hien: [{ nhan: 'CrCl', o: { ds: 'ds-4', cot: 'crcl', theo_tham_so: true, dinh_dang: '0.0' } }, { nhan: 'Liều', o_theo_khoang: khoang }],
  }
  const model = dungMoHinh(dacTa, ds, { cr: 212, cn: 'thuc_te' })
  expect(model.chuGiai).toEqual([])
  const colored: DacTaMinhHoa = { ...dacTa, lop: [{ ...dacTa.lop[0], ma_hoa: { ...dacTa.lop[0].ma_hoa, mau: { cot: 'can_chinh' } } }, ...dacTa.lop.slice(1)] }
  expect(dungMoHinh(colored, ds, { cr: 212, cn: 'thuc_te' }).chuGiai.map(x => x.nhan)).toEqual(['Cần chỉnh liều', 'Không cần chỉnh'])
  expect(model.phuDe).toContain('CrCl của ca: 16')
  expect(model.phuDe).toContain('Một nửa liều khuyến cáo, mỗi 12 giờ')
  expect(model.soHien.map(x => x.giaTri)).toEqual(['16', 'Một nửa liều khuyến cáo, mỗi 12 giờ'])
  const points = model.phanTu.filter((p): p is PhanTuDiem => p.loai === 'diem')
  expect(points).toHaveLength(2)
  for (const p of points) { expect(p.giaTriChu).toBe('16'); expect(p.moTa).toContain('16'); expect(p.moTa).not.toContain('16,0') }
})
