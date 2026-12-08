import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup as renderMarkup } from 'react-dom/server'
import { TooltipProvider } from '../components/ui/tooltip'
import { createElement, type ReactNode } from 'react'
import { ClinicalMarkdown, SafeMathFormula } from '../components/ui/ClinicalMarkdown.tsx'
import { repairLatexEscapes } from '../lib/clinicalMarkdown.ts'
import type { TrichDanTraLoi } from '../api/types.ts'

const renderToStaticMarkup = (node: ReactNode) => renderMarkup(createElement(TooltipProvider, null, node))

describe('ClinicalMarkdown component', () => {
  const sampleCitations: TrichDanTraLoi[] = [
    {
      so: 1,
      loai_ma: 'du_lieu',
      nhan: 'Xét nghiệm Creatinin',
      ban_ghi_id: 'XN-01',
    },
    {
      so: 2,
      loai_ma: 'tai_lieu',
      nhan: 'Hướng dẫn sử dụng Meropenem',
      ban_ghi_id: null,
    },
  ]

  it('render danh sách có thứ tự 1), 2) và tự động nhận diện chip mã ca, mã y lệnh, mã thuốc', () => {
    const text = `Dựa trên tổng quan hàng đợi y lệnh hiện có:
1) Ca DEMO-02, mã y lệnh YL-DEMO-02: kê T-MEROPENEM-1G với CrCl = 16,0 mL/min [1].
2) Ca DEMO-06, mã y lệnh YL-DEMO-06: kê T-AMOXICILLIN-500 [2].`

    const html = renderToStaticMarkup(
      createElement(ClinicalMarkdown, {
        text,
        citations: sampleCitations,
      }),
    )

    // Kiểm tra danh sách có thứ tự được render thành ol và li
    expect(html).toContain('<ol')
    expect(html).toContain('<li')

    // Kiểm tra các thực thể lâm sàng được bọc trong code chip
    expect(html).toContain('<code')
    expect(html).toContain('DEMO-02')
    expect(html).toContain('YL-DEMO-02')
    expect(html).toContain('T-MEROPENEM-1G')
    expect(html).toContain('DEMO-06')
    expect(html).toContain('YL-DEMO-06')
    expect(html).toContain('T-AMOXICILLIN-500')

    // Kiểm tra nút trích dẫn [1] và [2]
    expect(html).toContain('[1]')
    expect(html).toContain('[2]')
    expect(html).toContain('Mở trích dẫn [1]')
    expect(html).toContain('Mở trích dẫn [2]')
  })

  it('render danh sách gạch đầu dòng • và khối trích dẫn >', () => {
    const text = `Kiểm tra các mục:
• /api/health trả về 200
• /api/cases trả về danh sách y lệnh
> Ghi chú cảnh báo từ chuyên gia`

    const html = renderToStaticMarkup(
      createElement(ClinicalMarkdown, { text }),
    )

    expect(html).toContain('<ul')
    expect(html).toContain('/api/health')
    expect(html).toContain('/api/cases')
    expect(html).toContain('<blockquote')
    expect(html).toContain('Ghi chú cảnh báo từ chuyên gia')
  })

  it('render công thức toán học LaTeX inline và display an toàn', () => {
    const text = `Chỉ số tính toán: $CrCl \\le 25$ và display:
$$\\frac{A}{B}$$`

    const html = renderToStaticMarkup(
      createElement(ClinicalMarkdown, { text }),
    )

    // Ký hiệu \le được đổi thành ≤
    expect(html).toContain('CrCl ≤ 25')
    // Phân số có tử số và mẫu số
    expect(html).toContain('A')
    expect(html).toContain('B')
  })

  it('render in đậm **text** và inline code `uv run uvicorn`', () => {
    const text = `Khởi động lại bằng **chế độ nền**: \`uv run uvicorn app.api.main:app --port 8000\`.`

    const html = renderToStaticMarkup(
      createElement(ClinicalMarkdown, { text }),
    )

    expect(html).toContain('<strong')
    expect(html).toContain('chế độ nền')
    expect(html).toContain('uv run uvicorn app.api.main:app --port 8000')
  })

  it('hiển thị bảng, căn lề, dấu gạch đứng thoát và điều chỉnh số ô', () => {
    const html = renderToStaticMarkup(createElement(ClinicalMarkdown, {
      text: '| A | B | C |\n| :--- | :---: | ---: |\n| x\\|y | **đậm** | [2] | thêm |\n| thiếu |',
      citations: sampleCitations,
    }))
    expect(html).toContain('<table')
    expect(html).toContain('text-align:left')
    expect(html).toContain('text-align:center')
    expect(html).toContain('text-align:right')
    expect(html).toContain('x|y')
    expect(html).toContain('<strong')
    expect(html).toContain('Mở trích dẫn [2]')
    expect(html).not.toContain('thêm')
    expect((html.match(/<td/g) ?? []).length).toBe(6)
  })

  it('giữ đoạn văn khi thiếu dòng phân cách và escape nội dung ô', () => {
    const plain = renderToStaticMarkup(createElement(ClinicalMarkdown, { text: '| A | B |\n| x | y |' }))
    expect(plain).not.toContain('<table')
    expect(plain).toContain('<p')
    const html = renderToStaticMarkup(createElement(ClinicalMarkdown, {
      text: '| A | B |\n| --- | --- |\n| <img src=x onerror=alert(1)> | <script>alert(1)</script> |\n| javascript:alert(1) | [link](javascript:alert(1)) |',
    }))
    expect(html).toContain('&lt;img')
    expect(html).toContain('&lt;script&gt;')
    expect(html).not.toContain('<img')
    expect(html).not.toContain('<script')
    expect(html).not.toContain('<a ')
  })

  it('giới hạn 1000 dòng và ô dài', () => {
    const text = `| A |\n| --- |\n${Array.from({ length: 1000 }, (_, i) => `| ${i === 0 ? 'x'.repeat(1001) : i} |`).join('\n')}`
    const html = renderToStaticMarkup(createElement(ClinicalMarkdown, { text }))
    expect((html.match(/<td/g) ?? []).length).toBe(200)
    expect(html).toContain('Bảng đã rút gọn: hiện 200/1000 dòng')
    expect(html).toContain(`${'x'.repeat(1000)}…`)
  })

  it('tự tách dòng các dấu • và mục đánh số 1. 2. 3. bị LLM viết liền một dòng nhưng không tách số thập phân', () => {
    const bulletParagraph =
      'Dựa trên hồ sơ bệnh án, có ghi nhận với nội dung: • Phê duyệt sử dụng **Vancomycin** [DB-1]. • Chiến lược xuống thang [DB-1]. • Đánh giá lại sau 72 giờ.'
    const bulletHtml = renderToStaticMarkup(createElement(ClinicalMarkdown, { text: bulletParagraph }))
    expect((bulletHtml.match(/<li\b/g) ?? []).length).toBe(3)
    expect(bulletHtml).toContain('<ul')

    const mixedParagraph =
      'Có các điểm cần lưu ý sau: 1. Mức độ tương tác: • Phối hợp mức nặng [tuong_tac]. 2. Nguy cơ độc thận: • Creatinin tăng từ 88 lên 138 umol/L, TDM 14.5 mcg/mL, CrCl 49.3 mL/min và 7.3 Vancomycin.'
    const mixedHtml = renderToStaticMarkup(createElement(ClinicalMarkdown, { text: mixedParagraph }))
    expect((mixedHtml.match(/<ol\b/g) ?? []).length).toBe(2)
    expect((mixedHtml.match(/<ul\b/g) ?? []).length).toBe(2)
    expect(mixedHtml).toContain('14,5')
    expect(mixedHtml).toContain('49,3')
    expect(mixedHtml).toContain('7,3 Vancomycin')
  })

  it('sửa $\\rightarrow$ bị hỏng thành CR thật và bản LF cũ, giữ $3,5 - 5,1$ là công thức và không bọc câu chữ', () => {
    const withCr =
      'Kali máu ở mức 4,5 mmol/L [XN-PILOT-01-2-02] $\rightarrow$ 4,6 mmol/L [XN-PILOT-01-2-10] $\rightarrow$ 4,7 mmol/L (nằm trong giới hạn tham khảo $3,5 - 5,1$ mmol/L)'
    const withLf =
      'Kali máu ở mức 4,5 mmol/L [XN-PILOT-01-2-02] $\nightarrow$ 4,6 mmol/L [XN-PILOT-01-2-10] $\nightarrow$ 4,7 mmol/L (nằm trong giới hạn tham khảo $3,5 - 5,1$ mmol/L)'

    for (const text of [withCr, withLf]) {
      const html = renderToStaticMarkup(createElement(ClinicalMarkdown, { text }))
      expect(html).toContain('→')
      expect(html).not.toContain('ightarrow')
      expect(html).not.toContain('$')
      // Chỉ có đúng 1 ô công thức cho $3,5 - 5,1$, câu chữ không nằm trong ô công thức
      expect(html).toContain('3,5 - 5,1')
      const mathBoxMatches = html.match(/bg-surface-muted font-mono text-xs font-semibold text-primary select-all/g) ?? []
      expect(mathBoxMatches).toHaveLength(1)
      expect(html).toContain('Kali máu ở mức 4,5 mmol/L [XN-PILOT-01-2-02] → 4,6 mmol/L [XN-PILOT-01-2-10] → 4,7 mmol/L (nằm trong giới hạn tham khảo ')
    }
  })

  it('khôi phục các ký tự điều khiển LaTeX khác, mũi tên không có $ và bỏ dấu $ lẻ không hợp lệ', () => {
    const bs = String.fromCharCode(8)
    expect(repairLatexEscapes('$\text{CrCl} = \frac{A}{B} \times 2$')).toBe('$\\text{CrCl} = \\frac{A}{B} \\times 2$')
    expect(repairLatexEscapes(`$${bs}eta$-blocker`)).toBe('$\\beta$-blocker')
    expect(repairLatexEscapes('$x \neq 0$')).toBe('$x \\neq 0$')
    expect(repairLatexEscapes('Dòng 1\neq không phải công thức')).toBe('Dòng 1\neq không phải công thức')
    expect(repairLatexEscapes('A \\to B \\leftarrow C \\uparrow D \\downarrow E \\Rightarrow F')).toBe(
      'A → B ← C ↑ D ↓ E ⇒ F',
    )

    // Dấu $ bọc câu chữ / mã bản ghi không thành ô công thức, vẫn giữ in đậm và trích dẫn
    const invalidMathText =
      'Kết quả $nằm trong **giới hạn** tham khảo [1] và [XN-01]$ nhưng khoảng $3,5 - 5,1$ vẫn hợp lệ.'
    const html = renderToStaticMarkup(
      createElement(ClinicalMarkdown, { text: invalidMathText, citations: sampleCitations }),
    )
    expect(html).not.toContain('$')
    expect(html).toContain('<strong')
    expect(html).toContain('giới hạn')
    expect(html).toContain('Mở trích dẫn [1]')
    expect(html).toContain('3,5 - 5,1')
    const mathBoxes = html.match(/bg-surface-muted font-mono text-xs font-semibold text-primary select-all/g) ?? []
    expect(mathBoxes).toHaveLength(1)

    // SafeMathFormula hỗ trợ các mũi tên
    const arrowFormulaHtml = renderToStaticMarkup(
      createElement(SafeMathFormula, { rawMath: 'A \\rightarrow B \\leftarrow C \\uparrow D \\downarrow E \\Rightarrow F' }),
    )
    expect(arrowFormulaHtml).toContain('A → B ← C ↑ D ↓ E ⇒ F')
  })
})
