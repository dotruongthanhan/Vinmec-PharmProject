const PROTECTED_SPAN_RE = /(\$\$[\s\S]+?\$\$|\$(?!\$)[^\n$]+?\$|`[^`\n]+`)/g
const INLINE_BULLET_AFTER_PUNCT_RE = /([:.;!?\])])\s*([•●][ \t]+)/g
const INLINE_BULLET_AFTER_SPACE_RE = /([^\n\s])[ \t]+([•●][ \t]+)/g
const INLINE_ORDERED_RE = /([:.;!?\])])[ \t]+(\d{1,2}[.)][ \t]+(?=(?:[*`\p{L}])))(?!\s)/gu

function transformPlainSegment(segment: string): string {
  return segment
    .replace(INLINE_BULLET_AFTER_PUNCT_RE, '$1\n$2')
    .replace(INLINE_BULLET_AFTER_SPACE_RE, '$1\n$2')
    .replace(INLINE_ORDERED_RE, '$1\n$2')
}

function splitInlineListOnLine(line: string): string {
  let out = ''
  let cursor = 0
  PROTECTED_SPAN_RE.lastIndex = 0
  let match = PROTECTED_SPAN_RE.exec(line)
  while (match !== null) {
    if (match.index > cursor) {
      out += transformPlainSegment(line.slice(cursor, match.index))
    }
    out += match[0]
    cursor = match.index + match[0].length
    match = PROTECTED_SPAN_RE.exec(line)
  }
  if (cursor < line.length) {
    out += transformPlainSegment(line.slice(cursor))
  }
  return out
}

/**
 * Chuẩn hoá xuống dòng cho câu trả lời LLM khi các mục gạch đầu dòng `•` hoặc
 * đánh số `1. `, `2. ` bị dính trên cùng một dòng. Giữ nguyên bảng Markdown,
 * công thức `$...$` và đoạn mã `` `...` ``.
 */
export function normalizeInlineListBreaks(rawText: string): string {
  if (!rawText) return ''
  const normalized = rawText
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
