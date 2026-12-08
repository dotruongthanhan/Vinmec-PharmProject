const INLINE_BULLET_AFTER_PUNCT_RE = /([:.;!?\])])\s*([•●][ \t]+)/g
const INLINE_BULLET_AFTER_SPACE_RE = /([^\n\s])[ \t]+([•●][ \t]+)/g
const INLINE_ORDERED_RE = /([:.;!?\])])[ \t]+(\d{1,2}[.)][ \t]+(?=(?:[*`\p{L}])))(?!\s)/gu

const MAX_INLINE_MATH_LEN = 120
const RECORD_CODE_RE = /\[(?:XN|CT)-[^\]]*\]/i
const ORDINARY_WORD_RE =
  /(?:\p{L}{2,}|[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ])/giu

const LATEX_ARROW_MAP: Readonly<Record<string, string>> = {
  rightarrow: '→',
  to: '→',
  leftarrow: '←',
  uparrow: '↑',
  downarrow: '↓',
  Rightarrow: '⇒',
}

const STANDALONE_ARROW_MATH_RE =
  /(?<!\$)\$(?!\$)[ \t]*\\(rightarrow|to|leftarrow|uparrow|downarrow|Rightarrow)[ \t]*\$(?!\$)/g
const BARE_ARROW_CMD_RE =
  /\\(rightarrow|to|leftarrow|uparrow|downarrow|Rightarrow)\b/g

export interface ProtectedSpan {
  start: number
  end: number
  kind: 'code' | 'display-math' | 'inline-math'
}

/**
 * Kiểm tra nội dung bên trong `$...$` có phải là công thức toán nội dòng hợp lệ hay không:
 * - Không rỗng, không chứa xuống dòng, dài tối đa 120 ký tự
 * - Không bắt đầu/kết thúc bằng khoảng trắng
 * - Không chứa mã bản ghi `[XN-…]` / `[CT-…]`
 * - Không phải câu chữ (dưới 4 từ thường sau khi bỏ `\text{...}` và `\lệnh`)
 */
export function isValidInlineMath(content: string): boolean {
  if (!content || content.length > MAX_INLINE_MATH_LEN) return false
  if (/[\r\n]/.test(content)) return false
  if (/^\s|\s$/.test(content)) return false
  if (RECORD_CODE_RE.test(content)) return false

  const stripped = content
    .replace(/\\text\{[^}]*\}/g, ' ')
    .replace(/\\[a-zA-Z]+/g, ' ')
  const words = stripped.match(ORDINARY_WORD_RE)
  if (words && words.length >= 4) return false

  return true
}

/**
 * Tìm các đoạn được bảo vệ trong văn bản: mã nội dòng `` `...` ``, công thức khối `$$...$$`,
 * và công thức nội dòng `$...$` thoả điều kiện `isValidInlineMath`.
 */
export function findProtectedSpans(text: string): ProtectedSpan[] {
  const spans: ProtectedSpan[] = []
  let i = 0
  const n = text.length

  while (i < n) {
    const ch = text[i]

    // 1. Mã nội dòng `...`
    if (ch === '`') {
      let j = i + 1
      while (j < n && text[j] !== '`' && text[j] !== '\n') j++
      if (j < n && text[j] === '`' && j > i + 1) {
        spans.push({ start: i, end: j + 1, kind: 'code' })
        i = j + 1
        continue
      }
      i++
      continue
    }

    // 2. Công thức khối $$...$$
    if (ch === '$' && text[i + 1] === '$') {
      const closeIdx = text.indexOf('$$', i + 2)
      if (closeIdx > i + 2) {
        spans.push({ start: i, end: closeIdx + 2, kind: 'display-math' })
        i = closeIdx + 2
        continue
      }
      i += 2
      continue
    }

    // 3. Công thức nội dòng $...$
    if (ch === '$') {
      let j = i + 1
      let foundClose = -1
      while (j < n && text[j] !== '\n' && text[j] !== '\r') {
        if (text[j] === '`') {
          let k = j + 1
          while (k < n && text[k] !== '`' && text[k] !== '\n' && text[k] !== '\r') k++
          if (k < n && text[k] === '`') {
            j = k + 1
            continue
          }
        }
        if (text[j] === '$') {
          if (text[j + 1] === '$') {
            j += 2
            continue
          }
          foundClose = j
          break
        }
        j++
      }
      if (foundClose > i + 1) {
        const inner = text.slice(i + 1, foundClose)
        if (isValidInlineMath(inner)) {
          spans.push({ start: i, end: foundClose + 1, kind: 'inline-math' })
          i = foundClose + 1
          continue
        }
      }
      i++
      continue
    }

    i++
  }

  return spans
}

/**
 * Loại bỏ các dấu `$` lẻ hoặc bọc đoạn không phải công thức hợp lệ,
 * giữ nguyên mã nội dòng `` `...` ``, công thức khối `$$...$$` và công thức `$...$` hợp lệ.
 */
export function stripInvalidInlineMathDelimiters(text: string): string {
  if (!text.includes('$')) return text
  const spans = findProtectedSpans(text)
  let out = ''
  let cursor = 0
  for (const span of spans) {
    if (span.start > cursor) {
      out += text.slice(cursor, span.start).replace(/\$/g, '')
    }
    out += text.slice(span.start, span.end)
    cursor = span.end
  }
  if (cursor < text.length) {
    out += text.slice(cursor).replace(/\$/g, '')
  }
  return out
}

function replaceLatexArrows(text: string): string {
  const parts = text.split(/(`[^`\n]+`)/g)
  return parts
    .map((part, idx) => {
      if (idx % 2 === 1) return part
      return part
        .replace(STANDALONE_ARROW_MATH_RE, (full, cmd: string) => LATEX_ARROW_MAP[cmd] ?? full)
        .replace(BARE_ARROW_CMD_RE, (full, cmd: string) => LATEX_ARROW_MAP[cmd] ?? full)
    })
    .join('')
}

const BS_CHAR = String.fromCharCode(8)

function restoreBackspaceBeta(text: string): string {
  if (!text.includes(BS_CHAR)) return text
  return text.split(BS_CHAR).reduce((acc, part, idx) => {
    if (idx === 0) return part
    return /^eta\b/.test(part) ? `${acc}\\beta${part.slice(3)}` : `${acc}${BS_CHAR}${part}`
  }, '')
}

/**
 * Khôi phục các lệnh LaTeX bị biến thành ký tự điều khiển khi giải JSON
 * (`\r`+ightarrow, `\t`+ext{, `\t`+imes, `\f`+rac{, `\b`+eta, `\n`+eq trong công thức ngắn)
 * và đổi các lệnh mũi tên sang ký tự mũi tên chữ thường.
 */
export function repairLatexEscapes(rawText: string): string {
  if (!rawText) return ''

  let repaired = restoreBackspaceBeta(rawText)
    // Khôi phục <CR>ightarrow và tin cũ đã đổi CR thành LF dạng $\n…ightarrow$
    .replace(/(\$[ \t]*)(?:\r\n|\r|\n)[ \t\r\n]*ightarrow\b/g, '$1\\rightarrow')
    .replace(/(?:\r\n|\r|\n)[ \t]*ightarrow\b/g, '\\rightarrow')
    // Khôi phục <TAB>ext{, <TAB>imes, <FF>rac{
    .replace(/\t(?=ext\{)/g, '\\t')
    .replace(/\t(?=imes\b)/g, '\\t')
    .replace(/\f(?=rac\{)/g, '\\f')

  // Khôi phục <LF>eq -> \neq chỉ khi nằm giữa hai dấu `$` trên cùng công thức ngắn
  repaired = repaired.replace(
    /(?<!\$)\$(?!\$)((?:[^$\r\n]|\neq\b){1,120})\$(?!\$)/g,
    (full, inner: string) => {
      if (!/\neq\b/.test(inner)) return full
      const fixed = inner.replace(/\neq\b/g, '\\neq')
      return isValidInlineMath(fixed) ? `$${fixed}$` : full
    },
  )

  return replaceLatexArrows(repaired)
}

function transformPlainSegment(segment: string): string {
  return segment
    .replace(INLINE_BULLET_AFTER_PUNCT_RE, '$1\n$2')
    .replace(INLINE_BULLET_AFTER_SPACE_RE, '$1\n$2')
    .replace(INLINE_ORDERED_RE, '$1\n$2')
}

function splitInlineListOnLine(line: string): string {
  const spans = findProtectedSpans(line)
  if (spans.length === 0) {
    return transformPlainSegment(line)
  }
  let out = ''
  let cursor = 0
  for (const span of spans) {
    if (span.start > cursor) {
      out += transformPlainSegment(line.slice(cursor, span.start))
    }
    out += line.slice(span.start, span.end)
    cursor = span.end
  }
  if (cursor < line.length) {
    out += transformPlainSegment(line.slice(cursor))
  }
  return out
}

/**
 * Chuẩn hoá xuống dòng cho câu trả lời LLM khi các mục gạch đầu dòng `•` hoặc
 * đánh số `1. `, `2. ` bị dính trên cùng một dòng. Giữ nguyên bảng Markdown,
 * công thức `$...$` hợp lệ và đoạn mã `` `...` ``.
 */
export function normalizeInlineListBreaks(rawText: string): string {
  if (!rawText) return ''
  const repaired = repairLatexEscapes(rawText)
  const normalized = repaired
    .replace(/\r\n?/g, '\n')
    .replace(/\\n(?=\s*(?:[•●\-*]|\d{1,2}[.)]|#|\*\*|$))/g, '\n')

  return normalized
    .split('\n')
    .map((line) => {
      if (line.trimStart().startsWith('|')) {
        return line
      }
      return splitInlineListOnLine(line)
    })
    .join('\n')
}
