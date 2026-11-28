import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { TooltipProvider } from '../components/ui/tooltip'
import { WorkspacePage } from '../app/WorkspacePage'

vi.mock('../features/auth/useAuth', () => ({
  useAuth: () => ({ userEmail: null, isDemoMode: true, vaiTro: null, signOut: vi.fn() }),
}))

describe('nhãn tìm kiếm hồ sơ', () => {
  it('phân biệt nhãn ô tìm kiếm trên thanh công cụ và danh sách', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter><TooltipProvider><WorkspacePage /></TooltipProvider></MemoryRouter>,
    )
    const toolbar = html.match(/<div class="toolbar-search\b[\s\S]*?<input\b[^>]*>/)?.[0] ?? ''
    const list = html.match(/<div class="list-search\b[\s\S]*?<input\b[^>]*>/)?.[0] ?? ''
    expect(toolbar).toContain('aria-label="Tìm kiếm y lệnh"')
    expect(list).toContain('aria-label="Tìm kiếm hồ sơ"')
    expect(html).not.toContain('trên điện thoại')
  })
})
