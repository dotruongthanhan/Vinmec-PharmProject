const SOURCE_LABELS: Record<string, string> = {
  'tri_thuc.tra_cuu_hoat_chat': 'Kho tra cứu hoạt chất (DDInter, RxNav, nhãn FDA)',
  'tri_thuc.tra_cuu_thuoc': 'Kho tra cứu thuốc',
}

/** Thay tên lược đồ và bảng nội bộ bằng nhãn dùng cho người đọc. */
export function sourceLabel(text: string): string {
  return text.replace(/\btri_thuc\.[a-z0-9_]+\b/gi, (name) =>
    SOURCE_LABELS[name.toLowerCase()] ?? 'Kho dữ liệu tra cứu',
  )
}

/** Đổi loại bản ghi sang nhãn dễ đọc. */
export function drugTypeLabel(value: string): string {
  return ({ thuoc: 'Thuốc', hoat_chat: 'Hoạt chất', biet_duoc: 'Biệt dược', che_pham: 'Chế phẩm' } as Record<string, string>)[value] ?? value
}
