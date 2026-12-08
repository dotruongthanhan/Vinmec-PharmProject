import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MOCK_CASE_DETAILS } from '../api/mockData'
import type { ChiTietCa } from '../api/types'
import { TooltipProvider } from '../components/ui/tooltip'
import { OrderDetailView } from '../features/order-detail/OrderDetailView'
import { UnifiedOrderLinesTable } from '../features/order-detail/UnifiedOrderLinesTable'
import { formatIsoTimestamp } from '../lib/displayFormat'
import { loadLineDecisionsJson, saveLineDecisionsJson } from '../lib/prefs'
import { flattenOrderLines, partitionFindingsByLine } from '../lib/unifiedOrderLines'
import {
  MAX_LINE_COMMENT_LEN,
  applyLineDecisionComment,
  applyLineDecisionToggle,
  sanitizeStoredLineDecisions,
} from '../state/useLineDecisions'
import type { CaseLineDecisions } from '../state/useLineDecisions'

function buildSampleCase(): ChiTietCa {
  const base = MOCK_CASE_DETAILS['DEMO-02']
  return {
    ...base,
    danh_sach_y_lenh: [
      {
        y_lenh_id: 'YL-PENDING',
        dot_dieu_tri_id: 'DT-1',
        thoi_diem_ke: '2026-12-08T08:00:00+07:00',
        trang_thai: 'cho_duyet',
        loai: 'thuong_quy',
        vai_tro_nguoi_ke: 'bac_si_dieu_tri',
        khoa_ke_don: 'Nội tổng hợp',
        luong_duyet: 'truc_tiep',
        la_trong_tam: true,
        cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng'],
        dong: [
          {
            Thuốc: 'Meropenem 1 g',
            Liều: '1 g',
            'Tần suất': '3 lần/ngày',
            'Đường dùng': 'Truyền tĩnh mạch',
            'Lịch dùng': '08/12/2026 08:00 (1 g)',
          },
        ],
        dong_meta: [
          {
            chi_tiet_y_lenh_id: 'CT-PENDING',
            trang_thai_dong: 'pending',
            bat_dau: '2026-12-08T08:00:00+07:00',
            ket_thuc: '2026-12-10T08:00:00+07:00',
          },
        ],
      },
      {
        y_lenh_id: 'YL-ACTIVE',
        dot_dieu_tri_id: 'DT-1',
        thoi_diem_ke: '2026-12-07T08:00:00+07:00',
        trang_thai: 'dang_thuc_hien',
        loai: 'thuong_quy',
        vai_tro_nguoi_ke: 'bac_si_dieu_tri',
        khoa_ke_don: 'Nội tổng hợp',
        luong_duyet: 'truc_tiep',
        la_trong_tam: false,
        cot: ['Thuốc', 'Liều', 'Tần suất', 'Đường dùng', 'Lịch dùng'],
        dong: [
          {
            Thuốc: 'Paracetamol 500 mg',
            Liều: '500 mg',
            'Tần suất': '3 lần/ngày',
            'Đường dùng': 'Uống',
            'Lịch dùng': '07/12/2026 08:00 (500 mg)',
          },
        ],
        dong_meta: [
          {
            chi_tiet_y_lenh_id: 'CT-ACTIVE',
            trang_thai_dong: 'active',
            bat_dau: '2026-12-07T08:00:00+07:00',
            ket_thuc: null,
          },
        ],
      },
    ],
  }
}

function renderLinesTable({
  detail,
  expandedLineKey = null,
  withHandlers = true,
  lineDecisions,
}: {
  detail: ChiTietCa
  expandedLineKey?: string | null
  withHandlers?: boolean
  lineDecisions?: CaseLineDecisions
}): string {
  const lines = flattenOrderLines(detail)
  const partitioned = partitionFindingsByLine(lines, [], [])
  return renderToStaticMarkup(
    <TooltipProvider>
      <MemoryRouter>
        <UnifiedOrderLinesTable
          caId={detail.ca_id}
          lines={lines}
          partitioned={partitioned}
          expandedLineKey={expandedLineKey}
          onToggleLine={vi.fn()}
          chiSo={detail.chi_so}
          nhomLyDo={detail.nhom_ly_do}
          feedbackDrafts={{}}
          onFeedbackDraftChange={vi.fn()}
          isFeedbackSubmitting={() => false}
          getFeedbackError={() => null}
          onSubmitFeedback={async () => true}
          onClearFeedbackError={vi.fn()}
          onOpenEvidence={vi.fn()}
          onAskAboutFinding={vi.fn()}
          lineDecisions={lineDecisions}
          onToggleLineDecision={withHandlers ? vi.fn() : undefined}
          onSaveLineComment={withHandlers ? vi.fn() : undefined}
        />
      </MemoryRouter>
    </TooltipProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('UnifiedOrderLinesTable – cột Quyết định của dược sĩ', () => {
  it('có nút Duyệt, Từ chối, Ghi chú ở dòng chờ duyệt và không có ở dòng đang dùng', () => {
    const detail = buildSampleCase()
    const lines = flattenOrderLines(detail)
    const pendingLine = lines.find((l) => l.trangThaiCode === 'cho_duyet')
    const activeLine = lines.find((l) => l.trangThaiCode === 'dang_dung')
    expect(pendingLine).toBeDefined()
    expect(activeLine).toBeDefined()

    const html = renderLinesTable({
      detail,
      expandedLineKey: pendingLine!.key,
      withHandlers: true,
    })

    // Đủ 9 cột cũ và cột cuối Quyết định
    for (const col of [
      'Mã y lệnh',
      'Tên thuốc',
      'Liều',
      'Tần suất',
      'Đường dùng',
      'Ngày kê',
      'Trạng thái',
      'Bắt đầu, kết thúc',
      'Lịch dùng',
      'Quyết định',
    ]) {
      expect(html).toContain(col)
    }

    // Dòng chờ duyệt có nhóm nút kèm aria-label tên thuốc, aria-pressed và nút Ghi chú
    expect(html).toContain('aria-label="Quyết định cho Meropenem 1 g"')
    expect(html).toContain('aria-label="Ghi chú cho Meropenem 1 g"')
    expect(html).toContain('>Duyệt<')
    expect(html).toContain('>Từ chối<')
    expect(html).toContain('>Ghi chú<')
    expect(html).toContain('aria-pressed="false"')

    // Dòng đang dùng không có nút quyết định hay ghi chú, chỉ hiện dấu —
    expect(html).not.toContain('aria-label="Quyết định cho Paracetamol 500 mg"')
    expect(html).not.toContain('aria-label="Ghi chú cho Paracetamol 500 mg"')
    expect(html).toContain('>—<')

    // Dòng mở rộng tăng colSpan thêm 1 ở cả ba chế độ (10, 5, 4)
    expect(html).toContain('colSpan="10"')
    expect(html).toContain('colSpan="5"')
    expect(html).toContain('colSpan="4"')
  })

  it('không truyền onToggleLineDecision thì không hiện cột Quyết định và giữ colSpan cũ', () => {
    const detail = buildSampleCase()
    const lines = flattenOrderLines(detail)
    const html = renderLinesTable({
      detail,
      expandedLineKey: lines[0].key,
      withHandlers: false,
    })

    expect(html).not.toContain('>Quyết định<')
    expect(html).not.toContain('aria-label="Quyết định cho')
    expect(html).not.toContain('aria-pressed=')
    expect(html).toContain('colSpan="9"')
    expect(html).toContain('colSpan="4"')
    expect(html).toContain('colSpan="3"')
  })

  it('hiện huy hiệu Đã duyệt / Từ chối dưới huy hiệu Chờ duyệt gốc và hiển thị trong ngăn mở rộng', () => {
    const detail = buildSampleCase()
    const lines = flattenOrderLines(detail)
    const pendingLine = lines.find((l) => l.trangThaiCode === 'cho_duyet')!
    const updatedAt = '2026-12-08T04:15:00.000Z'

    const approvedHtml = renderLinesTable({
      detail,
      expandedLineKey: pendingLine.key,
      withHandlers: true,
      lineDecisions: {
        [pendingLine.key]: {
          action: 'duyet',
          comment: 'Đã đối chiếu chức năng thận',
          updatedAt,
        },
      },
    })

    expect(approvedHtml).toContain('Chờ duyệt')
    expect(approvedHtml).toContain('Đã duyệt')
    expect(approvedHtml).toContain('bg-success-bg')
    expect(approvedHtml).toContain('aria-pressed="true"')
    expect(approvedHtml).toContain('Quyết định của dược sĩ')
    expect(approvedHtml).toContain('Đã đối chiếu chức năng thận')
    expect(approvedHtml).toContain(formatIsoTimestamp(updatedAt))

    const rejectedHtml = renderLinesTable({
      detail,
      expandedLineKey: pendingLine.key,
      withHandlers: true,
      lineDecisions: {
        [pendingLine.key]: {
          action: 'tu_choi',
          comment: 'Cần giảm liều theo CrCl',
          updatedAt,
        },
      },
    })

    expect(rejectedHtml).toContain('Chờ duyệt')
    expect(rejectedHtml).toContain('Từ chối')
    expect(rejectedHtml).toContain('bg-danger-bg')
    expect(rejectedHtml).toContain('Cần giảm liều theo CrCl')
  })

  it('OrderDetailView nối hook và hiển thị câu lưu ý tạm trong tab dưới bảng', () => {
    const detail = buildSampleCase()
    const html = renderToStaticMarkup(
      <TooltipProvider>
        <MemoryRouter initialEntries={['/app/y-lenh/DEMO-02']}>
          <OrderDetailView
            detail={detail}
            aiTrangThai="tat"
            aiKetQua={null}
            aiThoiGianMs={null}
            aiCanhBao={[]}
            sessionFeedbackForCase={{}}
            onRerunAi={vi.fn()}
            isFeedbackSubmitting={() => false}
            getFeedbackError={() => null}
            onSubmitFeedback={async () => true}
            onClearFeedbackError={vi.fn()}
            onOpenEvidence={vi.fn()}
            onAskAboutFinding={vi.fn()}
          />
        </MemoryRouter>
      </TooltipProvider>,
    )

    expect(html).toContain('>Quyết định<')
    expect(html).toContain(
      'Quyết định chỉ lưu tạm trong tab trình duyệt này, chưa gửi sang OH/EMR.',
    )
  })
})

describe('prefs & useLineDecisions – lưu trữ an toàn trong bộ nhớ phiên', () => {
  it('an toàn khi không có window', () => {
    vi.stubGlobal('window', undefined)
    expect(loadLineDecisionsJson()).toBeNull()
    expect(() => saveLineDecisionsJson({ 'DEMO-02': {} })).not.toThrow()
  })

  it('lưu và đọc qua bộ nhớ phiên (không đụng bộ nhớ lâu dài) và chịu lỗi khi bị chặn', () => {
    const sessionStore = new Map<string, string>()
    const localSetItem = vi.fn()
    const mockSessionStorage = {
      getItem: (key: string) => sessionStore.get(key) ?? null,
      setItem: (key: string, value: string) => {
        sessionStore.set(key, value)
      },
      removeItem: (key: string) => {
        sessionStore.delete(key)
      },
      clear: () => {
        sessionStore.clear()
      },
      key: () => null,
      length: 0,
    }

    vi.stubGlobal('window', {
      ['session' + 'Storage']: mockSessionStorage,
      ['local' + 'Storage']: {
        getItem: vi.fn(),
        setItem: localSetItem,
      },
    })

    const payload = {
      'DEMO-02': {
        'YL-1::CT-1': { action: 'duyet', comment: 'OK', updatedAt: '2026-12-08T04:00:00.000Z' },
      },
    }
    saveLineDecisionsJson(payload)
    expect(localSetItem).not.toHaveBeenCalled()
    expect(sessionStore.has('pharm_review_ui_line_decisions_v1')).toBe(true)
    expect(loadLineDecisionsJson()).toEqual(payload)

    // Khi bộ nhớ phiên ném lỗi bảo mật, không làm sập phiên
    vi.stubGlobal('window', {
      get ['session' + 'Storage']() {
        throw new Error('SecurityError')
      },
    })
    expect(loadLineDecisionsJson()).toBeNull()
    expect(() => saveLineDecisionsJson(payload)).not.toThrow()
  })

  it('toggle hành động, bỏ chọn khi bấm lại, cắt ghi chú 500 ký tự và lọc hành động không hợp lệ', () => {
    const t1 = '2026-12-08T04:00:00.000Z'
    const s1 = applyLineDecisionToggle({}, 'CA-1', 'L1', 'duyet', t1)
    expect(s1['CA-1']['L1']).toEqual({ action: 'duyet', comment: '', updatedAt: t1 })

    // Bấm lại nút đang chọn thì bỏ chọn và xoá mục rỗng
    const s2 = applyLineDecisionToggle(s1, 'CA-1', 'L1', 'duyet', t1)
    expect(s2['CA-1']).toBeUndefined()

    // Ghi chú dài hơn 500 ký tự bị cắt gọn
    const longText = 'a'.repeat(MAX_LINE_COMMENT_LEN + 50)
    const s3 = applyLineDecisionComment({}, 'CA-1', 'L1', `  ${longText}  `, t1)
    expect(s3['CA-1']['L1'].comment.length).toBeLessThanOrEqual(MAX_LINE_COMMENT_LEN)

    // Bỏ qua hành động cũ không còn hỗ trợ (như giu / xoa)
    const sanitized = sanitizeStoredLineDecisions({
      'CA-1': {
        L1: { action: 'giu', comment: '', updatedAt: t1 },
        L2: { action: 'xoa', comment: 'Còn ghi chú', updatedAt: t1 },
        L3: { action: 'tu_choi', comment: 'Quá liều', updatedAt: t1 },
      },
    })
    expect(sanitized['CA-1']['L1']).toBeUndefined()
    expect(sanitized['CA-1']['L2']).toEqual({ action: null, comment: 'Còn ghi chú', updatedAt: t1 })
    expect(sanitized['CA-1']['L3']).toEqual({
      action: 'tu_choi',
      comment: 'Quá liều',
      updatedAt: t1,
    })
  })
})
