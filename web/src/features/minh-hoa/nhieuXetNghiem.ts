/** Hàm thuần tách bộ dữ liệu nhiều chỉ số xét nghiệm thành từng chuỗi riêng biệt. */

import type { BoDuLieu, DacTaMinhHoa, LoaiDau } from './nguPhap'

export interface DiemXetNghiem {
  thoiDiem: string
  thoiDiemMs: number
  giaTri: number
  ngoaiNguong: boolean | null
}

export interface ChuoiXetNghiem {
  khoa: string
  ma: string
  ten: string
  donVi: string
  diem: readonly DiemXetNghiem[]
  nguongDuoi: number | null
  nguongTren: number | null
  mau: string
  netDut: boolean
}

export interface MoHinhNhieuXetNghiem {
  tieuDe: string
  chuoi: readonly ChuoiXetNghiem[]
  mien: { tu: number; den: number }
}

const DAU_BIEU_DO = new Set<LoaiDau>(['duong', 'vung', 'cot', 'diem'])
const COT_BAT_BUOC = ['thoi_diem', 'ma_xet_nghiem', 'gia_tri', 'don_vi'] as const
const SO_MAU_CO_DINH = 8

interface DongHopLe {
  thoiDiem: string
  thoiDiemMs: number
  ma: string
  ten: string
  giaTri: number
  donVi: string
  nguongDuoi: number | null
  nguongTren: number | null
  ngoaiNguong: boolean | null
}

function docSoHuuHan(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function timBoDuLieuXetNghiem(
  dacTa: DacTaMinhHoa,
  boDuLieu: readonly BoDuLieu[],
): BoDuLieu | null {
  for (const lop of dacTa.lop) {
    if (!DAU_BIEU_DO.has(lop.dau)) continue
    if (lop.loc && lop.loc.length > 0) continue

    const kenhY = lop.ma_hoa?.y
    if (!kenhY || !('cot' in kenhY) || kenhY.cot !== 'gia_tri') continue

    // Nếu đặc tả có lớp khác trên cùng bộ dữ liệu đã dùng bộ lọc `loc` thì giữ hình cũ
    const coLocCungDs = dacTa.lop.some(
      (other) => other.du_lieu === lop.du_lieu && other.loc && other.loc.length > 0,
    )
    if (coLocCungDs) continue

    const ds = boDuLieu.find((item) => item.ma === lop.du_lieu)
    if (!ds) continue

    const cotSet = new Set(ds.cot.map((c) => c.ten))
    if (COT_BAT_BUOC.every((tenCot) => cotSet.has(tenCot))) {
      return ds
    }
  }
  return null
}

/**
 * Tách bộ dữ liệu xét nghiệm đa chỉ số thành danh sách chuỗi riêng theo `(ma_xet_nghiem, don_vi)`.
 * Trả `null` nếu không đủ điều kiện kích hoạt hoặc chỉ có 1 chỉ số/1 chuỗi hợp lệ.
 */
export function tachNhieuXetNghiem(
  dacTa: DacTaMinhHoa | null | undefined,
  boDuLieu: readonly BoDuLieu[] | null | undefined,
): MoHinhNhieuXetNghiem | null {
  if (!dacTa || !Array.isArray(dacTa.lop) || !Array.isArray(boDuLieu)) {
    return null
  }

  const ds = timBoDuLieuXetNghiem(dacTa, boDuLieu)
  if (!ds) return null

  const nhomTheoKhoa = new Map<string, DongHopLe[]>()
  let minMs = Number.POSITIVE_INFINITY
  let maxMs = Number.NEGATIVE_INFINITY

  for (const row of ds.dong) {
    const thoiDiemRaw = row.thoi_diem
    if (typeof thoiDiemRaw !== 'string' || !thoiDiemRaw.trim()) continue
    const thoiDiemMs = Date.parse(thoiDiemRaw)
    if (!Number.isFinite(thoiDiemMs)) continue

    const giaTri = docSoHuuHan(row.gia_tri)
    if (giaTri === null) continue

    const maRaw = row.ma_xet_nghiem
    if (typeof maRaw !== 'string' || !maRaw.trim()) continue
    const ma = maRaw.trim()

    const donVi = typeof row.don_vi === 'string' ? row.don_vi.trim() : ''
    const tenRaw = row.ten_xet_nghiem
    const ten = typeof tenRaw === 'string' && tenRaw.trim() ? tenRaw.trim() : ma

    const khoa = `${ma}\u0000${donVi}`
    const danhSach = nhomTheoKhoa.get(khoa) ?? []
    danhSach.push({
      thoiDiem: thoiDiemRaw,
      thoiDiemMs,
      ma,
      ten,
      giaTri,
      donVi,
      nguongDuoi: docSoHuuHan(row.nguong_duoi),
      nguongTren: docSoHuuHan(row.nguong_tren),
      ngoaiNguong: typeof row.ngoai_nguong === 'boolean' ? row.ngoai_nguong : null,
    })
    nhomTheoKhoa.set(khoa, danhSach)

    if (thoiDiemMs < minMs) minMs = thoiDiemMs
    if (thoiDiemMs > maxMs) maxMs = thoiDiemMs
  }

  // Cần từ 2 chuỗi riêng biệt trở lên (từ 2 mã khác nhau, hoặc cùng mã nhưng khác đơn vị)
  if (nhomTheoKhoa.size < 2) {
    return null
  }

  const chuoi: ChuoiXetNghiem[] = []
  let idx = 0
  for (const [, rows] of nhomTheoKhoa.entries()) {
    const daSap = [...rows].sort((a, b) => a.thoiDiemMs - b.thoiDiemMs)
    const moiNhat = daSap[daSap.length - 1]
    const tenHienThi =
      daSap.find((r) => r.ten !== r.ma)?.ten ?? moiNhat.ten

    chuoi.push({
      khoa: `${moiNhat.ma}::${moiNhat.donVi}`,
      ma: moiNhat.ma,
      ten: tenHienThi,
      donVi: moiNhat.donVi,
      diem: daSap.map((r) => ({
        thoiDiem: r.thoiDiem,
        thoiDiemMs: r.thoiDiemMs,
        giaTri: r.giaTri,
        ngoaiNguong: r.ngoaiNguong,
      })),
      nguongDuoi: moiNhat.nguongDuoi,
      nguongTren: moiNhat.nguongTren,
      mau: `var(--color-chuoi-${(idx % SO_MAU_CO_DINH) + 1})`,
      netDut: idx >= SO_MAU_CO_DINH,
    })
    idx++
  }

  return {
    tieuDe: `Diễn tiến ${chuoi.length} chỉ số xét nghiệm`,
    chuoi,
    mien: { tu: minMs, den: maxMs },
  }
}
