import { describe, expect, it, vi } from 'vitest'
import { MockClient } from '@/api/mock'
import { ApiError } from '@/api/client'
import { loadCaseBhyt, withCaseBhytPrefetch } from '../caseBhyt'

describe('tải BHYT độc lập với tải ca', () => {
  it('bắt đầu song song, không chờ BHYT và chỉ gọi một lần cho mỗi ca', async () => {
    const client = withCaseBhytPrefetch(new MockClient({ delayMs: 0 }))
    const bhyt = await client.getCaseBhyt('DEMO-02')
    let finish!: (value: typeof bhyt) => void
    const spy = vi.spyOn(client, 'getCaseBhyt').mockImplementation(() => new Promise((resolve) => { finish = resolve }))
    const detailPromise = client.getCase('DEMO-02')
    expect(spy).toHaveBeenCalledTimes(1)
    expect((await detailPromise).ca_id).toBe('DEMO-02')
    const same = loadCaseBhyt(client, 'DEMO-02')
    expect(loadCaseBhyt(client, 'DEMO-02')).toBe(same)
    finish(bhyt)
    expect((await same).data?.ca_id).toBe('DEMO-02')
    await client.getCase('DEMO-02')
    expect(spy).toHaveBeenCalledTimes(1)
    await client.getCase('DEMO-01')
    expect(spy).toHaveBeenCalledTimes(2)
    client.abortAll?.()
  })

  it.each([
    { status: 503, code: 'bhyt_chua_nap', reason: 'Chưa có dữ liệu BHYT' },
    { status: 404, code: 'khong_tim_thay', reason: 'Không tìm thấy ca' },
    { status: 500, code: 'loi_he_thong', reason: 'Không tải được dữ liệu BHYT' },
  ])('lỗi $status không làm hỏng tải ca', async ({ status, code, reason }) => {
    const client = withCaseBhytPrefetch(new MockClient({ delayMs: 0 }))
    vi.spyOn(client, 'getCaseBhyt').mockRejectedValue(new ApiError(code, 'Không hiện stack trace', status))
    expect((await client.getCase('DEMO-02')).ca_id).toBe('DEMO-02')
    const result = await loadCaseBhyt(client, 'DEMO-02')
    expect(result.data).toBeNull()
    expect(result.reason).toContain(reason)
    expect(result.status).toBe(status)
  })

  it('huỷ yêu cầu cũ khi chuyển ca; xoá bộ nhớ khi hết phiên', async () => {
    const client = withCaseBhytPrefetch(new MockClient({ delayMs: 0 }))
    const signals: AbortSignal[] = []
    vi.spyOn(client, 'getCaseBhyt').mockImplementation(async (_, options) => {
      signals.push(options!.signal!)
      return new Promise(() => {})
    })
    const controller = new AbortController()
    await client.getCase('DEMO-02', { signal: controller.signal })
    controller.abort()
    expect(signals[0].aborted).toBe(true)
    await client.getCase('DEMO-02')
    expect(signals).toHaveLength(2)
    client.abortAll?.()
    expect(signals[1].aborted).toBe(true)
  })
})
