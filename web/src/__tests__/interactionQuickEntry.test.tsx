import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ReactElement } from 'react'
import type { KetQuaGoiYThuoc } from '../api/types'
import { DrugNameCombobox } from '../features/lookup/DrugNameCombobox'

const hooks = vi.hoisted(() => {
  type Slot = { value?: unknown; deps?: unknown[]; cleanup?: () => void }
  const slots: Slot[] = []
  let cursor = 0
  const effects: (() => void)[] = []
  const slot = () => slots[cursor++] ?? (slots[cursor - 1] = {})
  return {
    useId: () => 'test',
    useState: (initial: unknown) => {
      const cell = slot()
      if (!('value' in cell)) cell.value = typeof initial === 'function' ? initial() : initial
      return [cell.value, (next: unknown) => {
        cell.value = typeof next === 'function' ? next(cell.value) : next
      }]
    },
    useRef: (initial: unknown) => {
      const cell = slot()
      return cell.value ?? (cell.value = { current: initial })
    },
    useEffect: (effect: () => (() => void) | void, deps?: unknown[]) => {
      const cell = slot()
      if (!cell.deps || !deps || deps.some((v, i) => !Object.is(v, cell.deps?.[i]))) {
        cell.deps = deps
        effects.push(() => { cell.cleanup?.(); cell.cleanup = effect() || undefined })
      }
    },
    render: <T,>(fn: () => T) => {
      cursor = 0
      const result = fn()
      effects.splice(0).forEach((effect) => effect())
      return result
    },
    reset: () => { slots.forEach((cell) => cell.cleanup?.()); slots.length = 0; cursor = 0 },
  }
})

vi.mock('react', async (original) => ({ ...(await original<typeof import('react')>()), ...hooks }))

afterEach(() => { hooks.reset(); vi.useRealTimers() })

describe('nhập nhanh thuốc', () => {
  it('chọn gợi ý đang được điều hướng bằng bàn phím thay vì chữ đang gõ', () => {
    const suggestion = {
      nhan: 'Warfarin', loai: 'hoat_chat' as const, hoat_chat_ids: ['warfarin'],
      ten_hoat_chat: ['warfarin'], gia_tri_gui: 'warfarin', khop: 'gan_dung' as const,
    }
    const selected = vi.fn()
    const freeText = vi.fn()
    const render = () => hooks.render(() => DrugNameCombobox({
      value: 'warf', onValueChange: vi.fn(), onSelect: selected,
      onEnterFreeText: freeText, commitTextOnEnter: true,
      initialResult: { ket_qua: [suggestion], goi_y_sua: null },
    }))
    const input = () => (render().props as { children: ReactElement[] }).children[1] as ReactElement<{
      onKeyDown: (event: unknown) => void
    }>
    input().props.onKeyDown({ key: 'ArrowDown', preventDefault() {} })
    input().props.onKeyDown({ key: 'Enter', preventDefault() {} })
    expect(selected).toHaveBeenCalledWith(suggestion)
    expect(freeText).not.toHaveBeenCalled()
  })

  it('chốt chữ đang gõ khi danh sách mở nhưng chưa chọn gợi ý', () => {
    const freeText = vi.fn()
    const selected = vi.fn()
    const tree = hooks.render(() => DrugNameCombobox({
      value: 'warf', onValueChange: vi.fn(), onSelect: selected,
      onEnterFreeText: freeText, commitTextOnEnter: true,
      initialResult: { ket_qua: [{ nhan: 'Warfarin', loai: 'hoat_chat', hoat_chat_ids: [],
        ten_hoat_chat: [], gia_tri_gui: 'warfarin', khop: 'gan_dung' }], goi_y_sua: null },
    }))
    const input = (tree.props as { children: ReactElement[] }).children[1] as ReactElement<{
      onKeyDown: (event: unknown) => void
    }>
    input.props.onKeyDown({ key: 'Enter', preventDefault() {} })
    expect(freeText).toHaveBeenCalledOnce()
    expect(selected).not.toHaveBeenCalled()
  })

  it('Enter chốt từng tên và kết quả gợi ý đến muộn không chọn lại', async () => {
    vi.useFakeTimers()
    let resolve: (result: KetQuaGoiYThuoc) => void = () => {}
    const fetchSuggest = vi.fn(() => new Promise<KetQuaGoiYThuoc>((done) => { resolve = done }))
    const selected = vi.fn()
    const chips: string[] = []
    let draft = ''
    const render = () => hooks.render(() => DrugNameCombobox({
      value: draft, onValueChange: (value) => { draft = value }, onSelect: selected,
      onEnterFreeText: () => { chips.push(draft); draft = '' }, commitTextOnEnter: true, fetchSuggest,
    }))
    const input = () => (render().props as { children: ReactElement[] }).children[1] as ReactElement<{
      onChange: (event: unknown) => void; onKeyDown: (event: unknown) => void
    }>
    input().props.onChange({ target: { value: 'warfarin' } })
    input()
    await vi.advanceTimersByTimeAsync(150)
    input().props.onKeyDown({ key: 'Enter', preventDefault() {} })
    expect(draft).toBe('')
    input().props.onChange({ target: { value: 'fluconazol' } })
    input().props.onKeyDown({ key: 'Enter', preventDefault() {} })
    resolve({ ket_qua: [], goi_y_sua: null } as KetQuaGoiYThuoc)
    await Promise.resolve()
    expect(chips).toEqual(['warfarin', 'fluconazol'])
    expect(draft).toBe('')
    expect(selected).not.toHaveBeenCalled()
  })
})
