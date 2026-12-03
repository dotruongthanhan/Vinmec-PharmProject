import { describe, expect, it } from 'vitest'
import { ApiClient } from '@/api/client'
import { MockClient } from '@/api/mock'

describe('API bằng chứng BHYT AI', () => {
  it('gửi POST chay_lai và GET đúng đường, mã hóa ca, hỗ trợ hủy', async () => {
    const calls: { url: string; init?: RequestInit }[] = []
    const client = new ApiClient('/api', async (url, init) => {
      calls.push({ url: String(url), init })
      return new Response(JSON.stringify({ ca_id: 'CA/1', trang_thai: 'dang_chay' }))
    })
    const controller = new AbortController()
    await client.startCaseBhytAi('CA/1', { chayLai: true, signal: controller.signal })
    await client.getCaseBhytAi('CA/1', { signal: controller.signal })
    expect(calls.map((call) => call.url)).toEqual(Array(2).fill('/api/cases/CA%2F1/bhyt/ai'))
    expect(calls[0].init?.method).toBe('POST')
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ chay_lai: true })
    expect(calls[1].init?.method ?? 'GET').toBe('GET')
    controller.abort()
    await expect(client.getCaseBhytAi('CA/1', { signal: controller.signal })).rejects.toMatchObject({ name: 'AbortError' })
    expect(calls).toHaveLength(2)
  })

  it('mock có bằng chứng, không thấy và ca tắt; không đổi kết quả bộ luật', async () => {
    const client = new MockClient({ delayMs: 0, aiDelayMs: 0 })
    const before = await client.getCaseBhyt('DEMO-02')
    expect((await client.getCaseBhytAi('DEMO-02')).trang_thai).toBe('chua_chay')
    await client.startCaseBhytAi('DEMO-02', {})
    const ai = await client.getCaseBhytAi('DEMO-02')
    expect(ai.trang_thai).toBe('xong')
    expect(ai.dong.flatMap((row) => row.bang_chung_ai).map((item) => item.nhan_dinh)).toEqual(['co_bang_chung', 'khong_thay'])
    const row = before.dong.find((line) => line.chi_tiet_y_lenh_id === ai.dong[0].chi_tiet_y_lenh_id && line.nhom === ai.dong[0].nhom)!
    expect(['can_xem', 'khong_du_du_lieu']).toContain(row.ket_luan)
    expect(await client.getCaseBhyt('DEMO-02')).toEqual(before)
    expect((await client.getCaseBhytAi('DEMO-01')).trang_thai).toBe('tat')
    await expect(client.startCaseBhytAi('KHONG-CO', {})).rejects.toMatchObject({ status: 404 })
  })
})
