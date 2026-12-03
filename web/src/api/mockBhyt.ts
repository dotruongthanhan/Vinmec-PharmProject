import { MOCK_DRUGS } from './mockLookup.ts'
import type { ChiTietCa, CoSoBHYT, DongDanhMuc, KetQuaBHYTAI, KetQuaBHYTCa, KetQuaDongBHYT, NutKetQua, QuyDinhChung, TraCuuBHYT, VanBanBHYT } from './types.ts'
import { flattenOrderLines } from '../lib/unifiedOrderLines.ts'

/** Văn bản danh mục BHYT dùng cho dữ liệu mẫu chế độ demo (hợp đồng v1.11). */
export const MOCK_VAN_BAN_BHYT: VanBanBHYT = {
  van_ban_id: 'TT-20-2022',
  so_hieu: '20/2022/TT-BYT',
  ngay_ky: '2022-12-31',
  hieu_luc_tu: '2023-03-01',
  hieu_luc_den: null,
  nguon_lay: 'Bảng HTML thứ cấp, đối chiếu VBHN 15/VBHN-BYT (dữ liệu mẫu demo)',
  sha256: null,
  ngay_lay: '2026-12-02',
}

export const MOCK_GHI_CHU_TY_LE = 'Tỷ lệ thanh toán của thuốc, chưa tính mức hưởng của thẻ.'
export const MOCK_MIEN_TRU_BHYT = 'Thông tin tham khảo theo văn bản, không thay giám định của BHXH.'

/** Các quy định chung áp dụng theo TT 37/2024/TT-BYT cho chế độ demo. */
export const MOCK_QUY_DINH_CHUNG_BHYT: QuyDinhChung[] = [
  {
    ma: 'chi_dinh_bon_nguon',
    noi_dung:
      'Chỉ định cần phù hợp một trong bốn nguồn: tờ HDSD đã cấp phép, HDSD biệt dược gốc/sinh phẩm tham chiếu, hướng dẫn chẩn đoán điều trị của Bộ Y tế hoặc Dược thư Quốc gia bản mới nhất.',
    can_cu: 'TT 37/2024/TT-BYT, Điều 8, khoản 3',
    ap_dung: 'luu_y',
  },
  {
    ma: 'dau_sao_hoi_chan',
    noi_dung: 'Thuốc có ký hiệu dấu sao phải hội chẩn trước khi dùng (trừ trường hợp cấp cứu).',
    can_cu: 'TT 37/2024/TT-BYT, Điều 10, khoản 5',
    ap_dung: 'kiem_duoc',
  },
  {
    ma: 'dieu_kien_co_so_cot_ghi_chu',
    noi_dung: 'Thuốc có điều kiện về cơ sở hoặc cấp chuyên môn ở cột ghi chú chỉ được thanh toán khi cơ sở đáp ứng.',
    can_cu: 'TT 37/2024/TT-BYT, Điều 10, khoản 6',
    ap_dung: 'kiem_duoc',
  },
]

interface MockBhytEntry {
  ten_hien_thi: string
  don_chat: DongDanhMuc[]
  phoi_hop: DongDanhMuc[]
}

const MOCK_BHYT_BY_ID: Record<string, MockBhytEntry> = {
  albumin: {
    ten_hien_thi: 'Albumin',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:463:1',
        phu_luc: 'I',
        stt: 463,
        thu_tu_dong: 1,
        nhom_tac_dung: '11.3. Máu và chế phẩm máu',
        ten_hoat_chat_van_ban: 'Albumin',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'albumin',
            ten: 'Albumin',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm truyền',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 70,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [70],
        ghi_chu_nguyen_van:
          'Quỹ bảo hiểm y tế thanh toán 70% trong trường hợp: nồng độ albumin máu ≤ 2,5 g/dl, hoặc sốc, hoặc hội chứng suy hô hấp tiến triển.',
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: 37,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [
      {
        dong_id: 'TT-20-2022:PL1:464:1',
        phu_luc: 'I',
        stt: 464,
        thu_tu_dong: 1,
        nhom_tac_dung: '11.3. Máu và chế phẩm máu',
        ten_hoat_chat_van_ban: 'Albumin + immuno globulin',
        la_phoi_hop: true,
        dang_thay_the: false,
        thanh_phan_thieu: ['immuno globulin'],
        thanh_phan: [
          {
            hoat_chat_id: 'albumin',
            ten: 'Albumin',
            cach_khop: 'tach_phoi_hop',
            do_tin_cay_anh_xa: 'can_duyet',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm truyền',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van:
          'Quỹ bảo hiểm y tế thanh toán trong những trường hợp sốc do nguyên nhân: bỏng, chấn thương, mất nước, nhiễm trùng nặng.',
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: 37,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
  },
  isosorbide: {
    ten_hien_thi: 'Isosorbid (dinitrat hoặc mononitrat)',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:490:1',
        phu_luc: 'I',
        stt: 490,
        thu_tu_dong: 1,
        nhom_tac_dung: '12.1. Thuốc điều trị đau thắt ngực',
        ten_hoat_chat_van_ban: 'Isosorbid (dinitrat hoặc mononitrat)',
        la_phoi_hop: false,
        dang_thay_the: true,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'isosorbide_dinitrate',
            ten: 'Isosorbid dinitrat',
            cach_khop: 'tach_phoi_hop',
            do_tin_cay_anh_xa: 'can_duyet',
          },
          {
            hoat_chat_id: 'isosorbide',
            ten: 'Isosorbid',
            cach_khop: 'tach_phoi_hop',
            do_tin_cay_anh_xa: 'can_duyet',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Uống, đặt dưới lưỡi',
        nhom_duong_dung: ['uong'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV', 'PK_TRAM'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: 39,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
      {
        dong_id: 'TT-20-2022:PL1:490:2',
        phu_luc: 'I',
        stt: 490,
        thu_tu_dong: 2,
        nhom_tac_dung: '12.1. Thuốc điều trị đau thắt ngực',
        ten_hoat_chat_van_ban: 'Isosorbid (dinitrat hoặc mononitrat)',
        la_phoi_hop: false,
        dang_thay_the: true,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'isosorbide_dinitrate',
            ten: 'Isosorbid dinitrat',
            cach_khop: 'tach_phoi_hop',
            do_tin_cay_anh_xa: 'can_duyet',
          },
          {
            hoat_chat_id: 'isosorbide',
            ten: 'Isosorbid',
            cach_khop: 'tach_phoi_hop',
            do_tin_cay_anh_xa: 'can_duyet',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm, khí dung, xịt',
        nhom_duong_dung: ['tiem', 'ho_hap'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: 39,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [],
  },
  trastuzumab: {
    ten_hien_thi: 'Trastuzumab',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:402:1',
        phu_luc: 'I',
        stt: 402,
        thu_tu_dong: 1,
        nhom_tac_dung: '13.2. Thuốc điều trị đích',
        ten_hoat_chat_van_ban: 'Trastuzumab',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'trastuzumab',
            ten: 'Trastuzumab',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm truyền',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: null,
        co_ty_le_theo_nhanh: true,
        ty_le_cac_gia_tri: [60, 50],
        ghi_chu_nguyen_van:
          'Quỹ bảo hiểm y tế thanh toán tại bệnh viện hạng đặc biệt, hạng I và bệnh viện chuyên khoa ung bướu hạng II: thanh toán 60% đối với ung thư vú có thụ thể HER2 dương tính; thanh toán 50% đối với ung thư dạ dày tiến xa có thụ thể HER2 dương tính.',
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [],
  },
  levetiracetam: {
    ten_hien_thi: 'Levetiracetam',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:151:1',
        phu_luc: 'I',
        stt: 151,
        thu_tu_dong: 1,
        nhom_tac_dung: '5.1. Thuốc chống động kinh',
        ten_hoat_chat_van_ban: 'Levetiracetam',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'levetiracetam',
            ten: 'Levetiracetam',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Uống',
        nhom_duong_dung: ['uong'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
      {
        dong_id: 'TT-20-2022:PL1:151:2',
        phu_luc: 'I',
        stt: 151,
        thu_tu_dong: 2,
        nhom_tac_dung: '5.1. Thuốc chống động kinh',
        ten_hoat_chat_van_ban: 'Levetiracetam',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'levetiracetam',
            ten: 'Levetiracetam',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm truyền',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van:
          'Quỹ bảo hiểm y tế thanh toán tại bệnh viện hạng đặc biệt, hạng I, hạng II và bệnh viện chuyên khoa tâm thần.',
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [],
  },
  meropenem: {
    ten_hien_thi: 'Meropenem',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:227:1',
        phu_luc: 'I',
        stt: 227,
        thu_tu_dong: 1,
        nhom_tac_dung: '6.2. Nhóm beta-lactam khác',
        ten_hoat_chat_van_ban: 'Meropenem',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'meropenem',
            ten: 'Meropenem',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II'] },
        can_hoi_chan: true,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [],
  },
  metformin: {
    ten_hien_thi: 'Metformin',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:790:1',
        phu_luc: 'I',
        stt: 790,
        thu_tu_dong: 1,
        nhom_tac_dung: '20.4. Thuốc điều trị đái tháo đường',
        ten_hoat_chat_van_ban: 'Metformin',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'metformin',
            ten: 'Metformin',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Uống',
        nhom_duong_dung: ['uong'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV', 'PK_TRAM'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [
      {
        dong_id: 'TT-20-2022:PL1:799:1',
        phu_luc: 'I',
        stt: 799,
        thu_tu_dong: 1,
        nhom_tac_dung: '20.4. Thuốc điều trị đái tháo đường',
        ten_hoat_chat_van_ban: 'Metformin + Glibenclamid',
        la_phoi_hop: true,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'metformin',
            ten: 'Metformin',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
          {
            hoat_chat_id: 'glyburide',
            ten: 'Glibenclamid',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Uống',
        nhom_duong_dung: ['uong'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV', 'PK_TRAM'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
  },
  amiodarone: {
    ten_hien_thi: 'Amiodaron',
    don_chat: [
      {
        dong_id: 'TT-20-2022:PL1:500:1',
        phu_luc: 'I',
        stt: 500,
        thu_tu_dong: 1,
        nhom_tac_dung: '12.2. Thuốc chống loạn nhịp',
        ten_hoat_chat_van_ban: 'Amiodaron',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'amiodarone',
            ten: 'Amiodaron',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Uống',
        nhom_duong_dung: ['uong'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
      {
        dong_id: 'TT-20-2022:PL1:500:2',
        phu_luc: 'I',
        stt: 500,
        thu_tu_dong: 2,
        nhom_tac_dung: '12.2. Thuốc chống loạn nhịp',
        ten_hoat_chat_van_ban: 'Amiodaron',
        la_phoi_hop: false,
        dang_thay_the: false,
        thanh_phan_thieu: [],
        thanh_phan: [
          {
            hoat_chat_id: 'amiodarone',
            ten: 'Amiodaron',
            cach_khop: 'chinh_xac',
            do_tin_cay_anh_xa: 'tu_dong',
          },
        ],
        khop_theo_ten: false,
        duong_dung_van_ban: 'Tiêm',
        nhom_duong_dung: ['tiem'],
        noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
        can_hoi_chan: false,
        ty_le_thanh_toan: 100,
        co_ty_le_theo_nhanh: false,
        ty_le_cac_gia_tri: [100],
        ghi_chu_nguyen_van: null,
        tieu_chi: [],
        bieu_thuc_dieu_kien: null,
        trang_pdf_vbhn15: null,
        do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        trang_thai: 'cho_duoc_si_duyet',
      },
    ],
    phoi_hop: [],
  },
}

const BHYT_ID_ALIASES: Record<string, string> = {
  albumin_human_usp: 'albumin',
  isosorbid: 'isosorbide',
  isosorbide_dinitrate: 'isosorbide',
  isosorbide_mononitrate: 'isosorbide',
}

export const MOCK_CO_SO_BHYT: CoSoBHYT = {
  ten_hien_thi: 'Bệnh viện X giả lập hạng I',
  hang: 'I',
  ma_hang_danh_muc: 'DB_I',
  loai_benh_vien: 'da_khoa',
  ghi_chu: 'Cơ sở giả lập cho MVP, không phải cơ sở thật',
}

/** Bổ sung mã dòng và ví dụ BHYT vào bản sao ca demo, không thay dữ liệu nguồn. */
export function addMockBhytLines(detail: ChiTietCa): ChiTietCa {
  for (const order of detail.danh_sach_y_lenh ?? []) {
    order.dong_meta = order.dong.map((_, index) => ({
      ...order.dong_meta?.[index],
      chi_tiet_y_lenh_id: order.dong_meta?.[index]?.chi_tiet_y_lenh_id ??
        `CT-${detail.ca_id.replace('-', '')}-${order.la_trong_tam ? '' : 'NEN-'}${String(index + 1).padStart(2, '0')}`,
    }))
  }
  const focus = detail.danh_sach_y_lenh?.find((order) => order.la_trong_tam)
  if (detail.ca_id === 'DEMO-02' && focus && !focus.dong_meta?.some((meta) => meta.chi_tiet_y_lenh_id?.endsWith('BHYT-DAT'))) {
    for (const suffix of ['DAT', 'THIEU', 'TU-TUC']) {
      focus.dong.push({
        Thuốc: 'Albumin 20% 50 mL', Liều: '—', 'Tần suất': '—', 'Đường dùng': 'Tiêm truyền', 'Lịch dùng': '—',
      })
      focus.dong_meta!.push({ chi_tiet_y_lenh_id: `CT-DEMO02-BHYT-${suffix}` })
    }
  }
  return detail
}

/** Kết quả minh họa, không thực hiện suy luận lâm sàng từ hồ sơ demo. */
export function buildMockCaseBhyt(detail: ChiTietCa): KetQuaBHYTCa {
  const dong = flattenOrderLines(detail).filter((line) => line.chiTietYLenhId).slice(0, 60).map((line): KetQuaDongBHYT => {
    const id = line.chiTietYLenhId!
    const isAlbumin = id.includes('BHYT-')
    const isMeropenem = line.tenThuoc.toLowerCase().includes('meropenem')
    const lookup = buildMockBhytThuoc(isAlbumin ? 'albumin' : isMeropenem ? 'meropenem' : line.tenThuoc.toLowerCase().split(' ')[0])
    const row = lookup?.don_chat[0] ?? null
    const ketLuan: KetQuaDongBHYT['ket_luan'] = id.endsWith('TU-TUC') ? 'khong_ap_dung'
      : id.endsWith('BHYT-DAT') ? 'dat' : isMeropenem ? 'can_xem'
        : row ? 'khong_du_du_lieu' : 'ngoai_danh_muc'
    const summary: Record<KetQuaDongBHYT['ket_luan'], string> = {
      dat: 'Ví dụ giả lập: Albumin 2,3 g/dl (≤ 2,5 g/dl) trong 7 ngày trước khi dùng.',
      can_xem: 'Ví dụ giả lập: chưa có phiếu hội chẩn trước khi dùng Meropenem; chưa đạt điều kiện hội chẩn.',
      khong_du_du_lieu: 'Ví dụ giả lập: chưa có albumin trong 7 ngày trước khi dùng; cần dược sĩ kiểm chứng.',
      ngoai_danh_muc: 'Ví dụ giả lập: không tìm thấy thuốc trong danh mục BHYT demo.',
      khong_ap_dung: 'Ví dụ giả lập: dòng thuốc tự túc, không áp dụng thanh toán BHYT.',
    }
    const labels: Record<KetQuaDongBHYT['ket_luan'], string> = {
      dat: 'Đủ điều kiện ghi trong danh mục', can_xem: 'Chưa đạt điều kiện',
      khong_du_du_lieu: 'Chưa đủ bằng chứng', ngoai_danh_muc: 'Ngoài danh mục BHYT', khong_ap_dung: 'Không áp dụng BHYT',
    }
    const node: NutKetQua | null = row && ketLuan !== 'khong_ap_dung' ? {
      phep: 'tieu_chi', trang_thai: ketLuan === 'dat' ? 'dat' : ketLuan === 'can_xem' ? 'khong_dat' : 'khong_du_du_lieu',
      ty_le: null, noi_dung: null, ngoai_pham_vi: false, con: [],
      tieu_chi: {
        tieu_chi_id: `${row.dong_id}:TC1`, loai: isMeropenem ? 'phieu_hoi_chan' : 'xet_nghiem_nguong',
        mo_ta: isMeropenem ? 'Hội chẩn trước khi dùng (trừ cấp cứu)' : 'Albumin máu ≤ 2,5 g/dl',
        doan_nguyen_van: row.ghi_chu_nguyen_van ?? '', trang_thai_duyet: 'cho_duoc_si_duyet',
      },
      giai_thich: summary[ketLuan],
      bang_chung: ketLuan === 'dat' ? [{ loai: 'xet_nghiem', ban_ghi_id: null, mo_ta: 'Albumin 2,3 g/dl (giả lập)', sau_khi_dung: false }] : [],
    } : null
    if (detail.ca_id === 'DEMO-02' && id.endsWith('BHYT-THIEU') && node) {
      node.phep = 'tat_ca'
      node.con = [0, 1].map((index) => ({
        ...node, phep: 'tieu_chi', con: [],
        tieu_chi: {
          ...node.tieu_chi!, tieu_chi_id: `${row!.dong_id}:AI${index + 1}`,
          loai: 'tinh_trang_lam_sang', mo_ta: `Tiêu chí văn bản tự do mẫu ${index + 1} (giả lập)`,
        },
      }))
      node.tieu_chi = null
    }
    return {
      chi_tiet_y_lenh_id: id, ten_hien_thi: line.tenThuoc, nhom: line.laTrongTam ? 'cho_duyet' : 'dang_dung',
      hoat_chat_ids: isAlbumin ? ['albumin_human_usp'] : row?.thanh_phan.map((part) => part.hoat_chat_id) ?? [],
      nhom_duong_dung: row?.nhom_duong_dung[0] ?? null,
      ket_luan: ketLuan, nhan_hien_thi: labels[ketLuan], tom_tat: summary[ketLuan],
      dong_danh_muc: ketLuan === 'khong_ap_dung' ? null : row, dong_ung_vien: [],
      ty_le_thanh_toan: ketLuan === 'dat' ? row?.ty_le_thanh_toan ?? null : null,
      ty_le_neu_dat: ketLuan === 'khong_du_du_lieu' || ketLuan === 'can_xem' ? row?.ty_le_thanh_toan ?? null : null,
      cac_ty_le_co_the: [], cay_ket_qua: node,
      luu_y: [MOCK_QUY_DINH_CHUNG_BHYT[0].noi_dung], du_lieu_chua_duyet: row !== null,
    }
  })
  return { ca_id: detail.ca_id, co_so: MOCK_CO_SO_BHYT, van_ban: MOCK_VAN_BAN_BHYT, dong, bi_cat: false, mien_tru: `${MOCK_MIEN_TRU_BHYT} Tỷ lệ chưa tính mức hưởng của thẻ.` }
}

/** Minh họa trích dẫn giả lập, không suy luận hoặc sửa kết luận BHYT. */
export function buildMockCaseBhytAi(result: KetQuaBHYTCa, startedAt?: number, delayMs = 0): KetQuaBHYTAI {
  const enabled = result.ca_id === 'DEMO-02'
  const status = !enabled ? 'tat' : startedAt === undefined ? 'chua_chay'
    : Date.now() - startedAt < delayMs ? 'dang_chay' : 'xong'
  const row = result.dong.find((line) => line.chi_tiet_y_lenh_id.endsWith('BHYT-THIEU'))
  const leaves = row?.cay_ket_qua?.con ?? []
  return {
    ca_id: result.ca_id, trang_thai: status,
    dong: status === 'xong' && row ? [{
      chi_tiet_y_lenh_id: row.chi_tiet_y_lenh_id, nhom: row.nhom,
      bang_chung_ai: leaves.map((leaf, index) => ({
        tieu_chi_id: leaf.tieu_chi!.tieu_chi_id,
        nhan_dinh: index === 0 ? 'co_bang_chung' : 'khong_thay',
        ban_ghi_id: index === 0 ? 'DB-DEMO02-BHYT-AI' : null,
        loai_ban_ghi: index === 0 ? 'dien_bien' : null,
        trich_doan: index === 0 ? 'Nội dung diễn biến giả lập để dược sĩ kiểm chứng tiêu chí mẫu.' : null,
        nhan: index === 0 ? 'AI tìm thấy, chờ dược sĩ xác nhận' : 'AI không thấy trong văn bản tự do',
      })),
    }] : [],
    so_lan_goi_llm: status === 'xong' ? 1 : 0,
    canh_bao: enabled ? [] : ['AI tìm bằng chứng chưa bật cho ca demo này.'],
    mo_hinh: enabled ? 'gia-lap' : null,
    thoi_gian_ms: status === 'xong' ? delayMs : null,
  }
}

/** Dựng kết quả tra cứu BHYT giả lập cho chế độ demo; trả null nếu hoạt chất không có trong MOCK_DRUGS. */
export function buildMockBhytThuoc(hoatChatId: string): TraCuuBHYT | null {
  const normalizedId = BHYT_ID_ALIASES[hoatChatId] ?? hoatChatId
  const drug = MOCK_DRUGS.find((item) => item.hoat_chat_id === normalizedId)
  const entry = MOCK_BHYT_BY_ID[normalizedId]

  if (!drug && !entry) {
    return null
  }

  const donChat = entry?.don_chat ?? []
  const phoiHop = entry?.phoi_hop ?? []
  const thuocDanhMuc = donChat.length > 0 || phoiHop.length > 0

  return {
    hoat_chat_id: normalizedId,
    ten_hien_thi: entry?.ten_hien_thi ?? drug?.ten_viet ?? drug?.ten_inn ?? normalizedId,
    van_ban: MOCK_VAN_BAN_BHYT,
    thuoc_danh_muc: thuocDanhMuc,
    so_dong_chua_anh_xa: 0,
    don_chat: donChat,
    phoi_hop: phoiHop,
    quy_dinh_chung: MOCK_QUY_DINH_CHUNG_BHYT,
    ghi_chu_ty_le: MOCK_GHI_CHU_TY_LE,
    mien_tru: MOCK_MIEN_TRU_BHYT,
  }
}
