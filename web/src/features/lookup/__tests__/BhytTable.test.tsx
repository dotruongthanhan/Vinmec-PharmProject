import { Children, isValidElement } from 'react'
import type { ReactElement, ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DongDanhMuc, TraCuuBHYT } from '@/api/types'
import { buildMockBhytThuoc } from '@/api/mockBhyt'
import { BhytSectionView } from '../BhytSection'
import { BhytTable } from '../BhytTable'

// Môi trường node của dự án không có DOM; giữ trạng thái để gọi hành động thật của bảng.
const hooks = vi.hoisted(() => {
  const slots: { value: unknown }[] = []
  let cursor = 0
  const ref: { current: unknown } = { current: null }
  let effect: (() => void | (() => void)) | undefined
  return {
    useState(initial: unknown) {
      const index = cursor++
      const cell = slots[index] ?? (slots[index] = { value: typeof initial === 'function' ? initial() : initial })
      return [cell.value, (next: unknown) => { cell.value = typeof next === 'function' ? next(cell.value) : next }]
    },
    useRef: () => ref,
    useId: () => 'bhyt-table-test',
    useEffect: (fn: () => void | (() => void)) => { effect = fn },
    mount(width: number) { ref.current = { getBoundingClientRect: () => ({ width }) }; return effect?.() },
    run<T,>(fn: () => T): T { cursor = 0; return fn() },
    reset() { slots.length = 0; cursor = 0; ref.current = null; effect = undefined },
  }
})
vi.mock('react', async (original) => ({ ...await original<typeof import('react')>(), ...hooks }))
afterEach(() => { hooks.reset(); vi.unstubAllGlobals() })

type Element = ReactElement<{ children?: ReactNode; [key: string]: unknown }>
function elements(node: ReactNode): Element[] {
  return Children.toArray(node).flatMap((item) => isValidElement(item)
    ? [item as Element, ...elements((item as Element).props.children)] : [])
}

const base = buildMockBhytThuoc('albumin')!
function makeRow(overrides: Partial<DongDanhMuc> = {}): DongDanhMuc {
  return {
    ...base.don_chat[0]!,
    dong_id: 'GIA-LAP:PL1:56:1', stt: 56, ten_hoat_chat_van_ban: 'Paracetamol',
    duong_dung_van_ban: 'Tiêm', nhom_tac_dung: 'Nhóm giả lập',
    thanh_phan: [], thanh_phan_thieu: [], khop_theo_ten: false,
    ty_le_thanh_toan: 100, ty_le_cac_gia_tri: [100], co_ty_le_theo_nhanh: false,
    ghi_chu_nguyen_van: null, ghi_chu_dung_chung: [], tieu_chi: [],
    noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] }, can_hoi_chan: false,
    ...overrides,
  }
}
function payload(rows: DongDanhMuc[], phoiHop: DongDanhMuc[] = []): TraCuuBHYT {
  return { ...base, hoat_chat_id: 'paracetamol', ten_hien_thi: 'Paracetamol', don_chat: rows, phoi_hop: phoiHop }
}
function view(data: TraCuuBHYT, compact = false) {
  return <BhytSectionView data={data} loading={false} error={null} compact={compact} />
}
function tableMarkup(html: string, label: string): string {
  const start = html.indexOf(`aria-label="${label}"`)
  return start < 0 ? '' : html.slice(html.lastIndexOf('<table', start), html.indexOf('</table>', start) + 8)
}
function bodyRows(html: string): string[] {
  return html.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b[\s\S]*?<\/tr>/g) ?? []
}
function cellTexts(row: string): string[] {
  return (row.match(/<td\b[\s\S]*?<\/td>/g) ?? []).map((cell) => cell.replace(/<[^>]+>/g, '').trim())
}
function tableTree(data: TraCuuBHYT, label: string) {
  const section = BhytSectionView({ data, loading: false, error: null, compact: false })
  const group = elements(section).find((item) => item.props.label === label)!
  expect(group, `Bảng ${label}`).toBeDefined()
  return hooks.run(() => (group.type as (props: unknown) => ReactNode)(group.props))
}

describe('bảng tra cứu BHYT', () => {
  it('giữ hai đường dùng khác hạng, ẩn bớt phối hợp và chỉ nhắc chưa duyệt một lần', () => {
    const rows = [makeRow(), makeRow({ dong_id: 'GIA-LAP:PL1:56:2', duong_dung_van_ban: 'Uống, đặt', noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV', 'PK_TRAM'] } })]
    const combinations = Array.from({ length: 14 }, (_, i) => makeRow({ dong_id: `GIA-LAP:PH:${i}`, stt: 100 + i, la_phoi_hop: true, ten_hoat_chat_van_ban: `Phối hợp giả lập ${i}` }))
    const data = payload(rows, combinations)
    const html = renderToStaticMarkup(view(data))
    const single = tableMarkup(html, 'Đơn chất (2)')
    const combo = tableMarkup(html, 'Phối hợp (14)')
    expect(single.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b/g)).toHaveLength(2)
    expect(combo.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b/g)).toHaveLength(5)
    expect(html).toContain('Xem thêm 9 dòng')
    expect(html.match(/Dữ liệu chưa được dược sĩ duyệt/g)).toHaveLength(1)
    expect(html.match(/Tỷ lệ chưa tính mức hưởng của thẻ/g)).toHaveLength(1)
    const singleRows = single.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b[\s\S]*?<\/tr>/g) ?? []
    expect(singleRows[0]).toContain('aria-label="PK, trạm: không dùng"')
    expect(singleRows[1]).toContain('aria-label="PK, trạm: được dùng"')
    expect(single.match(/>Nhóm giả lập<\/p>/g)).toHaveLength(1)
    const tree = tableTree(data, 'Phối hợp (14)')
    const more = elements(tree).find((item) => item.props.children === 'Xem thêm 9 dòng')!
    ;(more.props.onClick as () => void)()
    const expandedTree = tableTree(data, 'Phối hợp (14)')
    const expanded = renderToStaticMarkup(expandedTree)
    expect(bodyRows(expanded)).toHaveLength(14)
    expect(expanded).toContain('aria-expanded="true"')
    ;(elements(expandedTree).find((item) => item.props.children === 'Thu gọn phối hợp')!.props.onClick as () => void)()
    expect(bodyRows(renderToStaticMarkup(tableTree(data, 'Phối hợp (14)')))).toHaveLength(5)
  })

  it('tách phụ lục, STT và nhóm tác dụng thành cột riêng, chỉ hiện nhóm ở đầu chuỗi', () => {
    const html = renderToStaticMarkup(view(payload([
      makeRow(), makeRow({ dong_id: 'GIA-LAP:2', stt: 57 }),
      makeRow({ dong_id: 'GIA-LAP:3', stt: 58, nhom_tac_dung: 'Nhóm khác' }),
      makeRow({ dong_id: 'GIA-LAP:4', stt: 59 }),
    ])))
    expect(html.match(/<th\b/g)).toHaveLength(8)
    for (const heading of ['Phụ lục', 'STT', 'Hoạt chất (tên trong danh mục)', 'Nhóm tác dụng']) {
      expect(html).toContain(`>${heading}</th>`)
    }
    const rows = bodyRows(html)
    expect(cellTexts(rows[0]!).slice(0, 4)).toEqual(['I', '56', 'Paracetamol', 'Nhóm giả lập'])
    expect(cellTexts(rows[1]!)[3]).toBe('')
    expect(cellTexts(rows[2]!)[3]).toBe('Nhóm khác')
    expect(cellTexts(rows[3]!)[3]).toBe('Nhóm giả lập')
    expect(rows[0]).toMatch(/<td[^>]*whitespace-nowrap[^>]*>56<\/td>/)
    expect(rows[0]).toContain('title="Nhóm giả lập"')
    expect(rows[0]).toContain('line-clamp-2')
  })

  it.each([
    { name: 'Paracetamol + chlorpheniramin', ids: ['paracetamol', 'chlorpheniramine'], lookup: 'paracetamol', main: 'Paracetamol', others: ['chlorpheniramin'] },
    { name: ' A + B + C ', ids: ['a', 'b', 'c'], lookup: 'b', main: 'B', others: ['A', 'C'] },
    { name: 'A + B + C', ids: ['a', 'b', 'c'], lookup: 'absent', main: 'A', others: ['B', 'C'] },
    { name: 'A + B + C', ids: ['b'], lookup: 'b', main: 'A', others: ['B', 'C'] },
  ])('tách thành phần theo tên danh mục: $name, tra $lookup', ({ name, ids, lookup, main, others }) => {
    const data = { ...payload([], [makeRow({ ten_hoat_chat_van_ban: name, la_phoi_hop: true,
      thanh_phan: ids.map((id) => ({ hoat_chat_id: id, ten: `Tên ánh xạ ${id}` })),
    })]), hoat_chat_id: lookup }
    const html = renderToStaticMarkup(view(data))
    expect(html.match(/<th\b/g)).toHaveLength(9)
    expect(html).toContain('>Hoạt chất tra</th>')
    expect(html).toContain('>Phối hợp với</th>')
    const row = bodyRows(html)[0]!
    expect(cellTexts(row)[2]).toBe(main)
    const partners = row.match(/<td\b[\s\S]*?<\/td>/g)![3]!
    expect(partners.match(/<div\b/g)).toHaveLength(others.length)
    for (const other of others) expect(partners).toContain(`>${other}</div>`)
    expect(html).not.toContain('Thành phần:')
    if (lookup === 'absent' || ids.length !== 3 && name === 'A + B + C') {
      expect(row).toContain(`title="${name}"`)
    }
  })

  it('chế độ gọn giữ hai cột, có STT và phối hợp với từ tên danh mục', () => {
    const row = makeRow({ stt: 57, duong_dung_van_ban: 'Uống', ten_hoat_chat_van_ban: 'Paracetamol + Chlorpheniramin', la_phoi_hop: true,
      thanh_phan: [{ hoat_chat_id: 'paracetamol', ten: 'paracetamol' }, { hoat_chat_id: 'chlorpheniramine', ten: 'chlorpheniramine' }],
      thanh_phan_thieu: ['thành phần giả lập'],
    })
    const html = renderToStaticMarkup(view(payload([], [row]), true))
    expect(html.match(/<th\b/g)).toHaveLength(2)
    expect(html).toContain('PL I · STT 57 · Uống')
    expect(html).toContain('Phối hợp với: Chlorpheniramin')
    expect(html).toContain('Thành phần chưa ánh xạ: thành phần giả lập')
    expect(html).not.toContain('Thành phần:')
  })

  it('đo khung thật: ẩn nhóm vào ngăn mở trước khi chuyển sang hai cột ở dưới 720px', () => {
    let resize!: (entries: { contentRect: { width: number } }[]) => void
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: typeof resize) { resize = callback }
      observe() {}
      disconnect() {}
    })
    const render = () => hooks.run(() => BhytTable({ rows: [makeRow()], hoatChatId: 'paracetamol', label: 'Đơn chất (1)' }))
    render()
    const cleanup = hooks.mount(1000)
    expect(renderToStaticMarkup(render()).match(/<th\b/g)).toHaveLength(8)
    resize([{ contentRect: { width: 800 } }])
    const middle = render()
    expect(renderToStaticMarkup(middle).match(/<th\b/g)).toHaveLength(7)
    const toggle = elements(middle).find((item) => item.props['aria-expanded'] === false)!
    expect(toggle).toBeDefined()
    ;(toggle.props.onClick as () => void)()
    const expanded = renderToStaticMarkup(render())
    expect(expanded).toContain('Nhóm giả lập')
    expect(expanded).toContain('colSpan="7"')
    resize([{ contentRect: { width: 720 } }])
    expect(renderToStaticMarkup(render()).match(/<th\b/g)).toHaveLength(7)
    resize([{ contentRect: { width: 719 } }])
    expect(renderToStaticMarkup(render()).match(/<th\b/g)).toHaveLength(2)
    resize([{ contentRect: { width: 1000 } }])
    expect(renderToStaticMarkup(render()).match(/<th\b/g)).toHaveLength(8)
    cleanup?.()
  })

  it('gộp đường dùng khi hạng và điều kiện giống nhau, giữ đầu vào nguyên vẹn', () => {
    const first = makeRow({ duong_dung_van_ban: 'Uống' })
    const second = makeRow({ dong_id: 'GIA-LAP:PL1:56:2', duong_dung_van_ban: 'Tiêm', noi_dung_cho_phep: { hang: ['III_IV', 'II', 'DB_I'] } })
    const html = renderToStaticMarkup(view(payload([first, second])))
    expect(html.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b/g)).toHaveLength(1)
    expect(html).toContain('Uống; Tiêm')
    expect(first.duong_dung_van_ban).toBe('Uống')
  })

  it('mở và thu điều kiện bằng nút, giữ nguyên ghi chú, tiêu chí, mã dòng và độ tin cậy', () => {
    const note = '  Ghi chú giả lập nguyên văn\n<script>không thực thi</script>  '
    const row = makeRow({ ghi_chu_nguyen_van: note, ghi_chu_dung_chung: ['Lưu ý dùng chung giả lập'], can_hoi_chan: true,
      tieu_chi: [{ tieu_chi_id: 'GIA-LAP:TC1', loai: 'khac', mo_ta: 'Tiêu chí giả lập', doan_nguyen_van: 'Ghi chú giả lập', tham_so: {}, may_kiem_duoc: false, trang_thai: 'cho_duoc_si_duyet' }] })
    const data = payload([row, makeRow({ dong_id: 'GIA-LAP:PL1:57:1', stt: 57 })])
    const tree = tableTree(data, 'Đơn chất (2)')
    const toggle = elements(tree).find((item) => item.props['aria-expanded'] === false)!
    expect(elements(tree).filter((item) => item.props['aria-expanded'] === false)).toHaveLength(1)
    expect(renderToStaticMarkup(tree)).toContain('>—</td>')
    expect(renderToStaticMarkup(tree)).not.toContain('<blockquote')
    ;(toggle.props.onClick as () => void)()
    const opened = tableTree(data, 'Đơn chất (2)')
    const html = renderToStaticMarkup(opened)
    expect(html).toContain('aria-expanded="true"')
    expect(html).toContain('colSpan="8"')
    expect(html).toContain('  Ghi chú giả lập nguyên văn\n&lt;script&gt;không thực thi&lt;/script&gt;  ')
    expect(html).toContain('Tiêu chí giả lập')
    expect(html).toContain('Lưu ý dùng chung giả lập')
    expect(html).toContain('GIA-LAP:PL1:56:1')
    expect(html).toContain('Độ tin cậy trích')
    expect(html).not.toContain('<script>')
    ;(elements(opened).find((item) => item.props['aria-expanded'] === true)!.props.onClick as () => void)()
    expect(renderToStaticMarkup(tableTree(data, 'Đơn chất (2)'))).not.toContain('<blockquote')
  })

  it('khung gọn có hai cột và dòng phụ STT cùng đường dùng', () => {
    const html = renderToStaticMarkup(view(payload([makeRow()]), true))
    expect(html.match(/<th\b/g)).toHaveLength(2)
    expect(html).toContain('PL I · STT 56 · Tiêm')
    expect(html).toContain('100%')
    expect(html).toContain('aria-label="Hạng II: được dùng"')
  })

  it('không gộp các dòng khác tiêu chí, ghi chú dùng chung hoặc cần hội chẩn', () => {
    const row = makeRow()
    const html = renderToStaticMarkup(view(payload([row,
      makeRow({ dong_id: 'GIA-LAP:2', ghi_chu_dung_chung: ['Lưu ý giả lập'] }),
      makeRow({ dong_id: 'GIA-LAP:3', can_hoi_chan: true }),
      makeRow({ dong_id: 'GIA-LAP:4', tieu_chi: [{ tieu_chi_id: 'GIA-LAP:TC2', loai: 'khac', mo_ta: 'Điều kiện khác', doan_nguyen_van: 'Điều kiện khác', tham_so: {}, may_kiem_duoc: false, trang_thai: 'cho_duoc_si_duyet' }] }),
    ])))
    expect(html.match(/<tbody\b[^>]*>[\s\S]*?<\/tbody>/)?.[0].match(/<tr\b/g)).toHaveLength(4)
  })

  it.each([
    { name: 'tiêu chí', changes: { tieu_chi: [{ tieu_chi_id: 'GIA-LAP:TC3', loai: 'khac', mo_ta: 'Tiêu chí riêng', doan_nguyen_van: 'Tiêu chí riêng', tham_so: {}, may_kiem_duoc: false, trang_thai: 'cho_duoc_si_duyet' }] }, text: 'Tiêu chí riêng' },
    { name: 'ghi chú dùng chung', changes: { ghi_chu_dung_chung: ['Ghi chú riêng'] }, text: 'Ghi chú riêng' },
    { name: 'khớp theo tên', changes: { khop_theo_ten: true }, text: 'Khớp theo tên' },
  ])('vẫn mở được dòng chỉ có $name trong khung gọn', ({ changes, text }) => {
    const data = payload([makeRow(changes)])
    const section = BhytSectionView({ data, loading: false, error: null, compact: true })
    const group = elements(section).find((item) => item.props.label === 'Đơn chất (1)')!
    const render = () => hooks.run(() => (group.type as (props: unknown) => ReactNode)(group.props))
    const tree = render()
    const toggle = elements(tree).find((item) => item.props['aria-expanded'] === false)!
    ;(toggle.props.onClick as () => void)()
    const html = renderToStaticMarkup(render())
    expect(html).toContain('colSpan="2"')
    expect(html).toContain(text)
    expect(html).toContain('GIA-LAP:PL1:56:1')
  })
})
