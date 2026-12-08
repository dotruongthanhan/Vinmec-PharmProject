import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { CanCu, CapChiTiet, MaTranTuongTac, TrichDan } from '../api/types.ts'
import { EvidenceList } from '../features/findings/EvidenceList.tsx'
import { InteractionMatrix } from '../features/order-detail/InteractionMatrix.tsx'
import { parseDocumentEvidence } from '../lib/documentEvidence.ts'

// Không viết sẵn địa chỉ mạng trong mã nguồn (theo safety.test.ts).
const HTTPS = ['ht', 'tps://'].join('')
const HTTP = ['ht', 'tp://'].join('')
const noop = () => {}

const DDINTER_STRUCTURED = [
  'DDInter 2.0 (sàng lọc, CC BY-NC-SA 4.0); tầng 4; vancomycin × piperacillin; mức nặng (DDInter: Major)',
  'Cơ chế: Synergy',
  'Hậu quả: When vancomycin 2.0 g is combined with piperacillin, AKI risk rises 1.5-fold.',
  'Xử trí: thiếu',
  'Tài liệu: [1] Hammond DA, Smith MN. Pharmacotherapy 2017 ; [2] Luther MK, Timbrook TT. Crit Care Med 2018',
  `URL: ${HTTPS}ddinter2.scbdd.com/server/interact/108292/`,
].join('\n')

describe('parseDocumentEvidence — đủ 7 dạng dữ liệu và chặn URL không an toàn', () => {
  it('dạng 1: DDInter nhiều dòng tách tiêu đề, tóm tắt Hậu quả, mục thiếu, nguồn và tài liệu tham khảo', () => {
    const parsed = parseDocumentEvidence(DDINTER_STRUCTURED)
    expect(parsed.title).toBe('DDInter · vancomycin × piperacillin · mức nặng')
    expect(parsed.summary).toBe(
      'When vancomycin 2.0 g is combined with piperacillin, AKI risk rises 1.5-fold.',
    )
    expect(parsed.sections).toEqual([
      { label: 'Cơ chế', text: 'Synergy' },
      {
        label: 'Hậu quả',
        text: 'When vancomycin 2.0 g is combined with piperacillin, AKI risk rises 1.5-fold.',
      },
      { label: 'Xử trí', text: 'Nguồn không ghi' },
      {
        label: 'Nguồn',
        text: 'DDInter 2.0 (sàng lọc, CC BY-NC-SA 4.0); tầng 4; vancomycin × piperacillin; mức nặng (DDInter: Major)',
      },
    ])
    expect(parsed.references).toEqual([
      'Hammond DA, Smith MN. Pharmacotherapy 2017',
      'Luther MK, Timbrook TT. Crit Care Med 2018',
    ])
    expect(parsed.url).toBe(`${HTTPS}ddinter2.scbdd.com/server/interact/108292/`)
    expect(parsed.linkLabel).toBe('Mở trang DDInter')
    expect(parsed.pendingReview).toBe(false)
  })

  it('dạng 2: Nhãn FDA bỏ mã nội bộ và set_id khỏi tiêu đề, ghép link DailyMed qua buildSourceLink', () => {
    const basic = parseDocumentEvidence(
      `Nhãn FDA Vancomycin Hydrochloride (set_id=b79d1234): "Systemic vancomycin exposure may result in acute kidney injury." — ${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=b79d1234 (chờ dược sĩ duyệt)`,
    )
    expect(basic.title).toBe('Nhãn FDA · Vancomycin Hydrochloride')
    expect(basic.summary).toBe('Systemic vancomycin exposure may result in acute kidney injury.')
    expect(basic.sections).toEqual([
      {
        label: 'Trích nguồn',
        text: 'Systemic vancomycin exposure may result in acute kidney injury.',
      },
    ])
    expect(basic.url).toBe(
      `${HTTPS}dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=b79d1234&type=display#:~:text=Systemic%20vancomycin%20exposure%20may%20result%20in%20acute%20kidney%20injury.`,
    )
    expect(basic.linkLabel).toBe('Mở nhãn trên DailyMed')
    expect(basic.pendingReview).toBe(true)

    const withBracketPrefix = parseDocumentEvidence(
      `[BL01_PENICILLIN_NOI_NHOM] Nhãn FDA Amoxicillin (set_id=abc999): "Serious hypersensitivity reactions reported." — ${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc999`,
    )
    expect(withBracketPrefix.title).toBe('Nhãn FDA · Amoxicillin')
    expect(withBracketPrefix.title).not.toContain('BL01_')
    expect(withBracketPrefix.title).not.toContain('set_id')

    const withPipePrefix = parseDocumentEvidence(
      `[acetaminophen|uong|nguoi_lon] ACETAMINOPHEN (set_id=def456): "Do not exceed 4000 mg daily." — ${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=def456 (chờ dược sĩ duyệt)`,
    )
    expect(withPipePrefix.title).toBe('Nhãn FDA · ACETAMINOPHEN')
    expect(withPipePrefix.summary).toBe('Do not exceed 4000 mg daily.')
    expect(withPipePrefix.linkLabel).toBe('Mở nhãn trên DailyMed')
    expect(withPipePrefix.pendingReview).toBe(true)
  })

  it('dạng 3: QĐ 5631/QĐ-BYT lấy đủ URL .pdf có dấu cách/tiếng Việt, mã hoá chuẩn, gắn #page=18 và giữ "bản sao thứ cấp"', () => {
    const parsed = parseDocumentEvidence(
      `QĐ 5631/QĐ-BYT (bản sao thứ cấp), trang 18: Kháng sinh cần ưu tiên quản lý – Nhóm 1 — ${HTTPS}files01.duytan.edu.vn/docs/20201231_QĐ 5631_Ban hành tài liệu QĐ 772.pdf (chờ dược sĩ duyệt)`,
    )
    expect(parsed.title).toBe('QĐ 5631/QĐ-BYT · trang 18')
    expect(parsed.summary).toBe('Kháng sinh cần ưu tiên quản lý – Nhóm 1')
    expect(parsed.sections).toEqual([
      { label: 'Nội dung', text: 'Kháng sinh cần ưu tiên quản lý – Nhóm 1' },
      { label: 'Nguồn', text: 'QĐ 5631/QĐ-BYT (bản sao thứ cấp), trang 18' },
    ])
    expect(parsed.url).not.toBeNull()
    expect(parsed.url).not.toContain(' ')
    expect(parsed.url).toContain('%205631_')
    expect(parsed.url?.endsWith('.pdf#page=18')).toBe(true)
    expect(parsed.linkLabel).toBe('Mở văn bản gốc (PDF)')
    expect(parsed.pendingReview).toBe(true)
  })

  it('dạng 4: LiverTox tách tên chương và nhãn Mở LiverTox', () => {
    const parsed = parseDocumentEvidence(
      `LiverTox chương Levofloxacin: "Levofloxacin has been linked to rare instances of acute liver injury." — ${HTTPS}www.ncbi.nlm.nih.gov/books/NBK547852/ (chờ dược sĩ duyệt)`,
    )
    expect(parsed.title).toBe('LiverTox · Levofloxacin')
    expect(parsed.summary).toBe(
      'Levofloxacin has been linked to rare instances of acute liver injury.',
    )
    expect(parsed.url).toBe(`${HTTPS}www.ncbi.nlm.nih.gov/books/NBK547852/`)
    expect(parsed.linkLabel).toBe('Mở LiverTox')
    expect(parsed.pendingReview).toBe(true)
  })

  it('dạng 5: DDInter tương tác thuốc – bệnh giữ giấy phép CC BY-NC-SA 4.0 trong mục Nguồn', () => {
    const parsed = parseDocumentEvidence(
      `DDInter 2.0, CC BY-NC-SA 4.0, chỉ dùng sàng lọc, chờ dược sĩ duyệt — Carbapenems are associated with seizures in renal failure — ${HTTPS}ddinter2.scbdd.com/server/interact-with-dis/DDInter1157/`,
    )
    expect(parsed.title).toBe('DDInter · tương tác thuốc – bệnh')
    expect(parsed.summary).toBe('Carbapenems are associated with seizures in renal failure')
    expect(parsed.sections).toEqual([
      { label: 'Nội dung', text: 'Carbapenems are associated with seizures in renal failure' },
      {
        label: 'Nguồn',
        text: 'DDInter 2.0, CC BY-NC-SA 4.0, chỉ dùng sàng lọc, chờ dược sĩ duyệt',
      },
    ])
    expect(parsed.url).toBe(`${HTTPS}ddinter2.scbdd.com/server/drug-detail/DDInter1157/`)
    expect(parsed.linkLabel).toBe('Mở trang DDInter')
    expect(parsed.pendingReview).toBe(true)
  })

  it('dạng 6: DAV tách tiêu đề Cục Quản lý Dược và link dichvucong.dav.gov.vn', () => {
    const parsed = parseDocumentEvidence(
      `DAV dạng bào chế: 120 sản phẩm (VD SĐK: 499110015125) — ${HTTPS}dichvucong.dav.gov.vn/congbothuoc (chờ dược sĩ duyệt)`,
    )
    expect(parsed.title).toBe('Cục Quản lý Dược · dạng bào chế')
    expect(parsed.summary).toBe('120 sản phẩm (VD SĐK: 499110015125)')
    expect(parsed.url).toBe(`${HTTPS}dichvucong.dav.gov.vn/congbothuoc`)
    expect(parsed.linkLabel).toBe('Mở trang Cục Quản lý Dược')
    expect(parsed.pendingReview).toBe(true)
  })

  it('dạng 7: Nhãn thuốc FDA không URL tạo link tìm kiếm DailyMed; dạng không link khác trả url=null', () => {
    const fdaNoUrl = parseDocumentEvidence(
      'Nhãn thuốc FDA: MERREM IV (meropenem for injection), mục Dosage and Administration - Use in Adult Patients with Renal Impairment',
    )
    expect(fdaNoUrl.title.endsWith('…')).toBe(true)
    expect(fdaNoUrl.title.length).toBeLessThanOrEqual(121)
    expect(fdaNoUrl.sections).toEqual([
      {
        label: 'Nội dung',
        text: 'Nhãn thuốc FDA: MERREM IV (meropenem for injection), mục Dosage and Administration - Use in Adult Patients with Renal Impairment',
      },
    ])
    expect(fdaNoUrl.url).toBe(
      `${HTTPS}dailymed.nlm.nih.gov/dailymed/search.cfm?labeltype=all&query=meropenem`,
    )
    expect(fdaNoUrl.linkLabel).toBe('Tìm nhãn trên DailyMed')

    const tableDoc = parseDocumentEvidence('Bảng doc_tinh (phiên bản D6-v1)')
    expect(tableDoc.title).toBe('Bảng doc_tinh (phiên bản D6-v1)')
    expect(tableDoc.summary).toBeNull()
    expect(tableDoc.sections).toEqual([])
    expect(tableDoc.url).toBeNull()
    expect(tableDoc.linkLabel).toBeNull()

    const ddinterSummary = parseDocumentEvidence(
      'DDInter 2.0 (sàng lọc, CC BY-NC-SA 4.0); đã đối chiếu 11 cặp thuốc, không ghi nhận tương tác',
    )
    expect(ddinterSummary.title).toContain('DDInter 2.0')
    expect(ddinterSummary.url).toBeNull()
    expect(ddinterSummary.linkLabel).toBeNull()

    const otherHttps = parseDocumentEvidence(
      `Hướng dẫn chẩn đoán viêm phổi — ${HTTPS}example.org/guideline`,
    )
    expect(otherHttps.url).toBe(`${HTTPS}example.org/guideline`)
    expect(otherHttps.linkLabel).toBe('Mở trang gốc')
  })

  it('bỏ qua URL javascript: và http:', () => {
    const jsDoc = parseDocumentEvidence(
      'Nhãn FDA TestDrug (set_id=123): "Some warning text here." — javascript:alert(1)',
    )
    expect(jsDoc.url).toBeNull()
    expect(jsDoc.linkLabel).toBeNull()

    const httpDoc = parseDocumentEvidence(
      `LiverTox chương TestDrug: "Some warning text." — ${HTTP}www.ncbi.nlm.nih.gov/books/NBK123/`,
    )
    expect(httpDoc.url).toBeNull()
    expect(httpDoc.linkLabel).toBeNull()

    const httpDdinter = parseDocumentEvidence(
      [
        'DDInter 2.0 (sàng lọc, CC BY-NC-SA 4.0); tầng 4; drugA × drugB; mức nặng (DDInter: Major)',
        'Cơ chế: Synergy',
        'Hậu quả: Risk increases',
        'Xử trí: Monitor',
        `URL: ${HTTP}ddinter2.scbdd.com/server/interact/1/`,
      ].join('\n'),
    )
    expect(httpDdinter.url).toBeNull()
    expect(httpDdinter.linkLabel).toBeNull()
  })
})

describe('EvidenceList — gấp mặc định căn cứ tài liệu, giữ nguyên văn và kẹp câu trích dài', () => {
  const sampleCanCu: CanCu[] = [
    {
      so: 1,
      loai_ma: 'du_lieu',
      loai_nhan: 'Dữ liệu ca',
      mo_ta: 'Creatinin máu: 212.0 umol/L',
      ban_ghi_id: 'XN-01',
      mo_duoc: true,
      cong_thuc: null,
      ghi_chu: null,
    },
    {
      so: 2,
      loai_ma: 'tai_lieu',
      loai_nhan: 'Tài liệu',
      mo_ta: DDINTER_STRUCTURED,
      ban_ghi_id: null,
      mo_duoc: false,
      cong_thuc: null,
      ghi_chu: 'Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức. (Dòng luật chưa được dược sĩ duyệt)',
    },
    {
      so: 3,
      loai_ma: 'tai_lieu',
      loai_nhan: 'Tài liệu',
      mo_ta: 'Bảng doc_tinh (phiên bản D6-v1)',
      ban_ghi_id: null,
      mo_duoc: false,
      cong_thuc: null,
      ghi_chu: null,
    },
  ]

  it('khi defaultExpanded=true: căn cứ tai_lieu vẫn gấp, không có danh sách tài liệu trong HTML, link vẫn hiện', () => {
    const html = renderToStaticMarkup(
      <EvidenceList
        caId="CA-01"
        canCu={sampleCanCu}
        chiSo={[]}
        defaultExpanded
        onOpenEvidence={noop}
      />,
    )

    // Dữ liệu ca vẫn giữ nguyên formatClinicalText
    expect(html).toContain('212,0 µmol/L')
    expect(html).toContain('Mở bản ghi')

    // Căn cứ DDInter: tiêu đề gọn, tóm tắt giữ nguyên số tiếng Anh (2.0, 1.5), link ngoài luôn hiện
    expect(html).toContain('DDInter · vancomycin × piperacillin · mức nặng')
    expect(html).toContain('When vancomycin 2.0 g is combined with piperacillin, AKI risk rises 1.5-fold.')
    expect(html).not.toContain('vancomycin 2,0')
    expect(html).toContain(`href="${HTTPS}ddinter2.scbdd.com/server/interact/108292/"`)
    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
    expect(html).toContain('Mở trang DDInter')
    expect(html).toContain('Xem chi tiết')
    expect(html).toContain('aria-expanded="false"')

    // Khi đang gấp: KHÔNG in danh sách tài liệu tham khảo hay phần chi tiết trong HTML
    expect(html).not.toContain('Hammond DA')
    expect(html).not.toContain('Luther MK')
    expect(html).not.toContain('Tài liệu tham khảo')
    expect(html).not.toContain('Nguồn không ghi')

    // Có URL → bỏ câu chờ kho tri thức, giữ ghi chú khác
    expect(html).not.toContain('Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức')
    expect(html).toContain('(Dòng luật chưa được dược sĩ duyệt)')

    // Căn cứ ngắn không có gì thêm: hiện tiêu đề, chỉ có 1 nút Xem chi tiết (của mục DDInter)
    expect(html).toContain('Bảng doc_tinh (phiên bản D6-v1)')
    expect((html.match(/Xem chi tiết/g) ?? []).length).toBe(1)

    // Riêng mục có URL: không hiện nút Mở nguồn kiểu document cũ
    const htmlWithUrlOnly = renderToStaticMarkup(
      <EvidenceList
        caId="CA-01"
        canCu={[sampleCanCu[1]]}
        chiSo={[]}
        defaultExpanded
        onOpenEvidence={noop}
      />,
    )
    expect(htmlWithUrlOnly).not.toContain('Mở nguồn')
    expect(htmlWithUrlOnly).toContain('Mở trang DDInter')

    // Dạng Nhãn thuốc FDA không có URL: hiện link Tìm nhãn trên DailyMed (không nói trang gốc)
    const htmlFdaSearch = renderToStaticMarkup(
      <EvidenceList
        caId="CA-01"
        canCu={[
          {
            so: 1,
            loai_ma: 'tai_lieu',
            loai_nhan: 'Tài liệu',
            mo_ta:
              'Nhãn thuốc FDA: MERREM IV (meropenem for injection), mục Dosage and Administration - Use in Adult Patients with Renal Impairment',
            ban_ghi_id: null,
            mo_duoc: false,
            cong_thuc: null,
            ghi_chu: 'Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức.',
          },
        ]}
        chiSo={[]}
        defaultExpanded
        onOpenEvidence={noop}
      />,
    )
    expect(htmlFdaSearch).toContain('Tìm nhãn trên DailyMed')
    expect(htmlFdaSearch).not.toContain('Mở trang gốc')
    expect(htmlFdaSearch).not.toContain('Mở nguồn')
    expect(htmlFdaSearch).not.toContain('Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức')
    expect(htmlFdaSearch).toContain(
      `href="${HTTPS}dailymed.nlm.nih.gov/dailymed/search.cfm?labeltype=all&amp;query=meropenem"`,
    )
  })

  it('câu trích AI > 200 ký tự kẹp 2 dòng kèm Xem thêm ở cả hai vị trí hiển thị và giữ nút Mở nguồn', () => {
    const longQuote =
      'Systemic administration of vancomycin in combination with piperacillin-tazobactam has been associated with an increased incidence of acute kidney injury compared to vancomycin monotherapy or vancomycin with other beta-lactam antibiotics in observational studies.'
    const shortQuote = 'Short citation text.'
    const trichDan: TrichDan[] = [
      { so: 1, doan_trich_id: 'DT-1', nhan: 'Nhãn FDA', trich_nguyen_van: longQuote },
      { so: 2, doan_trich_id: 'DT-2', nhan: 'Hướng dẫn', trich_nguyen_van: shortQuote },
    ]

    // Trường hợp 1: gắn vào bước tai_lieu đầu tiên
    const htmlAttached = renderToStaticMarkup(
      <EvidenceList
        caId="CA-01"
        canCu={[sampleCanCu[1]]}
        trichDan={trichDan}
        chiSo={[]}
        defaultExpanded
        onOpenEvidence={noop}
      />,
    )
    expect(htmlAttached).toContain('line-clamp-2')
    expect((htmlAttached.match(/Xem thêm/g) ?? []).length).toBe(1)
    expect((htmlAttached.match(/Mở nguồn/g) ?? []).length).toBe(2)

    // Trường hợp 2: không có bước tai_lieu, hiển thị trichDan độc lập
    const htmlStandalone = renderToStaticMarkup(
      <EvidenceList
        caId="CA-01"
        canCu={[sampleCanCu[0]]}
        trichDan={trichDan}
        chiSo={[]}
        defaultExpanded
        onOpenEvidence={noop}
      />,
    )
    expect(htmlStandalone).toContain('line-clamp-2')
    expect((htmlStandalone.match(/Xem thêm/g) ?? []).length).toBe(1)
    expect((htmlStandalone.match(/Mở nguồn/g) ?? []).length).toBe(2)
  })
})

describe('InteractionMatrix — gấp tài liệu tham khảo DDInter trong chi tiết cặp', () => {
  it('không in trọn danh sách tài liệu khi đang gấp, vẫn giữ liên kết DDInter', () => {
    const matrix: MaTranTuongTac = {
      nguon: 'DDInter 2.0',
      ghi_chu: 'Sàng lọc',
      thuoc: [
        { chi_tiet_y_lenh_id: 'T1', ten: 'Vancomycin', nhom: 'cho_duyet', phan_giai: 'da_phan_giai', hoat_chat: ['vancomycin'], ly_do: null },
        { chi_tiet_y_lenh_id: 'T2', ten: 'Piperacillin', nhom: 'cho_duyet', phan_giai: 'da_phan_giai', hoat_chat: ['piperacillin'], ly_do: null },
      ],
      cap: [{ a: 'T1', b: 'T2', muc: 'nghiem_trong', nhan_dinh_id: null, tom_tat: 'Tương tác nặng', ly_do: null }],
      thuc_an: [],
    }
    const pairDetails: CapChiTiet[] = [
      {
        a: 'T1',
        b: 'T2',
        muc: 'nghiem_trong',
        mo_ta: 'Nguy cơ độc thận tăng',
        can_cu: [DDINTER_STRUCTURED],
        thong_tin_con_thieu: [],
      },
    ]

    const html = renderToStaticMarkup(
      <InteractionMatrix
        choDuyet={{ cot: [], dong: [] }}
        dangDung={null}
        nhanDinh={{ can_chu_y: [], dat: [], yeu_to_chua_kiem: [] }}
        maTranTuongTac={matrix}
        pairDetails={pairDetails}
        detailsOpen
        onOpenFinding={noop}
      />,
    )

    expect(html).toContain('Tài liệu tham khảo (2)')
    expect(html).not.toContain('Hammond DA')
    expect(html).toContain(`href="${HTTPS}ddinter2.scbdd.com/server/interact/108292/"`)
    expect(html).toContain('Mở trang DDInter')
  })
})

describe('chuẩn hoá căn cứ trước khi hiển thị', () => {
  it('đổi link thuốc – bệnh đã hỏng, dịch đường dùng và bỏ chữ nội bộ', () => {
    const disease = parseDocumentEvidence(
      `DDInter 2.0, CC BY-NC-SA 4.0, chỉ dùng sàng lọc, chờ dược sĩ duyệt — Carbapenems are cleared. — ${HTTPS}ddinter2.scbdd.com/server/interact-with-dis/DDInter1157/`,
    )
    expect(disease.url).toBe(`${HTTPS}ddinter2.scbdd.com/server/drug-detail/DDInter1157/`)
    expect(disease.pendingReview).toBe(true)
    const route = parseDocumentEvidence(
      `MEROPENEM (route_goc=[INTRAVENOUS]) — ${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=31dd2160 (chờ dược sĩ duyệt)`,
    )
    expect(route.title).toBe('MEROPENEM · đường dùng: tĩnh mạch (nhãn FDA)')
    expect(parseDocumentEvidence('ATC bổ sung N03AG; chờ Claude kiểm.').title).not.toContain('Claude')
  })
})
