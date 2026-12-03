import { expect, it } from 'vitest'
import { drugTypeLabel } from '../sourceLabels'

it('hiển thị loại thuốc bằng tiếng Việt', () => {
  expect(drugTypeLabel('thuoc')).toBe('Thuốc')
  expect(drugTypeLabel('hoat_chat')).toBe('Hoạt chất')
  expect(drugTypeLabel('khac')).toBe('khac')
})
