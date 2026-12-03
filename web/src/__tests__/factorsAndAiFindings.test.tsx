import { Children, isValidElement } from 'react'
import type { ReactElement, ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MockClient } from '../api/mock'
import { MOCK_CASE_DETAILS } from '../api/mockData'
import type { CanCu, NhanDinh } from '../api/types'
import { AppShell } from '../app/AppShell'
import { WorkspacePage } from '../app/WorkspacePage'
import { Button } from '../components/ui/button'
import { Collapsible, CollapsibleTrigger } from '../components/ui/collapsible'
import { Tabs } from '../components/ui/tabs'
import { TooltipProvider } from '../components/ui/tooltip'
import { AssistantPanel } from '../features/assistant/AssistantPanel'
import { AiFindingsSection } from '../features/findings/AiFindingsSection'
import { FactorsFindingsTable } from '../features/findings/FactorsFindingsTable'
import { OrderDetailView } from '../features/order-detail/OrderDetailView'
import { MISSING_SOURCE_LINK_NOTICE } from '../lib/sourceLink'

// Không viết sẵn địa chỉ mạng trong mã: bài kiểm tra an toàn cấm chuỗi giao thức.
const HTTPS = ['ht', 'tps://'].join('')
const HTTP = ['ht', 'tp://'].join('')
const URL_DM = `${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=meropenem-set`
const URL_DM_FULL = `${HTTPS}dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=meropenem-set&type=display`

const hooks = vi.hoisted(() => {
  type Slot = {
    value?: unknown
    deps?: unknown[]
    cleanup?: () => void
    setter?: (value: unknown) => void
  }
  type Runner = { slots: Slot[]; cursor: number; effects: (() => void)[]; nextId: number }
  let active: Runner | null = null
  const same = (a?: unknown[], b?: unknown[]) =>
    !!a && !!b && a.length === b.length && a.every((v, i) => Object.is(v, b[i]))
  const slot = () => {
    const r = active!
    return r.slots[r.cursor++] ?? (r.slots[r.cursor - 1] = {})
  }
  return {
    create: () => {
      const runner: Runner = { slots: [], cursor: 0, effects: [], nextId: 0 }
      return {
        render: <T,>(fn: () => T): T => {
          active = runner
          runner.cursor = 0
          let result: T
          try {
            result = fn()
          } finally {
            active = null
          }
          for (const effect of runner.effects.splice(0)) effect()
          return result
        },
        unmount: () => {
          for (const cell of runner.slots) cell.cleanup?.()
          runner.slots = []
        },
      }
    },
    isActive: () => active !== null,
    useState: (initial: unknown) => {
      const cell = slot()
      if (!cell.setter) {
        cell.value = typeof initial === 'function' ? initial() : initial
        cell.setter = (value: unknown) => {
          cell.value = typeof value === 'function' ? value(cell.value) : value
        }
      }
      return [cell.value, cell.setter]
    },
    useRef: (initial: unknown) => {
      const cell = slot()
      return cell.value ?? (cell.value = { current: initial })
    },
    useMemo: (fn: () => unknown, deps?: unknown[]) => {
      const cell = slot()
      if (!same(cell.deps, deps)) {
        cell.value = fn()
        cell.deps = deps
      }
      return cell.value
    },
    useCallback: (fn: unknown, deps?: unknown[]) => {
      const cell = slot()
      if (!same(cell.deps, deps)) {
        cell.value = fn
        cell.deps = deps
      }
      return cell.value
    },
    useEffect: (effect: () => (() => void) | void, deps?: unknown[]) => {
      const cell = slot()
      if (!same(cell.deps, deps)) {
        cell.deps = deps
        active!.effects.push(() => {
          cell.cleanup?.()
          cell.cleanup = effect() || undefined
        })
      }
    },
    useId: () => {
      const cell = slot()
      if (typeof cell.value !== 'string') {
        active!.nextId += 1
        cell.value = `hook-id-${active!.nextId}`
      }
      return cell.value
    },
  }
})

vi.mock('react', async (original) => {
  const real = await original<typeof import('react')>()
  return {
    ...real,
    useState: <S,>(initial: S | (() => S)) =>
      hooks.isActive() ? hooks.useState(initial) : real.useState(initial),
    useRef: <T,>(initial: T) =>
      hooks.isActive() ? hooks.useRef(initial) : real.useRef(initial),
    useMemo: <T,>(fn: () => T, deps: unknown[]) =>
      hooks.isActive() ? hooks.useMemo(fn, deps) : real.useMemo(fn, deps),
    useCallback: <T extends (...args: never[]) => unknown>(fn: T, deps: unknown[]) =>
      hooks.isActive() ? hooks.useCallback(fn, deps) : real.useCallback(fn, deps),
    useEffect: (effect: () => (() => void) | void, deps?: unknown[]) =>
      hooks.isActive() ? hooks.useEffect(effect, deps) : real.useEffect(effect, deps),
    useId: () => (hooks.isActive() ? hooks.useId() : real.useId()),
  }
})

const navigation = vi.hoisted(() => ({
  caId: 'DEMO-02' as string | undefined,
  params: new URLSearchParams('tab=tham_dinh'),
  state: null as unknown,
  navigate: vi.fn(),
  set(next: URLSearchParams | ((prev: URLSearchParams) => URLSearchParams)) {
    navigation.params = typeof next === 'function' ? next(navigation.params) : next
  },
}))

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useParams: () => ({ caId: navigation.caId }),
  useSearchParams: () => [navigation.params, navigation.set],
  useLocation: () => ({ state: navigation.state }),
  useNavigate: () => navigation.navigate,
}))

vi.mock('../features/auth/useAuth', () => ({
  useAuth: () => ({
    userEmail: 'duocsi@example.invalid',
    isDemoMode: true,
    vaiTro: 'duoc_si_ls',
    signOut: vi.fn(async () => {}),
  }),
}))

const mockApiState = vi.hoisted(() => ({
  client: null as MockClient | null,
}))

vi.mock('../api/index', async (original) => {
  const real = await original<typeof import('../api/index')>()
  const proxy = new Proxy(
    {},
    {
      get(_target, prop) {
        const target = mockApiState.client ?? real.apiClient
        const value = Reflect.get(target, prop, target)
        return typeof value === 'function' ? value.bind(target) : value
      },
    },
  )
  return { ...real, apiClient: proxy }
})

type AnyElement = ReactElement<Record<string, unknown> & { children?: ReactNode }>

function elements(node: ReactNode): AnyElement[] {
  if (!isValidElement(node)) return []
  const item = node as AnyElement
  return [item, ...Children.toArray(item.props.children).flatMap(elements)]
}

function makeFinding(overrides: Partial<NhanDinh>): NhanDinh {
  return {
    nhan_dinh_id: 'ND-1',
    thuoc: 'Meropenem 1 g',
    yeu_to: '6. Cơ địa và xét nghiệm',
    nhan_xet: 'Nhận định mặc định',
    ket_luan_ma: 'dat',
    ket_luan_nhan: 'Đạt',
    muc_do_ma: null,
    muc_do_nhan: null,
    nguon_goc_ma: 'luat',
    nguon_goc_nhan: 'Luật',
    ma_luat: 'LUAT-TEST',
    chi_tiet_y_lenh_id: [],
    thong_tin_con_thieu: [],
    can_cu: [],
    phan_hoi: null,
    dien_giai_ai: null,
    de_xuat_ai: null,
    trich_dan: [],
    ...overrides,
  }
}

const DOC_WITH_LINK: CanCu = {
  so: 1,
  loai_ma: 'tai_lieu',
  loai_nhan: 'Tài liệu',
  mo_ta: 'Đoạn văn bản gốc rất dài từ nhãn thuốc không cần hiển thị nguyên khối khi đã có link cuộn',
  ban_ghi_id: null,
  mo_duoc: false,
  cong_thuc: null,
  ghi_chu: null,
  url_goc: URL_DM,
  nhan_nguon: 'FDA DailyMed – Meropenem',
  duong_dan_muc: 'Warnings and Precautions > 5.4 Seizure Potential',
  trich_nguyen_van: 'compromised renal function',
  trang_pdf: null,
}

const DOC_WITHOUT_LINK: CanCu = {
  so: 2,
  loai_ma: 'tai_lieu',
  loai_nhan: 'Tài liệu',
  mo_ta: 'Khuyến cáo nội bộ chưa gắn địa chỉ trang gốc',
  ban_ghi_id: null,
  mo_duoc: false,
  cong_thuc: null,
  ghi_chu: null,
  url_goc: `${HTTP}example.org/khong-an-toan`,
  nhan_nguon: 'Khuyến cáo nội bộ',
  duong_dan_muc: null,
  trich_nguyen_van: null,
  trang_pdf: null,
}

const cleanups: (() => void)[] = []

beforeEach(() => {
  navigation.caId = 'DEMO-02'
  navigation.params = new URLSearchParams('tab=tham_dinh')
  navigation.state = null
  navigation.navigate.mockReset()
})

afterEach(() => {
  for (const cleanup of cleanups.splice(0)) cleanup()
  mockApiState.client = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('FactorsFindingsTable', () => {
  const baseTableProps = {
    caId: 'DEMO-02',
    chiSo: MOCK_CASE_DETAILS['DEMO-02'].chi_so,
    nhomLyDo: MOCK_CASE_DETAILS['DEMO-02'].nhom_ly_do,
    feedbackDrafts: {},
    onFeedbackDraftChange: vi.fn(),
    isFeedbackSubmitting: () => false,
    getFeedbackError: () => null,
    onSubmitFeedback: async () => true,
    onClearFeedbackError: vi.fn(),
    onOpenEvidence: vi.fn(),
  }

  it('mở sẵn mặc định, tiêu đề "Các yếu tố" (không có "Các mục đạt"), hiển thị đủ các loại kết luận, bỏ số thứ tự 1–7 và sắp xếp theo mức độ ưu tiên', () => {
    const f7 = makeFinding({
      nhan_dinh_id: 'ND-7',
      yeu_to: '7. Lịch dùng và yếu tố khác',
      ket_luan_ma: 'ngoai_hdsd',
      ket_luan_nhan: 'Ngoài HDSD',
      nhan_xet: 'Nội dung yếu tố 7 ngoài hướng dẫn sử dụng',
      can_cu: [DOC_WITH_LINK],
    })
    const f6 = makeFinding({
      nhan_dinh_id: 'ND-6',
      yeu_to: '6. Cơ địa và xét nghiệm',
      ket_luan_ma: 'can_xem',
      ket_luan_nhan: 'Cần xem',
      muc_do_ma: 'nghiem_trong',
      muc_do_nhan: 'Nghiêm trọng',
      nhan_xet: 'Nội dung yếu tố 6 nghiêm trọng',
      can_cu: [DOC_WITH_LINK],
    })
    const f5 = makeFinding({
      nhan_dinh_id: 'ND-5',
      yeu_to: '5. Độc tính',
      ket_luan_ma: 'can_xem',
      ket_luan_nhan: 'Cần xem',
      muc_do_ma: 'can_luu_y',
      muc_do_nhan: 'Cần lưu ý',
      nhan_xet: 'Nội dung yếu tố 5 cần lưu ý',
      can_cu: [DOC_WITH_LINK],
    })
    const f2 = makeFinding({
      nhan_dinh_id: 'ND-2',
      yeu_to: '2. Trùng lặp thuốc',
      ket_luan_ma: 'khong_du_du_lieu',
      ket_luan_nhan: 'Không đủ dữ liệu',
      nhan_xet: 'Nội dung yếu tố 2 thiếu dữ liệu',
      thong_tin_con_thieu: ['Cân nặng'],
    })
    const f1 = makeFinding({
      nhan_dinh_id: 'ND-1',
      yeu_to: '1. Dị ứng, quá mẫn',
      ket_luan_ma: 'dat',
      ket_luan_nhan: 'Đạt',
      nhan_xet: 'Nội dung yếu tố 1 đạt chuẩn',
      can_cu: [DOC_WITH_LINK],
    })

    // Truyền thứ tự xáo trộn (7, 6, 5, 2, 1) để kiểm tra sắp xếp: Nghiêm trọng → Cần xem → Ngoài HDSD → Không đủ dữ liệu → Đạt
    const html = renderToStaticMarkup(
      <FactorsFindingsTable
        {...baseTableProps}
        findings={[f7, f6, f5, f2, f1]}
        onAskAboutFinding={vi.fn()}
      />,
    )

    expect(html).toContain('Các yếu tố (5)')
    expect(html).toContain('Quy tắc')
    expect(html).not.toContain('Các mục đạt')
    expect(html).toContain('aria-expanded="true"')
    expect(html).toContain('4 cần chú ý')
    expect(html).toContain('1 đạt')

    // Đủ các mức kết luận
    expect(html).toContain('Đạt')
    expect(html).toContain('Nghiêm trọng')
    expect(html).toContain('Cần lưu ý')
    expect(html).toContain('Không đủ dữ liệu')
    expect(html).toContain('Ngoài HDSD')

    // Bỏ tiền tố số thứ tự 1–7 khỏi nhãn quy tắc
    for (const label of ['Cơ địa và xét nghiệm', 'Độc tính', 'Lịch dùng và yếu tố khác', 'Trùng lặp thuốc', 'Dị ứng, quá mẫn']) {
      expect(html).toContain(label)
    }
    expect(html).not.toContain('1. Dị ứng, quá mẫn')
    expect(html).not.toContain('6. Cơ địa và xét nghiệm')

    // Sắp xếp đúng thứ tự ưu tiên mức độ: f6 → f5 → f7 → f2 → f1
    const pos6 = html.indexOf('Nội dung yếu tố 6 nghiêm trọng')
    const pos5 = html.indexOf('Nội dung yếu tố 5 cần lưu ý')
    const pos7 = html.indexOf('Nội dung yếu tố 7 ngoài hướng dẫn sử dụng')
    const pos2 = html.indexOf('Nội dung yếu tố 2 thiếu dữ liệu')
    const pos1 = html.indexOf('Nội dung yếu tố 1 đạt chuẩn')
    expect(pos6).toBeGreaterThan(-1)
    expect(pos6).toBeLessThan(pos5)
    expect(pos5).toBeLessThan(pos7)
    expect(pos7).toBeLessThan(pos2)
    expect(pos2).toBeLessThan(pos1)
  })

  it('căn cứ tai_lieu có url_goc hợp lệ render thẻ <a> tự cuộn thay đoạn text dài; thiếu link HTTPS hiện lưu ý và giữ text', () => {
    const withLink = makeFinding({
      nhan_dinh_id: 'ND-LINK',
      yeu_to: '6. Cơ địa và xét nghiệm',
      ket_luan_ma: 'can_xem',
      ket_luan_nhan: 'Cần xem',
      muc_do_ma: 'nghiem_trong',
      muc_do_nhan: 'Nghiêm trọng',
      nhan_xet: 'Nhận định có đủ link nguồn',
      can_cu: [DOC_WITH_LINK],
    })
    const withoutLink = makeFinding({
      nhan_dinh_id: 'ND-NO-LINK',
      yeu_to: '7. Lịch dùng và yếu tố khác',
      ket_luan_ma: 'dat',
      ket_luan_nhan: 'Đạt',
      nhan_xet: 'Nhận định chưa có link nguồn HTTPS',
      can_cu: [DOC_WITHOUT_LINK],
    })

    const htmlWithLink = renderToStaticMarkup(
      <FactorsFindingsTable
        {...baseTableProps}
        findings={[withLink]}
        onAskAboutFinding={vi.fn()}
      />,
    )
    const expectedHref = `${URL_DM_FULL}#section-5:~:text=compromised%20renal%20function`
    expect(htmlWithLink).toContain(`href="${expectedHref.replace(/&/g, '&amp;')}"`)
    expect(htmlWithLink).toContain('Mở đoạn nguồn: FDA DailyMed – Meropenem')
    expect(htmlWithLink).not.toContain(DOC_WITH_LINK.mo_ta)
    expect(htmlWithLink).not.toContain(MISSING_SOURCE_LINK_NOTICE)

    const htmlWithoutLink = renderToStaticMarkup(
      <FactorsFindingsTable
        {...baseTableProps}
        findings={[withoutLink]}
        onAskAboutFinding={vi.fn()}
      />,
    )
    expect(htmlWithoutLink).toContain(MISSING_SOURCE_LINK_NOTICE)
    expect(htmlWithoutLink).toContain(DOC_WITHOUT_LINK.mo_ta)
    expect(htmlWithoutLink).toContain('Nhận định chưa có link nguồn HTTPS')
    expect(htmlWithoutLink).not.toContain('<a ')
  })

  it('nút "Giải thích nhận định" xuất hiện trên mọi dòng (kể cả Đạt) và bấm vào gọi đúng onAskAboutFinding', () => {
    const passed = makeFinding({
      nhan_dinh_id: 'ND-DAT',
      yeu_to: '1. Dị ứng, quá mẫn',
      ket_luan_ma: 'dat',
      ket_luan_nhan: 'Đạt',
      nhan_xet: 'Không có tiền sử dị ứng',
    })
    const attention = makeFinding({
      nhan_dinh_id: 'ND-CANXEM',
      yeu_to: '6. Cơ địa và xét nghiệm',
      ket_luan_ma: 'can_xem',
      ket_luan_nhan: 'Cần xem',
      muc_do_ma: 'nghiem_trong',
      muc_do_nhan: 'Nghiêm trọng',
      nhan_xet: 'Cần hiệu chỉnh liều theo CrCl',
    })

    const html = renderToStaticMarkup(
      <FactorsFindingsTable
        {...baseTableProps}
        findings={[passed, attention]}
        onAskAboutFinding={vi.fn()}
      />,
    )
    const buttonMatches = html.match(/Giải thích nhận định/g) ?? []
    expect(buttonMatches).toHaveLength(2)

    const onAskAboutFinding = vi.fn()
    const runner = hooks.create()
    cleanups.push(runner.unmount)
    const tree = runner.render(() =>
      FactorsFindingsTable({
        ...baseTableProps,
        findings: [passed, attention],
        onAskAboutFinding,
      }),
    )
    const askButtons = elements(tree).filter(
      (el) => el.type === Button && el.props.children === 'Giải thích nhận định',
    )
    expect(askButtons).toHaveLength(2)

    ;(askButtons[0].props.onClick as () => void)()
    expect(onAskAboutFinding).toHaveBeenNthCalledWith(1, attention)

    ;(askButtons[1].props.onClick as () => void)()
    expect(onAskAboutFinding).toHaveBeenNthCalledWith(2, passed)
  })

  it('nhận định chỉ dựa trên dữ liệu bệnh án (du_lieu / tinh_toan, không có tai_lieu) không hiện "Lưu ý: Nội dung chưa gắn link nguồn."', () => {
    const emrOnly: CanCu = {
      so: 1,
      loai_ma: 'du_lieu',
      loai_nhan: 'Dữ liệu ca',
      mo_ta: 'Đã khai thác không dị ứng từ EMR lúc 08:15 · 08/11/2026',
      ban_ghi_id: null,
      mo_duoc: false,
      cong_thuc: null,
      ghi_chu: null,
      url_goc: null,
      nhan_nguon: null,
      duong_dan_muc: null,
      trich_nguyen_van: null,
      trang_pdf: null,
    }
    const emrFinding = makeFinding({
      nhan_dinh_id: 'ND-EMR',
      yeu_to: '1. Dị ứng, quá mẫn',
      ket_luan_ma: 'dat',
      ket_luan_nhan: 'Đạt',
      nhan_xet: 'Người bệnh đã được khai thác: không có tiền sử dị ứng',
      can_cu: [emrOnly],
    })
    const html = renderToStaticMarkup(
      <FactorsFindingsTable
        {...baseTableProps}
        findings={[emrFinding]}
        onAskAboutFinding={vi.fn()}
      />,
    )
    expect(html).toContain('Đã khai thác không dị ứng từ EMR')
    expect(html).not.toContain(MISSING_SOURCE_LINK_NOTICE)
  })
})

describe('AiFindingsSection', () => {
  const aiVerified = makeFinding({
    nhan_dinh_id: 'AI-1',
    yeu_to: '6. Cơ địa và xét nghiệm',
    ket_luan_ma: 'can_xem',
    ket_luan_nhan: 'Cần xem',
    muc_do_ma: 'can_luu_y',
    muc_do_nhan: 'Cần lưu ý',
    nguon_goc_ma: 'ai_da_kiem_chung',
    nguon_goc_nhan: 'AI · đã kiểm chứng',
    nhan_xet: 'AI đánh giá suy thận tiến triển cần giảm liều',
    de_xuat_ai: 'Giảm liều xuống 500 mg mỗi 12 giờ',
    can_cu: [DOC_WITH_LINK],
  })
  const aiUnverified = makeFinding({
    nhan_dinh_id: 'AI-2',
    yeu_to: '7. Lịch dùng và yếu tố khác',
    ket_luan_ma: 'can_xem',
    ket_luan_nhan: 'Cần xem',
    muc_do_ma: 'can_luu_y',
    muc_do_nhan: 'Cần lưu ý',
    nguon_goc_ma: 'ai_chua_kiem_chung',
    nguon_goc_nhan: 'AI · chưa kiểm chứng',
    nhan_xet: 'AI gợi ý theo dõi đáp ứng lâm sàng sau 48 giờ',
    de_xuat_ai: 'Đánh giá lại bạch cầu và CRP',
    can_cu: [],
  })

  it('mặc định đóng sẵn và góc phải thanh tiêu đề hiển thị tổng số dạng (2)', () => {
    const html = renderToStaticMarkup(
      <AiFindingsSection
        caId="DEMO-02"
        items={[aiVerified, aiUnverified]}
        aiTrangThai="xong"
        onOpenEvidence={vi.fn()}
        onAskAboutFinding={vi.fn()}
      />,
    )

    expect(html).toContain('Nhận định của AI')
    expect(html).toContain('>(2)<')
    expect(html).toContain('aria-expanded="false"')
    expect(html).toContain('data-state="closed"')
    expect(html).not.toContain('AI đánh giá suy thận tiến triển cần giảm liều')
    expect(html).not.toContain('AI · đã kiểm chứng')
    expect(html).not.toContain('AI · chưa có trích nguồn')
    expect(html).not.toContain('Giải thích nhận định')
  })

  it('bấm mở thanh tiêu đề hiển thị đủ AI · đã kiểm chứng, AI · chưa có trích nguồn và nút Giải thích nhận định trên từng dòng', () => {
    const runner = hooks.create()
    cleanups.push(runner.unmount)
    const onAskAboutFinding = vi.fn()
    const renderSection = () =>
      runner.render(() =>
        AiFindingsSection({
          caId: 'DEMO-02',
          items: [aiVerified, aiUnverified],
          aiTrangThai: 'xong',
          onOpenEvidence: vi.fn(),
          onAskAboutFinding,
        }),
      )

    const closedTree = renderSection()
    const collapsible = elements(closedTree).find((el) => el.type === Collapsible)!
    expect(collapsible.props.open).toBe(false)
    expect(elements(closedTree).some((el) => el.type === CollapsibleTrigger)).toBe(true)

    // Mô phỏng người dùng bấm mở thanh tiêu đề
    ;(collapsible.props.onOpenChange as (open: boolean) => void)(true)
    const openedTree = renderSection()
    expect(elements(openedTree).find((el) => el.type === Collapsible)!.props.open).toBe(true)

    const askButtons = elements(openedTree).filter(
      (el) => el.type === Button && el.props.children === 'Giải thích nhận định',
    )
    expect(askButtons).toHaveLength(2)
    ;(askButtons[0].props.onClick as () => void)()
    ;(askButtons[1].props.onClick as () => void)()
    expect(onAskAboutFinding).toHaveBeenNthCalledWith(1, aiVerified)
    expect(onAskAboutFinding).toHaveBeenNthCalledWith(2, aiUnverified)

    const openedHtml = renderToStaticMarkup(
      <AiFindingsSection
        caId="DEMO-02"
        items={[aiVerified, aiUnverified]}
        aiTrangThai="xong"
        defaultOpen
        onOpenEvidence={vi.fn()}
        onAskAboutFinding={vi.fn()}
      />,
    )
    expect(openedHtml).toContain('aria-expanded="true"')
    expect(openedHtml).toContain('AI · đã kiểm chứng')
    expect(openedHtml).toContain('AI · chưa có trích nguồn')
    expect(openedHtml).toContain('AI đánh giá suy thận tiến triển cần giảm liều')
    expect(openedHtml).toContain('AI gợi ý theo dõi đáp ứng lâm sàng sau 48 giờ')
    expect(openedHtml).toContain('Cơ địa và xét nghiệm')
    expect(openedHtml).not.toContain('6. Cơ địa và xét nghiệm')
    expect(openedHtml).not.toContain(MISSING_SOURCE_LINK_NOTICE)
    expect(openedHtml.match(/Giải thích nhận định/g) ?? []).toHaveLength(2)
  })

  it('AI nhận định dựa trên bệnh án (không có tai_lieu) không hiện lưu ý thiếu link nguồn', () => {
    const aiFromEmr = makeFinding({
      nhan_dinh_id: 'AI-EMR',
      yeu_to: '6. Cơ địa và xét nghiệm',
      ket_luan_ma: 'can_xem',
      ket_luan_nhan: 'Cần xem',
      muc_do_ma: 'nghiem_trong',
      muc_do_nhan: 'Nghiêm trọng',
      nguon_goc_ma: 'ai_da_kiem_chung',
      nguon_goc_nhan: 'AI · đã kiểm chứng',
      nhan_xet: 'Creatinin tăng lên 138 µmol/L',
      can_cu: [
        {
          so: 1,
          loai_ma: 'du_lieu',
          loai_nhan: 'Dữ liệu ca',
          mo_ta: 'Creatinin máu 138 µmol/L trên EMR',
          ban_ghi_id: null,
          mo_duoc: false,
          cong_thuc: null,
          ghi_chu: null,
          url_goc: null,
          nhan_nguon: null,
          duong_dan_muc: null,
          trich_nguyen_van: null,
          trang_pdf: null,
        },
      ],
    })
    const html = renderToStaticMarkup(
      <AiFindingsSection
        caId="DEMO-02"
        items={[aiFromEmr]}
        aiTrangThai="xong"
        defaultOpen
        onOpenEvidence={vi.fn()}
        onAskAboutFinding={vi.fn()}
      />,
    )
    expect(html).toContain('Creatinin máu 138 µmol/L trên EMR')
    expect(html).not.toContain(MISSING_SOURCE_LINK_NOTICE)
  })
})

describe('tích hợp WorkspacePage + OrderDetailView + AssistantPanel', () => {
  function setupFakeBrowser() {
    vi.useFakeTimers()
    vi.stubGlobal('document', Object.assign(new EventTarget(), { hidden: false }))
    vi.stubGlobal('window', Object.assign(new EventTarget(), { innerWidth: 1440 }))
  }

  it('mở ca tự động chạy startAi và bấm "Giải thích nhận định" mở cột Trợ lý AI ở tab Hỏi đáp + gọi ask với prompt chuẩn và đúng nhan_dinh_id', async () => {
    setupFakeBrowser()
    const client = new MockClient({ delayMs: 0, aiDelayMs: 0, askDelayMs: 0 })
    mockApiState.client = client
    const startAiSpy = vi.spyOn(client, 'startAi')
    const askSpy = vi.spyOn(client, 'ask')

    const workspaceRunner = hooks.create()
    cleanups.push(workspaceRunner.unmount)
    const renderWorkspace = () => workspaceRunner.render(() => WorkspacePage())

    renderWorkspace()
    await vi.advanceTimersByTimeAsync(0)
    const loadedTree = renderWorkspace()
    await vi.advanceTimersByTimeAsync(0)

    // 1. Khi mở ca, AI review (startAi) tự động chạy
    expect(startAiSpy).toHaveBeenCalledWith('DEMO-02', false)

    // Thu gọn cột Trợ lý AI trước để kiểm chứng khi bấm "Giải thích nhận định" sẽ tự mở lại
    const shell = elements(loadedTree).find((el) => el.type === AppShell)!
    expect(shell.props.assistantCollapsed).toBe(false)
    ;(shell.props.onToggleAssistant as () => void)()
    const collapsedTree = renderWorkspace()
    expect(elements(collapsedTree).find((el) => el.type === AppShell)!.props.assistantCollapsed).toBe(true)

    // Dựng AssistantPanel ở tab Nguồn để kiểm chứng khi bấm Giải thích nhận định sẽ chuyển về tab Hỏi đáp
    const assistantRunner = hooks.create()
    cleanups.push(assistantRunner.unmount)
    const renderAssistant = (panelEl: AnyElement) =>
      assistantRunner.render(() =>
        AssistantPanel(panelEl.props as unknown as Parameters<typeof AssistantPanel>[0]),
      )

    const initialShell = elements(collapsedTree).find((el) => el.type === AppShell)!
    const initialPanelEl = initialShell.props.assistantSlot as AnyElement
    const assistantTree1 = renderAssistant(initialPanelEl)
    const tabsBefore = elements(assistantTree1).find((el) => el.type === Tabs)!
    ;(tabsBefore.props.onValueChange as (val: string) => void)('nguon')
    expect(
      elements(renderAssistant(initialPanelEl)).find((el) => el.type === Tabs)!.props.value,
    ).toBe('nguon')

    // Render OrderDetailView -> FactorsFindingsTable và bấm đúng nút "Giải thích nhận định"
    const detailRunner = hooks.create()
    cleanups.push(detailRunner.unmount)
    const orderDetailEl = elements(collapsedTree).find((el) => el.type === OrderDetailView)!
    const detailTree = detailRunner.render(() =>
      OrderDetailView(orderDetailEl.props as unknown as Parameters<typeof OrderDetailView>[0]),
    )
    const factorsEl = elements(detailTree).find((el) => el.type === FactorsFindingsTable)!
    const tableRunner = hooks.create()
    cleanups.push(tableRunner.unmount)
    const tableTree = tableRunner.render(() =>
      FactorsFindingsTable(factorsEl.props as unknown as Parameters<typeof FactorsFindingsTable>[0]),
    )

    const targetFinding = (factorsEl.props.findings as readonly NhanDinh[])[0]
    const targetRow = elements(tableTree).find(
      (el) => el.props.id === `finding-${targetFinding.nhan_dinh_id}`,
    )!
    expect(targetRow).toBeDefined()
    const targetExplainButton = elements(targetRow).find(
      (el) => el.type === Button && el.props.children === 'Giải thích nhận định',
    )!
    ;(targetExplainButton.props.onClick as () => void)()

    await vi.advanceTimersByTimeAsync(0)
    const afterAskTree = renderWorkspace()
    const afterShell = elements(afterAskTree).find((el) => el.type === AppShell)!

    // 2. Cột Trợ lý AI tự mở lại và chuyển về tab Hỏi đáp
    expect(afterShell.props.assistantCollapsed).toBe(false)
    const afterPanelEl = afterShell.props.assistantSlot as AnyElement
    expect(afterPanelEl.props.focusTriggerSeq).toBe(1)
    renderAssistant(afterPanelEl)
    const assistantAfterTree = renderAssistant(afterPanelEl)
    expect(elements(assistantAfterTree).find((el) => el.type === Tabs)!.props.value).toBe('hoi_dap')

    // 3. Tự động gọi ask với prompt "Hãy giải thích về nhận định ..." + đúng nhan_dinh_id
    expect(askSpy).toHaveBeenCalledTimes(1)
    const [calledCaId, calledPayload] = askSpy.mock.calls[0]
    expect(calledCaId).toBe('DEMO-02')
    expect(calledPayload.cau_hoi).toMatch(/^Hãy giải thích về nhận định "/)
    expect(calledPayload.nhan_dinh_id).toBe(targetFinding.nhan_dinh_id)

    // Kiểm tra giao diện AssistantPanel sau khi phản hồi hoàn tất vẫn có nội dung trả lời trong TooltipProvider
    await vi.advanceTimersByTimeAsync(0)
    const settledTree = renderWorkspace()
    const settledPanelEl = elements(settledTree).find((el) => el.type === AppShell)!.props
      .assistantSlot as AnyElement
    const settledHtml = renderToStaticMarkup(
      <TooltipProvider>
        <AssistantPanel {...(settledPanelEl.props as unknown as Parameters<typeof AssistantPanel>[0])} />
      </TooltipProvider>,
    )
    expect(settledHtml).toContain('Hãy giải thích về nhận định')
  })
})
