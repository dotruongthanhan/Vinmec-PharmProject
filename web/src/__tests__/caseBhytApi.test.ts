import { describe, expect, it } from 'vitest'
import { ApiClient, ApiError } from '../api/client'
import type { FetchLike } from '../api/client'
import { MockClient } from '../api/mock'
import { MOCK_CASE_DETAILS } from '../api/mockData'

describe('API BHYT theo ca và văn bản', () => {
  it('gửi đúng đường dẫn GET và truyền signal', async () => {
    const calls: { url: string; init?: RequestInit }[] = []
    const fetcher: FetchLike = async (url, init) => {
      calls.push({ url: String(url), init })
      return new Response(JSON.stringify({ ca_id: 'BHYT-01' }))
    }
    const client = new ApiClient('/api', fetcher)
    const controller = new AbortController()
    await client.getCaseBhyt('BHYT-01', { signal: controller.signal })
    await client.getBhytVanBan({ signal: controller.signal })
    expect(calls.map((call) => call.url)).toEqual(['/api/cases/BHYT-01/bhyt', '/api/bhyt/van-ban'])
    expect(calls.every((call) => call.init?.signal instanceof AbortSignal)).toBe(true)
  })

  it.each([503, 404])('giữ mã lỗi HTTP %s để giao diện phân biệt', async (status) => {
    const client = new ApiClient('/api', async () => new Response(
      JSON.stringify({ ma_loi: status === 503 ? 'bhyt_chua_nap' : 'khong_tim_thay' }), { status },
    ))
    await expect(client.getCaseBhyt('BHYT-01')).rejects.toMatchObject({ status })
  })

  it('mock bao phủ 5 kết luận bằng mã dòng có thật trong ca demo', async () => {
    const client = new MockClient({ delayMs: 0 })
    const results = await Promise.all(Object.keys(MOCK_CASE_DETAILS).map((id) => client.getCaseBhyt(id)))
    const lines = results.flatMap((result) => result.dong)
    expect(new Set(lines.map((line) => line.ket_luan))).toEqual(new Set([
      'dat', 'can_xem', 'khong_du_du_lieu', 'ngoai_danh_muc', 'khong_ap_dung',
    ]))
    expect(lines.some((line) => line.ket_luan === 'dat' && line.ty_le_thanh_toan === 70)).toBe(true)
    expect(lines.some((line) => line.ket_luan === 'can_xem' && /hội chẩn/i.test(line.tom_tat))).toBe(true)
    expect(results.every((result) => result.co_so.ten_hien_thi === 'Bệnh viện X giả lập hạng I')).toBe(true)
    await expect(client.getCaseBhyt('KHONG-CO')).rejects.toBeInstanceOf(ApiError)
    await expect(client.getCaseBhyt('KHONG-CO')).rejects.toMatchObject({ status: 404 })
    const controller = new AbortController()
    controller.abort()
    await expect(client.getCaseBhyt('DEMO-02', { signal: controller.signal })).rejects.toMatchObject({ name: 'AbortError' })
    expect((await client.getBhytVanBan()).dang_dung?.so_hieu).toBeTruthy()
  })
})
