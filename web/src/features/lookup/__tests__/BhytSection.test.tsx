import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ApiClient, ApiError } from '../../../api/client'
import type { FetchLike } from '../../../api/client'
import { MockClient } from '../../../api/mock'
import {
  MOCK_GHI_CHU_TY_LE,
  MOCK_MIEN_TRU_BHYT,
  MOCK_QUY_DINH_CHUNG_BHYT,
  MOCK_VAN_BAN_BHYT,
  buildMockBhytThuoc,
} from '../../../api/mockBhyt'
import { MOCK_DRUGS, buildMockDrugDetail } from '../../../api/mockLookup'
import type { DongDanhMuc, TraCuuBHYT } from '../../../api/types'
import { BhytSectionView } from '../BhytSection'
import { DrugDetailView } from '../DrugDetailPage'

const noop = () => {}

function makeFetch(
  calls: { url: string; init?: RequestInit }[],
  body: unknown,
  status = 200,
): FetchLike {
  return async (input, init) => {
    calls.push({ url: String(input), init })
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  }
}

function makeBhytPayload(overrides: Partial<TraCuuBHYT> = {}): TraCuuBHYT {
  return {
    hoat_chat_id: 'albumin',
    ten_hien_thi: 'Albumin',
    van_ban: MOCK_VAN_BAN_BHYT,
    thuoc_danh_muc: true,
    so_dong_chua_anh_xa: 0,
    don_chat: [],
    phoi_hop: [],
    quy_dinh_chung: MOCK_QUY_DINH_CHUNG_BHYT,
    ghi_chu_ty_le: MOCK_GHI_CHU_TY_LE,
    mien_tru: MOCK_MIEN_TRU_BHYT,
    ...overrides,
  }
}

function makeRow(overrides: Partial<DongDanhMuc> = {}): DongDanhMuc {
  return {
    dong_id: 'TT-20-2022:PL1:463:1',
    phu_luc: 'I',
    stt: 463,
    thu_tu_dong: 1,
    nhom_tac_dung: '11.3. Máu và chế phẩm máu',
    ten_hoat_chat_van_ban: 'Albumin',
    la_phoi_hop: false,
    dang_thay_the: false,
    thanh_phan_thieu: [],
    thanh_phan: [
      {
        hoat_chat_id: 'albumin',
        ten: 'Albumin',
        cach_khop: 'chinh_xac',
        do_tin_cay_anh_xa: 'tu_dong',
      },
    ],
    khop_theo_ten: false,
    duong_dung_van_ban: 'Tiêm truyền',
    nhom_duong_dung: ['tiem'],
    noi_dung_cho_phep: { hang: ['DB_I', 'II', 'III_IV'] },
    can_hoi_chan: false,
    ty_le_thanh_toan: 70,
    co_ty_le_theo_nhanh: false,
    ty_le_cac_gia_tri: [70],
    ghi_chu_nguyen_van:
      'Quỹ bảo hiểm y tế thanh toán 70% trong trường hợp: nồng độ albumin máu ≤ 2,5 g/dl, hoặc sốc, hoặc hội chứng suy hô hấp tiến triển.',
    tieu_chi: [],
    bieu_thuc_dieu_kien: null,
    trang_pdf_vbhn15: 37,
    do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
    trang_thai: 'cho_duoc_si_duyet',
    ...overrides,
  }
}

describe('BhytSectionView', () => {
  it('hiện nhóm Đơn chất trước, Phối hợp sau và ghi rõ thành phần của thuốc phối hợp', () => {
    const metformin = buildMockBhytThuoc('metformin')!
    const html = renderToStaticMarkup(
      <BhytSectionView data={metformin} loading={false} error={null} onRetry={noop} />,
    )

    const donChatPos = html.indexOf('Đơn chất')
    const phoiHopPos = html.indexOf('Phối hợp')
    const comboTextPos = html.indexOf('>Glibenclamid</div>')

    expect(donChatPos).toBeGreaterThan(-1)
    expect(phoiHopPos).toBeGreaterThan(donChatPos)
    expect(comboTextPos).toBeGreaterThan(phoiHopPos)
    expect(html).not.toContain('Thành phần:')
    expect(html).toContain('>Hoạt chất tra</th>')
    expect(html).toContain('>Phối hợp với</th>')
  })

  it('hiện "Một trong các dạng" và tooltip trung tính khi thành phần chưa ánh xạ', () => {
    const isosorbide = buildMockBhytThuoc('isosorbide')!
    expect(isosorbide.don_chat).toHaveLength(2)
    expect(isosorbide.phoi_hop).toHaveLength(0)

    const isoHtml = renderToStaticMarkup(
      <BhytSectionView data={isosorbide} loading={false} error={null} onRetry={noop} />,
    )
    expect(isoHtml).toContain('Đơn chất (2)')
    expect(isoHtml).not.toContain('Phối hợp')
    expect(isoHtml).toContain('Một trong các dạng:')
    expect(isoHtml).toContain('Isosorbid dinitrat; Isosorbid')
    expect(isoHtml).not.toContain('Thành phần:')

    const albumin = buildMockBhytThuoc('albumin')!
    expect(albumin.phoi_hop).toHaveLength(1)
    expect(albumin.phoi_hop[0]?.thanh_phan_thieu).toEqual(['immuno globulin'])

    const albHtml = renderToStaticMarkup(
      <BhytSectionView data={albumin} loading={false} error={null} onRetry={noop} />,
    )
    expect(albHtml).toContain('Phối hợp (1)')
    expect(albHtml).toContain('Thành phần chưa ánh xạ: immuno globulin')
    expect(albHtml).toContain('immuno globulin')
    expect(albHtml).toContain('Ánh xạ hoạt chất chưa đủ')
    expect(albHtml).toContain('bg-neutral-bg')

    const partialNoPending = makeBhytPayload({
      phoi_hop: [
        makeRow({
          dong_id: 'TT-20-2022:PL1:146:1',
          stt: 146,
          ten_hoat_chat_van_ban: 'Than hoạt + sorbitol',
          la_phoi_hop: true,
          dang_thay_the: false,
          thanh_phan: [
            {
              hoat_chat_id: 'sorbitol',
              ten: 'Sorbitol',
              cach_khop: 'tach_phoi_hop',
              do_tin_cay_anh_xa: 'tu_dong',
            },
          ],
          thanh_phan_thieu: ['than hoạt'],
          trang_thai: 'da_duyet',
          do_tin_cay_trich: 'ban_chinh_thuc',
        }),
      ],
    })
    const partialHtml = renderToStaticMarkup(
      <BhytSectionView data={partialNoPending} loading={false} error={null} onRetry={noop} />,
    )
    expect(partialHtml).toContain('Thành phần chưa ánh xạ: than hoạt')
    expect(partialHtml).toContain('than hoạt')
    expect(partialHtml).toContain('Ánh xạ hoạt chất chưa đủ')
    expect(partialHtml).not.toContain('Một trong các dạng:')
  })

  it('hiện tỷ lệ thanh toán kèm câu "chưa tính mức hưởng của thẻ" cho cả tỷ lệ cố định và theo nhánh', () => {
    const albumin = buildMockBhytThuoc('albumin')!
    const albuminHtml = renderToStaticMarkup(
      <BhytSectionView data={albumin} loading={false} error={null} onRetry={noop} />,
    )
    expect(albuminHtml).toContain('70%')
    expect(albuminHtml).toContain('chưa tính mức hưởng của thẻ')

    const trastuzumab = buildMockBhytThuoc('trastuzumab')!
    const trastuzumabHtml = renderToStaticMarkup(
      <BhytSectionView data={trastuzumab} loading={false} error={null} onRetry={noop} />,
    )
    expect(trastuzumabHtml).toContain('50–60% theo nhánh')
    expect(trastuzumabHtml).toContain('chưa tính mức hưởng của thẻ')

    // Dự phòng khi máy chủ không gửi ty_le_cac_gia_tri nhưng ghi chú có các mức % theo nhánh.
    const branchWithoutList = makeBhytPayload({
      hoat_chat_id: 'trastuzumab',
      ten_hien_thi: 'Trastuzumab',
      don_chat: [
        makeRow({
          dong_id: 'TT-20-2022:PL1:402:1',
          stt: 402,
          ten_hoat_chat_van_ban: 'Trastuzumab',
          ty_le_thanh_toan: null,
          co_ty_le_theo_nhanh: true,
          ty_le_cac_gia_tri: null,
          ghi_chu_nguyen_van: 'Thanh toán 60% ung thư vú HER2+; thanh toán 50% ung thư dạ dày.',
        }),
      ],
    })
    const fallbackHtml = renderToStaticMarkup(
      <BhytSectionView data={branchWithoutList} loading={false} error={null} onRetry={noop} />,
    )
    expect(fallbackHtml).toContain('50–60% theo nhánh')
    expect(fallbackHtml).toContain('chưa tính mức hưởng của thẻ')
  })

  it('hiện ghi chú tóm tắt, chờ mở khung trích dẫn, không có thì hiện gạch ngang và thoát HTML an toàn', () => {
    const albumin = buildMockBhytThuoc('albumin')!
    const albuminHtml = renderToStaticMarkup(
      <BhytSectionView data={albumin} loading={false} error={null} onRetry={noop} />,
    )
    expect(albuminHtml).not.toContain('<blockquote')
    expect(albuminHtml).toContain('aria-expanded="false"')
    expect(albuminHtml).toContain(
      'Quỹ bảo hiểm y tế thanh toán 70% trong trường hợp: nồng độ albumin máu ≤ 2,5 g/dl, hoặc sốc, hoặc hội chứng suy hô hấp tiến triển.',
    )

    const isosorbide = buildMockBhytThuoc('isosorbide')!
    const isoHtml = renderToStaticMarkup(
      <BhytSectionView data={isosorbide} loading={false} error={null} onRetry={noop} />,
    )
    expect(isoHtml).toContain('>—</td>')
    expect(isoHtml).not.toContain('aria-expanded')
    expect(isoHtml).toContain('Uống, đặt dưới lưỡi')
    expect(isoHtml).toContain('Tiêm, khí dung, xịt')

    const xssData = makeBhytPayload({
      don_chat: [makeRow({ ghi_chu_nguyen_van: '<script>alert(1)</script> điều kiện mẫu' })],
    })
    const xssHtml = renderToStaticMarkup(
      <BhytSectionView data={xssData} loading={false} error={null} onRetry={noop} />,
    )
    expect(xssHtml).not.toContain('<script>')
    expect(xssHtml).toContain('&lt;script&gt;alert(1)&lt;/script&gt; điều kiện mẫu')
  })

  it('hiện nhãn dấu sao cho thuốc phải hội chẩn trước khi dùng', () => {
    const meropenem = buildMockBhytThuoc('meropenem')!
    const meroHtml = renderToStaticMarkup(
      <BhytSectionView data={meropenem} loading={false} error={null} onRetry={noop} />,
    )
    expect(meroHtml).toContain('Phải hội chẩn trước khi dùng (trừ cấp cứu)')

    const albumin = buildMockBhytThuoc('albumin')!
    const albHtml = renderToStaticMarkup(
      <BhytSectionView data={albumin} loading={false} error={null} onRetry={noop} />,
    )
    expect(albHtml).not.toContain('Phải hội chẩn trước khi dùng (trừ cấp cứu)')
  })

  it('hiện 4 hạng cơ sở bằng biểu tượng có nhãn ở Phụ lục I, không phân hạng ở Phụ lục II', () => {
    const albumin = buildMockBhytThuoc('albumin')!
    const pl1Html = renderToStaticMarkup(
      <BhytSectionView data={albumin} loading={false} error={null} onRetry={noop} />,
    )
    expect(pl1Html).toContain('PL I · 463')
    expect(pl1Html).toContain('Nơi được dùng')
    expect(pl1Html).toContain('aria-label="Hạng ĐB, I: được dùng"')
    expect(pl1Html).toContain('aria-label="Hạng II: được dùng"')
    expect(pl1Html).toContain('aria-label="Hạng III, IV: được dùng"')
    expect(pl1Html).toContain('aria-label="PK, trạm: không dùng"')
    expect(pl1Html).toContain('<svg')

    const pl2Data = makeBhytPayload({
      hoat_chat_id: 'iod_131',
      ten_hien_thi: 'Iod-131',
      don_chat: [
        makeRow({
          dong_id: 'TT-20-2022:PL2:12:1',
          phu_luc: 'II',
          stt: 12,
          ten_hoat_chat_van_ban: 'Natri iodid (131I)',
          duong_dung_van_ban: 'Uống',
          noi_dung_cho_phep: null,
          ty_le_thanh_toan: 100,
          ghi_chu_nguyen_van: null,
          trang_pdf_vbhn15: null,
        }),
      ],
    })
    const pl2Html = renderToStaticMarkup(
      <BhytSectionView data={pl2Data} loading={false} error={null} onRetry={noop} />,
    )
    expect(pl2Html).toMatch(/<td\b[^>]*>II<\/td><td\b[^>]*>12<\/td>/)
    expect(pl2Html).toContain('Không phân hạng (PL II)')
    expect(pl2Html).not.toContain('· trang ')
    expect(pl2Html).not.toContain('Cơ sở được dùng')
    expect(pl2Html).not.toContain('Hạng ĐB, I')
  })

  it('hiện nhãn trung tính chưa duyệt và nhãn ánh xạ hoạt chất chờ duyệt đúng điều kiện', () => {
    const pendingMappingByName = makeBhytPayload({
      don_chat: [
        makeRow({
          khop_theo_ten: true,
          trang_thai: 'da_duyet',
          do_tin_cay_trich: 'ban_chinh_thuc',
        }),
      ],
    })
    const byNameHtml = renderToStaticMarkup(
      <BhytSectionView data={pendingMappingByName} loading={false} error={null} onRetry={noop} />,
    )
    expect(byNameHtml).toContain('Ánh xạ hoạt chất chờ duyệt')
    expect(byNameHtml).not.toContain('Dữ liệu chưa được dược sĩ duyệt')

    const pendingMappingByPart = makeBhytPayload({
      don_chat: [
        makeRow({
          khop_theo_ten: false,
          thanh_phan: [
            {
              hoat_chat_id: 'albumin',
              ten: 'Albumin',
              cach_khop: 'nguoi_de_xuat',
              do_tin_cay_anh_xa: 'can_duyet',
            },
          ],
          trang_thai: 'da_duyet',
          do_tin_cay_trich: 'html_thu_cap_chua_doi_chieu',
        }),
      ],
    })
    const byPartHtml = renderToStaticMarkup(
      <BhytSectionView data={pendingMappingByPart} loading={false} error={null} onRetry={noop} />,
    )
    expect(byPartHtml).toContain('Ánh xạ hoạt chất chờ duyệt')
    expect(byPartHtml).not.toContain('Dữ liệu chưa được dược sĩ duyệt')
  })

  it('xử lý đủ các trạng thái: đang tải, 503 chưa nạp, không thuộc danh mục (0 và >0 chưa ánh xạ), và lỗi có nút thử lại', () => {
    const loadingHtml = renderToStaticMarkup(
      <BhytSectionView data={null} loading error={null} onRetry={noop} />,
    )
    expect(loadingHtml).toContain('aria-busy="true"')
    expect(loadingHtml).toContain('ui-skeleton')

    const unloadedHtml = renderToStaticMarkup(
      <BhytSectionView
        data={null}
        loading={false}
        error="Chưa có dữ liệu BHYT."
        errorCode="bhyt_chua_nap"
        status={503}
        onRetry={noop}
      />,
    )
    expect(unloadedHtml).toContain('Chưa có dữ liệu BHYT')
    expect(unloadedHtml).not.toContain('Không thuộc danh mục BHYT')
    expect(unloadedHtml).toContain('bg-neutral-bg')

    const notListed = buildMockBhytThuoc('ubidecarenone')!
    const notListedHtml = renderToStaticMarkup(
      <BhytSectionView data={notListed} loading={false} error={null} onRetry={noop} />,
    )
    expect(notListedHtml).toContain('Không thuộc danh mục BHYT (TT 20/2022). Người bệnh tự chi trả.')
    expect(notListedHtml).toContain('bg-neutral-bg')
    expect(notListedHtml).not.toContain('bg-danger-bg')

    const withUnmapped = makeBhytPayload({
      hoat_chat_id: 'ubidecarenone',
      ten_hien_thi: 'Coenzym Q10',
      thuoc_danh_muc: false,
      so_dong_chua_anh_xa: 12,
      don_chat: [],
      phoi_hop: [],
    })
    const unmappedHtml = renderToStaticMarkup(
      <BhytSectionView data={withUnmapped} loading={false} error={null} onRetry={noop} />,
    )
    expect(unmappedHtml).toContain(
      'Không tìm thấy trong danh mục. Còn 12 dòng chưa nhận diện được hoạt chất; cần tra bảng gốc.',
    )
    expect(unmappedHtml).not.toContain('Không thuộc danh mục BHYT')
    expect(unmappedHtml).toContain('bg-neutral-bg')

    const errorHtml = renderToStaticMarkup(
      <BhytSectionView
        data={null}
        loading={false}
        error="Máy chủ tạm gián đoạn."
        errorCode="loi_he_thong"
        status={500}
        onRetry={noop}
      />,
    )
    expect(errorHtml).toContain('Không tải được thông tin BHYT')
    expect(errorHtml).toContain('Máy chủ tạm gián đoạn.')
    expect(errorHtml).toContain('Thử lại')
  })

  it('hiện chân khối căn cứ TT 20/2022 và không bao giờ dùng chữ "Đạt" hay ký tự cấm trong mọi trạng thái', () => {
    const sampleIds = [
      'albumin',
      'isosorbide',
      'trastuzumab',
      'levetiracetam',
      'meropenem',
      'metformin',
      'ubidecarenone',
    ]

    const renderedViews = [
      ...sampleIds.map((id) =>
        renderToStaticMarkup(
          <BhytSectionView data={buildMockBhytThuoc(id)!} loading={false} error={null} onRetry={noop} />,
        ),
      ),
      renderToStaticMarkup(
        <BhytSectionView
          data={null}
          loading={false}
          error="Chưa có dữ liệu BHYT."
          errorCode="bhyt_chua_nap"
          status={503}
          onRetry={noop}
        />,
      ),
      renderToStaticMarkup(
        <BhytSectionView
          data={makeBhytPayload({ thuoc_danh_muc: false, so_dong_chua_anh_xa: 5 })}
          loading={false}
          error={null}
          onRetry={noop}
        />,
      ),
      renderToStaticMarkup(
        <BhytSectionView data={null} loading={false} error="Lỗi mạng" status={500} onRetry={noop} />,
      ),
    ]

    for (const html of renderedViews) {
      expect(html).toContain('Căn cứ: Thông tư 20/2022/TT-BYT')
      expect(html).toContain('Thông tin tham khảo theo văn bản, không thay giám định của BHXH.')
      expect(html).not.toContain('Đạt')
      expect(html).not.toMatch(/(?:^|[^\p{L}])đạt(?:$|[^\p{L}])/iu)
      expect(html).not.toContain('\u2713')
      expect(html).not.toContain('\u26A0')
      expect(html).not.toContain('\u2717')
    }
  })
})

describe('ApiClient, MockClient và DrugDetailView cho BHYT', () => {
  it('ApiClient.getBhytThuoc gọi đúng đường dẫn và chuẩn hoá lỗi 503 bhyt_chua_nap', async () => {
    const calls: { url: string; init?: RequestInit }[] = []
    const albumin = buildMockBhytThuoc('albumin')!
    const okClient = new ApiClient('/api', makeFetch(calls, albumin, 200))
    const res = await okClient.getBhytThuoc('albumin')
    expect(calls[0]?.url).toBe('/api/bhyt/thuoc/albumin')
    expect(res.hoat_chat_id).toBe('albumin')
    expect(res.don_chat).toHaveLength(1)

    const direct503Client = new ApiClient(
      '/api',
      makeFetch([], { ma_loi: 'bhyt_chua_nap' }, 503),
    )
    await expect(direct503Client.getBhytThuoc('albumin')).rejects.toMatchObject({
      name: 'ApiError',
      ma: 'bhyt_chua_nap',
      status: 503,
    })

    const detail503Client = new ApiClient(
      '/api',
      makeFetch([], { detail: { ma_loi: 'bhyt_chua_nap' } }, 503),
    )
    await expect(detail503Client.getBhytThuoc('albumin')).rejects.toMatchObject({
      name: 'ApiError',
      ma: 'bhyt_chua_nap',
      status: 503,
    })
  })

  it('MockClient.getBhytThuoc có đủ dữ liệu demo khớp với mockLookup và trả 404 với hoạt chất không tồn tại', async () => {
    const client = new MockClient({ delayMs: 0 })
    const requiredIds = ['albumin', 'isosorbide', 'trastuzumab', 'levetiracetam', 'ubidecarenone']

    for (const id of requiredIds) {
      expect(MOCK_DRUGS.some((drug) => drug.hoat_chat_id === id)).toBe(true)
      expect(buildMockDrugDetail(id)).not.toBeNull()
      const bhyt = await client.getBhytThuoc(id)
      expect(bhyt.hoat_chat_id).toBe(id)
      expect(typeof bhyt.so_dong_chua_anh_xa).toBe('number')
    }

    const albumin = await client.getBhytThuoc('albumin')
    expect(albumin.thuoc_danh_muc).toBe(true)
    expect(albumin.don_chat[0]?.ty_le_thanh_toan).toBe(70)
    expect(albumin.phoi_hop).toHaveLength(1)
    expect(albumin.phoi_hop[0]?.thanh_phan_thieu).toEqual(['immuno globulin'])

    const isosorbide = await client.getBhytThuoc('isosorbide')
    expect(isosorbide.don_chat).toHaveLength(2)
    expect(isosorbide.phoi_hop).toHaveLength(0)
    expect(isosorbide.don_chat[0]?.dang_thay_the).toBe(true)

    const trastuzumab = await client.getBhytThuoc('trastuzumab')
    expect(trastuzumab.don_chat[0]?.co_ty_le_theo_nhanh).toBe(true)
    expect(trastuzumab.don_chat[0]?.ty_le_cac_gia_tri).toEqual([60, 50])

    const levetiracetam = await client.getBhytThuoc('levetiracetam')
    expect(levetiracetam.don_chat).toHaveLength(2)
    expect(levetiracetam.don_chat[0]?.ghi_chu_nguyen_van).toBeNull()
    expect(levetiracetam.don_chat[1]?.ghi_chu_nguyen_van).toContain('tâm thần')

    const notListed = await client.getBhytThuoc('ubidecarenone')
    expect(notListed.thuoc_danh_muc).toBe(false)
    expect(notListed.don_chat).toHaveLength(0)
    expect(notListed.phoi_hop).toHaveLength(0)

    await expect(client.getBhytThuoc('khong_ton_tai')).rejects.toBeInstanceOf(ApiError)
    await expect(client.getBhytThuoc('khong_ton_tai')).rejects.toMatchObject({ status: 404 })
  })

  it('DrugDetailView đặt khối BHYT sau phần chế phẩm', () => {
    const detail = buildMockDrugDetail('albumin')!
    const html = renderToStaticMarkup(<DrugDetailView detail={detail} />)
    const chePhamPos = html.indexOf('Chế phẩm (Cục Quản lý Dược)')
    const bhytPos = html.indexOf('Đang tải thông tin BHYT')
    expect(chePhamPos).toBeGreaterThan(-1)
    expect(bhytPos).toBeGreaterThan(chePhamPos)
  })
})
