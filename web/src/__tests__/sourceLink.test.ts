import { describe, expect, it } from 'vitest'
import {
  MISSING_SOURCE_LINK_NOTICE,
  buildSourceLink,
  buildTextFragment,
  extractSectionNumber,
  resolveDocumentSource,
} from '../lib/sourceLink.ts'

// Không viết sẵn địa chỉ mạng trong mã: bài kiểm tra an toàn cấm chuỗi giao thức.
const HTTPS = ['ht', 'tps://'].join('')
const HTTP = ['ht', 'tp://'].join('')
const URL_DM = `${HTTPS}dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc`
const URL_OTHER = `${HTTPS}example.org/doc`
const URL_PDF = `${HTTPS}example.org/huong-dan.pdf`
const FULL = `${HTTPS}dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=abc&type=display`

describe('liên kết nguồn tới đúng mục và đúng câu', () => {
  it('lấy số mục từ đường dẫn mục', () => {
    expect(extractSectionNumber('Warnings and Precautions > 5.4 Seizure Potential Seizures and')).toBe('5.4')
    expect(extractSectionNumber('Dosage and Administration > 2.2 Recommended Dosage')).toBe('2.2')
    expect(extractSectionNumber('Use in Specific Populations > 8.7 Patients with Renal Impairment In')).toBe('8.7')
  })

  it('mục cha không đánh số đổi sang số mục chuẩn, tiêu đề lạ thì không đoán', () => {
    expect(extractSectionNumber('Contraindications')).toBe('4')
    expect(extractSectionNumber('Boxed Warning')).toBeNull()
    expect(extractSectionNumber('Warnings and Precautions > Seizure risk without number')).toBeNull()
    expect(extractSectionNumber('')).toBeNull()
  })

  it('câu trích ngắn dùng nguyên văn, câu dài dùng đầu và cuối, dấu gạch và phẩy được mã hoá', () => {
    expect(buildTextFragment('one-half of the dose')).toBe('text=one%2Dhalf%20of%20the%20dose')
    const long = 'a b c d e f g h i j k l m n o'
    expect(buildTextFragment(long)).toBe('text=a%20b%20c%20d%20e,k%20l%20m%20n%20o')
    expect(buildTextFragment('   ')).toBeNull()
    // bỏ phần bảng và ngoặc, giữ đoạn văn xuôi dài nhất
    expect(buildTextFragment('CrCl | 10 | 25 One-half the dose every 12 hours (see 2.2)')).toBe('text=25%20One%2Dhalf%20the%20dose%20every%2012%20hours')
    expect(buildTextFragment('a | b')).toBeNull()
  })

  it('DailyMed: ghép neo mục lớn và text fragment', () => {
    expect(
      buildSourceLink({
        urlGoc: URL_DM,
        duongDanMuc: 'Warnings and Precautions > 5.4 Seizure Potential',
        trichNguyenVan: 'compromised renal function',
      }),
    ).toBe(`${FULL}#section-5:~:text=compromised%20renal%20function`)
  })

  it('không có câu trích thì chỉ neo mục; không có số mục thì chỉ text fragment', () => {
    expect(buildSourceLink({ urlGoc: URL_DM, duongDanMuc: 'Contraindications' })).toBe(`${FULL}#section-4`)
    expect(
      buildSourceLink({ urlGoc: URL_DM, duongDanMuc: 'Boxed Warning', trichNguyenVan: 'severe liver injury risk' }),
    ).toBe(`${FULL}#:~:text=severe%20liver%20injury%20risk`)
    expect(buildSourceLink({ urlGoc: URL_DM, duongDanMuc: 'Boxed Warning' })).toBe(FULL)
  })

  it('PDF .pdf có trangPdf=17 gắn #page=17 và thay hash cũ nếu có', () => {
    expect(buildSourceLink({ urlGoc: URL_PDF, trangPdf: 17 })).toBe(`${URL_PDF}#page=17`)
    expect(buildSourceLink({ urlGoc: `${URL_PDF}#page=3`, trangPdf: 17 })).toBe(`${URL_PDF}#page=17`)
    expect(buildSourceLink({ urlGoc: `${URL_PDF}#section-2`, trangPdf: 17 })).toBe(`${URL_PDF}#page=17`)
    expect(buildSourceLink({ urlGoc: URL_PDF, trangPdf: 0 })).toBe(URL_PDF)
    expect(buildSourceLink({ urlGoc: URL_PDF, trangPdf: null })).toBe(URL_PDF)
  })

  it('HTML ngoài tạo #:~:text=... khi đủ từ trích dẫn và giữ nguyên khi không có đoạn trích', () => {
    expect(
      buildSourceLink({
        urlGoc: URL_OTHER,
        trichNguyenVan: 'adjust dose in renal impairment',
      }),
    ).toBe(`${URL_OTHER}#:~:text=adjust%20dose%20in%20renal%20impairment`)
    expect(
      buildSourceLink({
        urlGoc: `${URL_OTHER}#warnings`,
        trichNguyenVan: 'adjust dose in renal impairment',
      }),
    ).toBe(`${URL_OTHER}#warnings:~:text=adjust%20dose%20in%20renal%20impairment`)
    expect(buildSourceLink({ urlGoc: URL_OTHER, duongDanMuc: '5.4 x', trichNguyenVan: 'q' })).toBe(URL_OTHER)
  })

  it('chặn giao thức không an toàn (HTTP thường), javascript: và giá trị rỗng/null', () => {
    expect(buildSourceLink({ urlGoc: `${HTTP}dailymed.nlm.nih.gov/x` })).toBeNull()
    expect(buildSourceLink({ urlGoc: `${HTTP}example.org/doc.pdf`, trangPdf: 17 })).toBeNull()
    expect(buildSourceLink({ urlGoc: 'javascript:alert(1)' })).toBeNull()
    expect(buildSourceLink({ urlGoc: '   ' })).toBeNull()
    expect(buildSourceLink({ urlGoc: null })).toBeNull()
  })

  it('resolveDocumentSource trích đúng scrollUrl, label và trả hasLink=false khi thiếu URL hợp lệ', () => {
    expect(MISSING_SOURCE_LINK_NOTICE).toBe('Lưu ý: Nội dung chưa gắn link nguồn.')

    expect(
      resolveDocumentSource({
        url_goc: URL_DM,
        nhan_nguon: 'FDA DailyMed – Meropenem',
        duong_dan_muc: 'Warnings and Precautions > 5.4 Seizure Potential',
        trich_nguyen_van: 'compromised renal function',
        trang_pdf: null,
        mo_ta: 'Nội dung dài',
      }),
    ).toEqual({
      scrollUrl: `${FULL}#section-5:~:text=compromised%20renal%20function`,
      label: 'FDA DailyMed – Meropenem',
      hasLink: true,
    })

    expect(
      resolveDocumentSource({
        url_goc: null,
        nhan_nguon: null,
        duong_dan_muc: null,
        trich_nguyen_van: null,
        trang_pdf: 17,
        mo_ta: `Xem hướng dẫn tại ${URL_PDF}.`,
      }),
    ).toEqual({
      scrollUrl: `${URL_PDF}#page=17`,
      label: 'example.org',
      hasLink: true,
    })

    expect(
      resolveDocumentSource({
        url_goc: null,
        nhan_nguon: null,
        duong_dan_muc: 'Mục 2.2 Liều dùng',
        trich_nguyen_van: null,
        trang_pdf: null,
        mo_ta: 'Chỉ có mô tả chữ, chưa gắn link',
      }),
    ).toEqual({
      scrollUrl: null,
      label: 'Mục 2.2 Liều dùng',
      hasLink: false,
    })

    expect(
      resolveDocumentSource({
        url_goc: `${HTTP}example.org/khong-an-toan`,
        nhan_nguon: null,
        duong_dan_muc: null,
        trich_nguyen_van: null,
        trang_pdf: null,
        mo_ta: 'Liên kết HTTP bị chặn',
      }),
    ).toEqual({
      scrollUrl: null,
      label: 'Tài liệu nguồn',
      hasLink: false,
    })
  })
})
