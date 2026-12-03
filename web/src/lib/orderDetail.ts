import type { ChiTietCa, DienBienTomTat, NhanDinh } from '../api/types.ts'
import type { DetailTabId } from './uiTypes.ts'

export type SixFactorStatus = 'co_van_de' | 'dat' | 'thieu_du_lieu' | 'chua_co_luat'
export type FactorIndex = 1 | 2 | 3 | 4 | 5 | 6 | 7
export type ReviewSectionId = 'tong_quan' | FactorIndex

export interface SixFactorItem {
  index: 1 | 2 | 3 | 4 | 5 | 6 | 7
  title: string
  status: SixFactorStatus
  statusLabel: string
  firstFindingId: string | null
  inPassedOnly: boolean
}

/** Bảy yếu tố thẩm định theo đúng đánh số của backend (tên biến giữ "six" để không đổi chỗ gọi). */
export const SIX_FACTOR_DEFINITIONS: readonly {
  index: 1 | 2 | 3 | 4 | 5 | 6 | 7
  title: string
}[] = [
  { index: 1, title: 'Dị ứng, quá mẫn' },
  { index: 2, title: 'Trùng lặp thuốc' },
  { index: 3, title: 'Chỉ định, liều, đường dùng' },
  { index: 4, title: 'Tương tác thuốc' },
  { index: 5, title: 'Độc tính' },
  { index: 6, title: 'Cơ địa và xét nghiệm' },
  { index: 7, title: 'Lịch dùng và yếu tố khác' },
]

export const SIX_FACTOR_STATUS_LABELS: Record<SixFactorStatus, string> = {
  co_van_de: 'Có vấn đề',
  dat: 'Đạt',
  thieu_du_lieu: 'Thiếu dữ liệu',
  chua_co_luat: 'Chưa có luật',
}

function matchesFactorIndex(yeuToText: string, index: number): boolean {
  const trimmed = yeuToText.trim()
  return trimmed.startsWith(`${index}.`) || trimmed.startsWith(`${index} ·`)
}

/** Bỏ số thứ tự đầu dòng ("1. ", "4 · ") để chỉ hiển thị tên quy tắc của nhận định. */
export function stripFactorNumber(yeuTo: string): string {
  return yeuTo.trim().replace(/^\d+\s*[.·]\s*/, '')
}

/** Thứ tự ưu tiên mức độ của nhận định: Nghiêm trọng -> Cần xem -> Ngoài HDSD -> Không đủ dữ liệu -> Đạt. */
export function findingSeverityRank(item: Pick<NhanDinh, 'ket_luan_ma' | 'muc_do_ma'>): number {
  if (item.ket_luan_ma === 'can_xem' && item.muc_do_ma === 'nghiem_trong') {
    return 0
  }
  if (item.ket_luan_ma === 'can_xem') {
    return 1
  }
  if (item.ket_luan_ma === 'ngoai_hdsd') {
    return 2
  }
  if (item.ket_luan_ma === 'khong_du_du_lieu') {
    return 3
  }
  if (item.ket_luan_ma === 'dat') {
    return 4
  }
  return 5
}

/** Sắp xếp ổn định danh sách nhận định theo mức độ ưu tiên (không xếp theo số 1..7). */
export function sortFindingsBySeverity<T extends Pick<NhanDinh, 'ket_luan_ma' | 'muc_do_ma'>>(
  items: readonly T[],
): T[] {
  return items
    .map((item, idx) => ({ item, idx, rank: findingSeverityRank(item) }))
    .sort((a, b) => (a.rank !== b.rank ? a.rank - b.rank : a.idx - b.idx))
    .map((entry) => entry.item)
}

/** Trích chỉ số yếu tố (1..7) từ nhãn yếu tố; không khớp trả null. */
export function factorIndexOf(yeuTo: string): FactorIndex | null {
  for (const def of SIX_FACTOR_DEFINITIONS) {
    if (matchesFactorIndex(yeuTo, def.index)) {
      return def.index
    }
  }
  return null
}

/** Đếm số nhận định cần chú ý theo từng yếu tố (1..7). */
export function countAttentionByFactor(
  canChuY: readonly NhanDinh[],
): Record<FactorIndex, number> {
  const counts: Record<FactorIndex, number> = {
    1: 0,
    2: 0,
    3: 0,
    4: 0,
    5: 0,
    6: 0,
    7: 0,
  }
  for (const item of canChuY) {
    const idx = factorIndexOf(item.yeu_to)
    if (idx !== null) {
      counts[idx] += 1
    }
  }
  return counts
}

/** Xác định yếu tố (1..7) có ít nhất một nhận định mức Nghiêm trọng. */
export function hasSevereByFactor(
  canChuY: readonly NhanDinh[],
): Record<FactorIndex, boolean> {
  const severe: Record<FactorIndex, boolean> = {
    1: false,
    2: false,
    3: false,
    4: false,
    5: false,
    6: false,
    7: false,
  }
  for (const item of canChuY) {
    if (item.muc_do_ma !== 'nghiem_trong') {
      continue
    }
    const idx = factorIndexOf(item.yeu_to)
    if (idx !== null) {
      severe[idx] = true
    }
  }
  return severe
}

const VALID_DETAIL_TABS: ReadonlySet<string> = new Set<DetailTabId>([
  'ho_so_benh_an',
  'y_lenh',
  'tuong_tac',
  'xet_nghiem',
  'vi_sinh',
  'dien_bien',
  'tham_dinh',
])

/** Đọc tham số URL ?tab=, vắng hoặc sai giá trị mặc định về 'y_lenh'; tương thích tab cũ 'phieu_dieu_tri'. */
export function parseDetailTabParam(raw: string | null): DetailTabId {
  if (raw === 'phieu_dieu_tri') {
    return 'dien_bien'
  }
  return raw && VALID_DETAIL_TABS.has(raw) ? (raw as DetailTabId) : 'y_lenh'
}

/** Đọc tham số URL ?yt=: chỉ nhận 'tong_quan' hoặc '1'..'7', vắng hoặc sai về 'tong_quan'. */
export function parseReviewFactorParam(raw: string | null): ReviewSectionId {
  if (raw === null || raw === '' || raw === 'tong_quan') {
    return 'tong_quan'
  }
  if (/^[1-7]$/.test(raw)) {
    return Number(raw) as FactorIndex
  }
  return 'tong_quan'
}

/** Cập nhật tham số ?yt= trong URLSearchParams, xoá yt khi về Tổng quan và giữ tham số khác. */
export function updateReviewFactorParams(
  previous: URLSearchParams,
  target: ReviewSectionId,
): URLSearchParams {
  const next = new URLSearchParams(previous)
  if (target === 'tong_quan') {
    next.delete('yt')
  } else {
    next.set('yt', String(target))
  }
  return next
}

/**
 * Quyết định trạng thái của sáu yếu tố thẩm định:
 * - Yếu tố có nhận định cần xem / ngoài HDSD → `co_van_de`
 * - Yếu tố có nhận định không đủ dữ liệu → `thieu_du_lieu`
 * - Yếu tố nằm trong danh sách chưa kiểm hoặc không có luật chạy → `chua_co_luat` (không bao giờ ra `dat`)
 * - Yếu tố đã chạy luật và tất cả đạt → `dat`
 */
export function computeSixFactorsStatus(
  nhanDinh: Pick<ChiTietCa['nhan_dinh'], 'can_chu_y' | 'dat' | 'yeu_to_chua_kiem'>,
): SixFactorItem[] {
  return SIX_FACTOR_DEFINITIONS.map((def) => {
    const attention = nhanDinh.can_chu_y.filter((item) => matchesFactorIndex(item.yeu_to, def.index))
    const passed = nhanDinh.dat.filter((item) => matchesFactorIndex(item.yeu_to, def.index))
    const isMarkedUntested = nhanDinh.yeu_to_chua_kiem.some((label) =>
      matchesFactorIndex(label, def.index),
    )

    let status: SixFactorStatus = 'chua_co_luat'
    let firstFindingId: string | null = null
    let inPassedOnly = false

    const problemFinding = attention.find(
      (item) => item.ket_luan_ma === 'can_xem' || item.ket_luan_ma === 'ngoai_hdsd',
    )
    const missingFinding = attention.find((item) => item.ket_luan_ma === 'khong_du_du_lieu')

    if (problemFinding) {
      status = 'co_van_de'
      firstFindingId = problemFinding.nhan_dinh_id
    } else if (missingFinding) {
      status = 'thieu_du_lieu'
      firstFindingId = missingFinding.nhan_dinh_id
    } else if (isMarkedUntested) {
      status = 'chua_co_luat'
    } else if (passed.length > 0) {
      status = 'dat'
      firstFindingId = passed[0].nhan_dinh_id
      inPassedOnly = true
    } else {
      status = 'chua_co_luat'
    }

    return {
      index: def.index,
      title: def.title,
      status,
      statusLabel: SIX_FACTOR_STATUS_LABELS[status],
      firstFindingId,
      inPassedOnly,
    }
  })
}

/** Lọc danh sách nhận định theo tên thuốc được bấm ở bảng Y lệnh; không chọn thuốc thì giữ nguyên toàn bộ. */
export function filterFindingsByDrug(
  findings: readonly NhanDinh[],
  selectedDrug: string | null,
): NhanDinh[] {
  if (!selectedDrug) {
    return [...findings]
  }
  const needle = selectedDrug.trim().toLowerCase()
  if (!needle) {
    return [...findings]
  }
  return findings.filter((item) => item.thuoc.toLowerCase().includes(needle))
}

/** Bỏ câu "Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức" khi thẻ đã có trích dẫn nguồn thật. */
export function stripPendingSourceNote(
  ghiChu: string | null,
  hasCitations: boolean,
): string | null {
  if (!ghiChu) {
    return null
  }
  if (!hasCitations) {
    return ghiChu
  }
  const cleaned = ghiChu
    .replace(/Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức\.?/gi, '')
    .replace(/\s+/g, ' ')
    .trim()
  return cleaned || null
}

/** Rút gọn tên thuốc từ chuỗi đầy đủ để gợi ý câu hỏi ngắn gọn. */
export function extractShortDrugName(thuoc: string): string {
  const firstSegment = thuoc.split('–')[0]?.split('·')[0]?.trim() ?? ''
  return firstSegment || thuoc.trim()
}

/** Chuẩn hoá chuỗi nhãn hồ sơ để nhận diện phiếu điều trị một cách nhất quán. */
export function isTreatmentSheetNote(note: Pick<DienBienTomTat, 'loai_nhan'>): boolean {
  const normalized = note.loai_nhan
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/gi, 'd')
    .trim()
    .toLowerCase()
  return normalized.includes('phieu dieu tri')
}

/** Lọc riêng các bản ghi phiếu điều trị từ danh sách diễn biến của ca bệnh. */
export function filterTreatmentSheetNotes(
  notes: readonly DienBienTomTat[],
): DienBienTomTat[] {
  return notes.filter((note) => isTreatmentSheetNote(note))
}
