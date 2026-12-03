import { Children, isValidElement } from 'react'
import type { ReactElement, ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from '@/api/index'
import { ApiError } from '@/api/client'
import { buildMockBhytThuoc, MOCK_VAN_BAN_BHYT } from '@/api/mockBhyt'
import { BhytSection, BhytSectionView } from '@/features/lookup/BhytSection'
import { DrugNameCombobox } from '@/features/lookup/DrugNameCombobox'
import type { DrugNameComboboxProps } from '@/features/lookup/DrugNameCombobox'
import BhytLookupPage, { BhytLookupHeader } from '../BhytLookupPage'
import { BhytLookupRoute } from '../BhytLookupRoute'
import { useCaseBhyt } from '../useCaseBhyt'
import { buildMockCaseBhyt, addMockBhytLines } from '@/api/mockBhyt'
import { MOCK_CASE_DETAILS } from '@/api/mockData'

const hooks = vi.hoisted(() => {
  type Slot = { value?: unknown; deps?: unknown[]; cleanup?: () => void }
  let slots: Slot[] = [], cursor = 0
  let effects: (() => void)[] = []
  const slot = () => slots[cursor++] ?? (slots[cursor - 1] = {})
  return {
    useState(initial: unknown) {
      const cell = slot()
      if (!('value' in cell)) cell.value = typeof initial === 'function' ? initial() : initial
      return [cell.value, (next: unknown) => { cell.value = typeof next === 'function' ? next(cell.value) : next }]
    },
    useCallback(fn: unknown) { return fn },
    useEffect(fn: () => void | (() => void), deps: unknown[]) {
      const cell = slot()
      if (!cell.deps || deps.some((value, i) => !Object.is(value, cell.deps![i]))) {
        cell.deps = deps
        effects.push(() => { cell.cleanup?.(); cell.cleanup = fn() || undefined })
      }
    },
    useId: () => 'bhyt-test-heading',
    run<T,>(fn: () => T): T {
      cursor = 0
      const result = fn()
      for (const effect of effects.splice(0)) effect()
      return result
    },
    reset() { for (const cell of slots) cell.cleanup?.(); slots = []; effects = []; cursor = 0 },
  }
})
const nav = vi.hoisted(() => ({ id: '', navigate: vi.fn() }))
const auth = vi.hoisted(() => ({ isAuthenticated: true, isDemoMode: false, isLoading: false, session: null, vaiTro: null, signOutReason: null }))
vi.mock('react', async (original) => ({ ...await original<typeof import('react')>(), ...hooks }))
vi.mock('react-router-dom', async (original) => ({
  ...await original<typeof import('react-router-dom')>(), useParams: () => ({ hoat_chat_id: nav.id }),
  useNavigate: () => nav.navigate, useLocation: () => ({ pathname: '/app/bhyt', search: '' }),
}))
vi.mock('@/features/auth/useAuth', () => ({ useAuth: () => auth }))

type Element = ReactElement<{ children?: ReactNode; [key: string]: unknown }>
function elements(node: ReactNode): Element[] {
  return Children.toArray(node).flatMap((item) => isValidElement(item) ? [item as Element, ...elements((item as Element).props.children)] : [])
}
async function settle() { for (let i = 0; i < 12; i++) await Promise.resolve() }
afterEach(() => { hooks.reset(); apiClient.abortAll?.(); vi.restoreAllMocks(); nav.id = ''; nav.navigate.mockReset(); auth.isAuthenticated = true; auth.isDemoMode = false; auth.isLoading = false })

describe('trang tra cứu BHYT', () => {
  it('rỗng → chọn hoạt chất → điều hướng và dùng lại nguyên BhytSection', async () => {
    const legal = vi.spyOn(apiClient, 'getBhytVanBan').mockResolvedValue({ dang_dung: MOCK_VAN_BAN_BHYT, khac: [] })
    const tree = hooks.run(() => BhytLookupPage())
    expect(legal).toHaveBeenCalledTimes(1)
    expect(elements(tree).some((item) => item.props.title === 'Chọn thuốc để tra cứu BHYT')).toBe(true)
    const combo = elements(tree).find((item) => item.type === DrugNameCombobox)! as unknown as ReactElement<DrugNameComboboxProps>
    combo.props.onSelect({ nhan: 'Albumin', loai: 'hoat_chat', hoat_chat_ids: ['albumin_human_usp'], ten_hoat_chat: ['Albumin'], gia_tri_gui: 'Albumin', khop: 'chinh_xac' })
    expect(nav.navigate).toHaveBeenCalledWith('/app/bhyt/albumin_human_usp')
    nav.id = 'albumin_human_usp'
    await settle()
    const next = hooks.run(() => BhytLookupPage())
    const section = elements(next).find((item) => item.type === BhytSection)
    expect(section?.props.hoatChatId).toBe('albumin_human_usp')
    expect(section?.props.notFoundTitle).toBe('Không tìm thấy hoạt chất')
    expect(elements(next).some((item) => item.props.breadcrumbLabel === 'Tra cứu BHYT' && item.props.section === 'bhyt')).toBe(true)
  })

  it('đầu trang có căn cứ từ API, tên cơ sở đúng và miễn trừ', () => {
    const html = renderToStaticMarkup(<BhytLookupHeader data={{ dang_dung: MOCK_VAN_BAN_BHYT, khac: [] }} loading={false} error={null} onRetry={() => {}} />)
    expect(html).toContain(MOCK_VAN_BAN_BHYT.so_hieu)
    expect(html).toContain('Bệnh viện X giả lập hạng I')
    expect(html).toContain('không thay giám định của BHXH')
    expect(html).toContain('chưa tính mức hưởng của thẻ')
  })

  it('503 của văn bản là thông báo trung tính, lỗi khác có thể thử lại', async () => {
    vi.spyOn(apiClient, 'getBhytVanBan').mockRejectedValue(new ApiError('bhyt_chua_nap', 'Chưa nạp', 503))
    hooks.run(() => BhytLookupPage())
    await settle()
    const tree = hooks.run(() => BhytLookupPage())
    const header = elements(tree).find((item) => item.type === BhytLookupHeader)!
    const html = renderToStaticMarkup(header)
    expect(html).toContain('Chưa có dữ liệu BHYT')
    expect(html).not.toContain('text-danger-fg')
    expect(renderToStaticMarkup(<BhytLookupHeader data={null} loading={false} error="Lỗi giả lập" onRetry={() => {}} />)).toContain('Không tải được văn bản BHYT')
  })

  it.each([
    { status: 404, ma: 'khong_tim_thay', text: 'Không tìm thấy hoạt chất' },
    { status: 503, ma: 'bhyt_chua_nap', text: 'Chưa có dữ liệu BHYT' },
    { status: 500, ma: 'loi_he_thong', text: 'Không tải được thông tin BHYT' },
  ])('BhytSection trên trang xử lý lỗi $status', async ({ status, ma, text }) => {
    const client = { getBhytThuoc: vi.fn().mockRejectedValue(new ApiError(ma, 'Lỗi giả lập', status)) }
    const props = { hoatChatId: 'khong_co', client, notFoundTitle: 'Không tìm thấy hoạt chất' }
    const pending = hooks.run(() => BhytSection(props))!
    expect(pending.props.loading).toBe(true)
    await settle()
    const loaded = hooks.run(() => BhytSection(props))!
    const html = renderToStaticMarkup(loaded)
    expect(html).toContain(text)
    if (status === 503) expect(html).not.toContain('text-danger-fg')
  })

  it('đổi hoạt chất huỷ tải cũ, không hiện kết quả cũ', async () => {
    const albumin = buildMockBhytThuoc('albumin')!
    const client = { getBhytThuoc: vi.fn().mockResolvedValue(albumin) }
    hooks.run(() => BhytSection({ hoatChatId: 'albumin', client }))
    await settle()
    expect(hooks.run(() => BhytSection({ hoatChatId: 'albumin', client }))!.props.data).toBe(albumin)
    client.getBhytThuoc.mockImplementation(() => new Promise(() => {}))
    const next = hooks.run(() => BhytSection({ hoatChatId: 'meropenem', client }))!
    expect(next.props.data).toBeNull()
    expect(next.props.loading).toBe(true)
    expect(client.getBhytThuoc.mock.calls[0][1].signal.aborted).toBe(true)
  })

  it('404 của trang thuốc giữ hành vi lỗi cũ khi không truyền tùy chọn', () => {
    const html = renderToStaticMarkup(<BhytSectionView data={null} loading={false} error="Lỗi giả lập" status={404} />)
    expect(html).toContain('Không tải được thông tin BHYT')
    expect(html).not.toContain('Không tìm thấy hoạt chất')
  })

  it('người đã đăng nhập vào được trang tra cứu mà không lọc vai trò', () => {
    expect(BhytLookupRoute().type).not.toBeNull()
    auth.isAuthenticated = false
    expect(BhytLookupRoute().props.to).toBe('/dang-nhap')
    auth.isDemoMode = true
    expect(BhytLookupRoute().props.to).toBeUndefined()
  })
})

describe('vòng đời BHYT theo ca', () => {
  it('bỏ kết quả đến muộn của ca trước và dùng lại kết quả khi quay lại', async () => {
    const first = buildMockCaseBhyt(addMockBhytLines(structuredClone(MOCK_CASE_DETAILS['DEMO-02'])))
    const second = { ...first, ca_id: 'DEMO-01' }
    let finishFirst!: (value: typeof first) => void
    let finishSecond!: (value: typeof second) => void
    const spy = vi.spyOn(apiClient, 'getCaseBhyt').mockImplementation((id) => new Promise((resolve) => {
      if (id === first.ca_id) finishFirst = resolve
      else finishSecond = resolve
    }))
    expect(hooks.run(() => useCaseBhyt(first.ca_id)).loading).toBe(true)
    expect(hooks.run(() => useCaseBhyt(second.ca_id)).data).toBeNull()
    finishFirst(first)
    await settle()
    expect(hooks.run(() => useCaseBhyt(second.ca_id)).data).toBeNull()
    finishSecond(second)
    await settle()
    expect(hooks.run(() => useCaseBhyt(second.ca_id)).data?.ca_id).toBe(second.ca_id)
    expect(hooks.run(() => useCaseBhyt(first.ca_id)).data).toBeNull()
    await settle()
    expect(hooks.run(() => useCaseBhyt(first.ca_id)).data?.ca_id).toBe(first.ca_id)
    expect(spy).toHaveBeenCalledTimes(2)
  })
})
