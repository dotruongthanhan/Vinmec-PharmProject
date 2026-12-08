import { buildSourceLink, safeHttpsUrl } from './sourceLink.ts'

export interface DocumentEvidenceSection {
  label: string
  text: string
}

export interface ParsedDocumentEvidence {
  title: string
  summary: string | null
  sections: DocumentEvidenceSection[]
  references: string[]
  url: string | null
  linkLabel: string | null
  pendingReview: boolean
}

const DAILYMED_HOST = 'dailymed.nlm.nih.gov'
const DAILYMED_ORIGIN = ['https:', '//', DAILYMED_HOST].join('')
const MAX_FALLBACK_TITLE_LEN = 120
const MISSING_LABEL = 'Nguồn không ghi'

interface ExtractedUrl {
  rawUrl: string
  start: number
  end: number
}

/**
 * Tách danh sách tài liệu tham khảo dạng "[1] ... ; [2] ..." thành từng mục sạch.
 * Trả mảng rỗng nếu chuỗi trống hoặc ghi "thiếu".
 */
export function splitDocumentReferences(raw: string | null | undefined): string[] {
  const trimmed = (raw ?? '').trim()
  if (!trimmed || /^thiếu$/i.test(trimmed)) {
    return []
  }
  return trimmed
    .split(/\s*;\s*(?=\[\d+\]\s*)/)
    .map((item) => item.replace(/^\[\d+\]\s*/, '').trim())
    .filter(Boolean)
}

/** Tìm URL cuối cùng trong chuỗi (hỗ trợ URL .pdf chứa dấu cách/tiếng Việt và nhận diện scheme không an toàn để loại). */
function extractLastUrl(text: string): ExtractedUrl | null {
  const schemePattern = /(?:https?:\/\/|javascript:)/gi
  let lastStart = -1
  let match: RegExpExecArray | null = schemePattern.exec(text)
  while (match !== null) {
    lastStart = match.index
    match = schemePattern.exec(text)
  }
  if (lastStart === -1) {
    return null
  }

  const newlineIdx = text.indexOf('\n', lastStart)
  const crIdx = text.indexOf('\r', lastStart)
  let lineEnd = text.length
  if (newlineIdx !== -1 && newlineIdx < lineEnd) lineEnd = newlineIdx
  if (crIdx !== -1 && crIdx < lineEnd) lineEnd = crIdx

  const lineTail = text.slice(lastStart, lineEnd)

  if (/^javascript:/i.test(lineTail)) {
    const jsMatch = /^javascript:[^\s<>()[\]]+/i.exec(lineTail)
    if (!jsMatch) {
      return null
    }
    return {
      rawUrl: jsMatch[0],
      start: lastStart,
      end: lastStart + jsMatch[0].length,
    }
  }

  const pdfMatch =
    /^https?:\/\/[^\r\n]+?\.pdf(?:\?[^\s<>()[\]]*)?(?:#[^\s<>()[\]]*)?(?=[\s)\]]|$)/i.exec(
      lineTail,
    )
  if (pdfMatch && !/\s—\s/.test(pdfMatch[0])) {
    return {
      rawUrl: pdfMatch[0],
      start: lastStart,
      end: lastStart + pdfMatch[0].length,
    }
  }

  const stdMatch = /^https?:\/\/[^\s<>()[\]]+/i.exec(lineTail)
  if (!stdMatch) {
    return null
  }
  const cleaned = stdMatch[0].replace(/[.,;:]+$/, '')
  return {
    rawUrl: cleaned,
    start: lastStart,
    end: lastStart + cleaned.length,
  }
}

/** Bỏ dấu ngoặc kép bọc ngoài câu trích (nếu có). */
function unwrapQuotes(text: string): string {
  const trimmed = text.trim()
  if (
    (trimmed.startsWith('"') && trimmed.endsWith('"')) ||
    (trimmed.startsWith('“') && trimmed.endsWith('”'))
  ) {
    return trimmed.slice(1, -1).trim()
  }
  return trimmed
}

/** Bỏ hậu tố URL và "(chờ dược sĩ duyệt)" đi kèm khỏi phần văn bản hiển thị. */
function stripUrlTail(raw: string, extracted: ExtractedUrl | null): string {
  if (!extracted) {
    return raw.trim()
  }
  const before = raw
    .slice(0, extracted.start)
    .replace(/\s*(?:[—–-]|URL\s*:)\s*$/i, '')
    .trimEnd()
  const after = raw
    .slice(extracted.end)
    .replace(/^\s*\(chờ dược sĩ duyệt\)\s*/i, '')
    .trim()
  return after ? `${before} ${after}`.trim() : before.trim()
}

/** Kiểm tra HTTPS, chuyển qua buildSourceLink (DailyMed), mã hoá chuẩn bằng URL và gắn #page=N cho PDF. */
function normalizeHttpsUrl(
  rawUrl: string | null,
  options: { quote?: string | null; pdfPage?: string | null },
): string | null {
  const safe = safeHttpsUrl(rawUrl)
  if (!safe) {
    return null
  }
  const built = buildSourceLink({
    urlGoc: safe,
    trichNguyenVan: options.quote ?? null,
  })
  if (!built) {
    return null
  }
  let parsed: URL
  try {
    parsed = new URL(built)
  } catch {
    return null
  }
  if (parsed.protocol !== 'https:') {
    return null
  }
  if (options.pdfPage && /\.pdf$/i.test(parsed.pathname) && !parsed.hash) {
    parsed.hash = `page=${options.pdfPage}`
  }
  return parsed.toString()
}

/** Xác định nhãn liên kết ngoài theo tên miền hoặc phần mở rộng .pdf. */
function inferLinkLabel(urlString: string): string {
  let parsed: URL
  try {
    parsed = new URL(urlString)
  } catch {
    return 'Mở trang gốc'
  }
  const host = parsed.hostname.toLowerCase()
  const path = parsed.pathname.toLowerCase()
  if (path.endsWith('.pdf')) {
    return 'Mở văn bản gốc (PDF)'
  }
  if (host.includes('ddinter')) {
    return 'Mở trang DDInter'
  }
  if (host === DAILYMED_HOST) {
    return 'Mở nhãn trên DailyMed'
  }
  if (
    (host === 'www.ncbi.nlm.nih.gov' || host === 'ncbi.nlm.nih.gov') &&
    path.startsWith('/books/')
  ) {
    return 'Mở LiverTox'
  }
  if (host === 'dav.gov.vn' || host.endsWith('.dav.gov.vn')) {
    return 'Mở trang Cục Quản lý Dược'
  }
  return 'Mở trang gốc'
}

/** Dựng URL tìm kiếm trên DailyMed cho chuỗi "Nhãn thuốc FDA: X (hoạt chất ...)" không có URL. */
function buildDailyMedSearchUrl(text: string): string | null {
  if (!/^Nhãn\s+thuốc\s+FDA\s*:/i.test(text)) {
    return null
  }
  const parenMatch = /\(([^)]+)\)/.exec(text)
  if (!parenMatch) {
    return null
  }
  const firstToken = parenMatch[1]
    .trim()
    .split(/[\s,;/]+/)[0]
    ?.replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9-]+$/g, '')
  if (!firstToken) {
    return null
  }
  const url = new URL('/dailymed/search.cfm', DAILYMED_ORIGIN)
  url.searchParams.set('labeltype', 'all')
  url.searchParams.set('query', firstToken)
  return url.toString()
}

const DDINTER_CANONICAL_KEYS: Readonly<Record<string, string>> = {
  'cơ chế': 'Cơ chế',
  'hậu quả': 'Hậu quả',
  'xử trí': 'Xử trí',
  'tài liệu': 'Tài liệu',
  url: 'URL',
}

/** Phân tích dạng 1: khối DDInter nhiều dòng gồm Cơ chế, Hậu quả, Xử trí, Tài liệu, URL. */
function parseStructuredDdinter(
  raw: string,
  extractedUrl: ExtractedUrl | null,
  pendingReview: boolean,
): ParsedDocumentEvidence | null {
  if (!/^DDInter\b/i.test(raw) || !/\r?\n/.test(raw)) {
    return null
  }
  if (!/^\s*(?:Cơ chế|Hậu quả|Xử trí|Tài liệu|URL)\s*:/im.test(raw)) {
    return null
  }

  const lines = raw.split(/\r?\n/)
  const headerLine = (lines[0] ?? '').trim()
  const fields: { key: string; value: string }[] = []
  const extraLines: string[] = []

  for (let i = 1; i < lines.length; i += 1) {
    const line = lines[i]
    const fieldMatch = /^\s*(Cơ chế|Hậu quả|Xử trí|Tài liệu|URL)\s*:\s*(.*)$/i.exec(line)
    if (fieldMatch) {
      const canonical = DDINTER_CANONICAL_KEYS[fieldMatch[1].toLowerCase()] ?? fieldMatch[1]
      fields.push({ key: canonical, value: fieldMatch[2].trim() })
    } else if (fields.length > 0) {
      const trimmedLine = line.trim()
      if (trimmedLine) {
        fields[fields.length - 1].value = fields[fields.length - 1].value
          ? `${fields[fields.length - 1].value}\n${trimmedLine}`
          : trimmedLine
      }
    } else if (line.trim()) {
      extraLines.push(line.trim())
    }
  }

  const headerParts = headerLine
    .split(';')
    .map((part) => part.trim())
    .filter(Boolean)
  const pairPart = headerParts.find((part) => part.includes('×')) ?? null
  const severityRaw = headerParts.find((part) => /^mức\s+/i.test(part)) ?? null
  const severityPart = severityRaw ? severityRaw.replace(/\s*\([^)]*\)\s*$/, '').trim() : null
  const title = ['DDInter', pairPart, severityPart].filter(Boolean).join(' · ')

  const sections: DocumentEvidenceSection[] = []
  const valueByKey = new Map<string, string>()

  for (const field of fields) {
    valueByKey.set(field.key, field.value)
    if (field.key === 'Cơ chế' || field.key === 'Hậu quả' || field.key === 'Xử trí') {
      const isMissing = !field.value || /^thiếu$/i.test(field.value.trim())
      sections.push({
        label: field.key,
        text: isMissing ? MISSING_LABEL : field.value.trim(),
      })
    }
  }

  const sourceMeta = [headerLine, ...extraLines].filter(Boolean).join('\n')
  if (sourceMeta) {
    sections.push({ label: 'Nguồn', text: sourceMeta })
  }

  const pickNonMissing = (key: string): string | null => {
    const val = valueByKey.get(key)?.trim() ?? ''
    if (!val || /^thiếu$/i.test(val)) {
      return null
    }
    return val
  }

  const summary =
    pickNonMissing('Hậu quả') ??
    pickNonMissing('Xử trí') ??
    pickNonMissing('Cơ chế') ??
    (sections.length > 0 ? MISSING_LABEL : null)

  const references = splitDocumentReferences(valueByKey.get('Tài liệu'))
  const urlFieldRaw = valueByKey.get('URL')?.trim() ?? null
  const candidateUrl = urlFieldRaw
    ? (extractLastUrl(urlFieldRaw)?.rawUrl ?? urlFieldRaw)
    : (extractedUrl?.rawUrl ?? null)
  const url = normalizeHttpsUrl(candidateUrl, {})
  const linkLabel = url ? inferLinkLabel(url) : null

  return {
    title,
    summary,
    sections,
    references,
    url,
    linkLabel,
    pendingReview,
  }
}

const ROUTE_LABELS: Readonly<Record<string, string>> = {
  ORAL: 'uống',
  INTRAVENOUS: 'tĩnh mạch',
  INTRAMUSCULAR: 'tiêm bắp',
  SUBCUTANEOUS: 'dưới da',
  INTRATHECAL: 'nội tuỷ mạc',
}

/** Đổi địa chỉ DDInter đã hỏng sang trang thuốc còn chạy và bỏ chữ nội bộ khỏi căn cứ. */
function normalizeEvidenceText(text: string): string {
  return text
    .replace(/\/server\/interact-with-dis\/(DDInter\d+)/g, '/server/drug-detail/$1')
    .replace(/chờ Claude kiểm/gi, 'chờ kiểm')
    .replace(/^(.+?) \(route_goc=\[([^\]]+)\]\)/, (_match, drug: string, routes: string) => {
      const names = routes.split(',').map((route) => ROUTE_LABELS[route.trim()] ?? route.trim())
      return `${drug} · đường dùng: ${names.join(', ')} (nhãn FDA)`
    })
}

/**
 * Phân tách chuỗi mô tả căn cứ `loai_ma === 'tai_lieu'` thành tiêu đề ngắn, tóm tắt,
 * các mục chi tiết, danh sách tài liệu tham khảo và liên kết HTTPS tới trang gốc.
 * Giữ nguyên văn bản nguồn, không chạy qua formatClinicalText.
 */
export function parseDocumentEvidence(moTa: string): ParsedDocumentEvidence {
  const raw = normalizeEvidenceText((moTa ?? '').trim())
  if (!raw) {
    return {
      title: '',
      summary: null,
      sections: [],
      references: [],
      url: null,
      linkLabel: null,
      pendingReview: false,
    }
  }

  const pendingReview = /chờ dược sĩ duyệt/i.test(raw)
  const extractedUrl = extractLastUrl(raw)

  // Dạng 1: DDInter có cấu trúc nhiều dòng
  const ddinterStructured = parseStructuredDdinter(raw, extractedUrl, pendingReview)
  if (ddinterStructured) {
    return ddinterStructured
  }

  const textWithoutUrl = stripUrlTail(raw, extractedUrl)
  const strippedPrefix = textWithoutUrl.replace(/^\s*\[[^\]]+\]\s*/, '').trim()

  // Dạng 5: DDInter một dòng (tương tác thuốc – bệnh)
  if (/^DDInter\b/i.test(strippedPrefix)) {
    const dashMatch = /\s+[—–]\s+/.exec(strippedPrefix)
    if (dashMatch) {
      const headerPart = strippedPrefix.slice(0, dashMatch.index).trim()
      const bodyPart = strippedPrefix.slice(dashMatch.index + dashMatch[0].length).trim()
      const sections: DocumentEvidenceSection[] = []
      if (bodyPart) {
        sections.push({ label: 'Nội dung', text: bodyPart })
      }
      if (headerPart) {
        sections.push({ label: 'Nguồn', text: headerPart })
      }
      const url = normalizeHttpsUrl(extractedUrl?.rawUrl ?? null, {})
      return {
        title: 'DDInter · tương tác thuốc – bệnh',
        summary: bodyPart || null,
        sections,
        references: [],
        url,
        linkLabel: url ? inferLinkLabel(url) : null,
        pendingReview,
      }
    }
  }

  // Dạng 2: Nhãn FDA / DailyMed (có thể có tiền tố [BL01_...] hoặc [hoat_chat|...])
  const fdaLabelMatch = /^Nhãn\s+FDA\s+([^:]+):\s*([\s\S]*)$/i.exec(strippedPrefix)
  const setIdMatch = !fdaLabelMatch
    ? /^([^:]+?)\s*\(set_id\s*=[^)]*\)\s*:\s*([\s\S]*)$/i.exec(strippedPrefix)
    : null
  if (fdaLabelMatch || setIdMatch) {
    const rawDrugName = (fdaLabelMatch ? fdaLabelMatch[1] : setIdMatch![1])
      .replace(/\s*\(set_id\s*=[^)]*\)/gi, '')
      .trim()
    const body = (fdaLabelMatch ? fdaLabelMatch[2] : setIdMatch![2]).trim()
    const quote = unwrapQuotes(body)
    const url = normalizeHttpsUrl(extractedUrl?.rawUrl ?? null, { quote })
    return {
      title: rawDrugName ? `Nhãn FDA · ${rawDrugName}` : 'Nhãn FDA',
      summary: quote || null,
      sections: quote ? [{ label: 'Trích nguồn', text: quote }] : [],
      references: [],
      url,
      linkLabel: url ? inferLinkLabel(url) : null,
      pendingReview,
    }
  }

  // Dạng 4: LiverTox
  const liverToxMatch = /^LiverTox(?:\s+chương)?\s+([^:]+):\s*([\s\S]*)$/i.exec(strippedPrefix)
  if (liverToxMatch) {
    const chapter = liverToxMatch[1].trim()
    const quote = unwrapQuotes(liverToxMatch[2].trim())
    const url = normalizeHttpsUrl(extractedUrl?.rawUrl ?? null, {})
    const inferred = url ? inferLinkLabel(url) : null
    return {
      title: `LiverTox · ${chapter}`,
      summary: quote || null,
      sections: quote ? [{ label: 'Trích nguồn', text: quote }] : [],
      references: [],
      url,
      linkLabel: inferred === 'Mở trang gốc' ? 'Mở LiverTox' : inferred,
      pendingReview,
    }
  }

  // Dạng 6: Cục Quản lý Dược (DAV)
  const davMatch = /^DAV(?:\s+([^:]+))?:\s*([\s\S]*)$/i.exec(strippedPrefix)
  if (davMatch) {
    const subtopic = (davMatch[1] ?? '').trim()
    const body = davMatch[2].trim()
    const url = normalizeHttpsUrl(extractedUrl?.rawUrl ?? null, {})
    return {
      title: subtopic ? `Cục Quản lý Dược · ${subtopic}` : 'Cục Quản lý Dược',
      summary: body || null,
      sections: body ? [{ label: 'Nội dung', text: body }] : [],
      references: [],
      url,
      linkLabel: url ? inferLinkLabel(url) : null,
      pendingReview,
    }
  }

  // Dạng 3: Quyết định / văn bản PDF có số trang (ví dụ QĐ 5631/QĐ-BYT (bản sao thứ cấp), trang 18: ...)
  const colonIdx = strippedPrefix.indexOf(':')
  if (colonIdx > 0) {
    const header = strippedPrefix.slice(0, colonIdx).trim()
    const body = strippedPrefix.slice(colonIdx + 1).trim()
    const isPdfUrl = Boolean(extractedUrl?.rawUrl && /\.pdf(?:[?#]|$)/i.test(extractedUrl.rawUrl))
    const isDecisionHeader =
      /^(?:QĐ|Quyết định|Thông tư|TT)\s+/i.test(header) ||
      (isPdfUrl && /\btrang\s+\d+\b/i.test(header))
    if (isDecisionHeader) {
      const pageMatch = /,?\s*trang\s+(\d+)\b/i.exec(header)
      const pdfPage = pageMatch?.[1] ?? null
      const docName = header
        .replace(/\s*\([^)]*\)/g, '')
        .replace(/,?\s*trang\s+\d+.*$/i, '')
        .trim()
      const sections: DocumentEvidenceSection[] = []
      if (body) {
        sections.push({ label: 'Nội dung', text: body })
      }
      sections.push({ label: 'Nguồn', text: header })
      const url = normalizeHttpsUrl(extractedUrl?.rawUrl ?? null, { pdfPage })
      return {
        title: pdfPage ? `${docName} · trang ${pdfPage}` : docName,
        summary: body || null,
        sections,
        references: [],
        url,
        linkLabel: url ? inferLinkLabel(url) : null,
        pendingReview,
      }
    }
  }

  // Dạng 7: còn lại (không khớp mẫu riêng hoặc không có URL)
  const content = extractedUrl ? textWithoutUrl : raw
  const cleanTitleSource = content
    .replace(/^\s*\[[^\]]+\]\s*/, '')
    .replace(/\s*\(set_id\s*=[^)]*\)/gi, '')
    .trim()
  const titleSource = cleanTitleSource || content
  const isTruncated = titleSource.length > MAX_FALLBACK_TITLE_LEN
  const title = isTruncated
    ? `${titleSource.slice(0, MAX_FALLBACK_TITLE_LEN).trimEnd()}…`
    : titleSource
  const sections: DocumentEvidenceSection[] =
    isTruncated || titleSource !== content ? [{ label: 'Nội dung', text: content }] : []

  let url: string | null = null
  let linkLabel: string | null = null
  if (extractedUrl) {
    url = normalizeHttpsUrl(extractedUrl.rawUrl, {})
    linkLabel = url ? inferLinkLabel(url) : null
  } else {
    const searchUrl = buildDailyMedSearchUrl(titleSource)
    if (searchUrl) {
      url = searchUrl
      linkLabel = 'Tìm nhãn trên DailyMed'
    }
  }

  return {
    title,
    summary: null,
    sections,
    references: [],
    url,
    linkLabel,
    pendingReview,
  }
}
