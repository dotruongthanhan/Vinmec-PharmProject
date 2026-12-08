import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiClient, ApiError } from '@/api/client'
import type { KetQuaBHYTAI } from '@/api/types'
import { clearCaseBhytAi, getCaseBhytAiStore, stopCaseBhytAi } from '../caseBhytAi'

const result = (trang_thai: KetQuaBHYTAI['trang_thai']): KetQuaBHYTAI => ({
  ca_id: 'CA-A', trang_thai, dong: [], so_lan_goi_llm: 0, canh_bao: [], mo_hinh: null, thoi_gian_ms: null,
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

function setup(postStatus: KetQuaBHYTAI['trang_thai'] = 'dang_chay') {
  vi.useFakeTimers()
  const calls: { method: string; signal?: AbortSignal | null }[] = []
  let gets = 0
  const client = new ApiClient('/api', async (_url, init) => {
    const method = init?.method ?? 'GET'
    calls.push({ method, signal: init?.signal })
    const status = method === 'POST' ? postStatus : gets++ === 0 ? 'chua_chay' : gets === 2 ? 'dang_chay' : 'xong'
    return new Response(JSON.stringify(result(status)))
  })
  const store = getCaseBhytAiStore(client, 'CA-A')
  return { client, store, calls }
}

describe('một việc AI BHYT dùng chung theo ca', () => {
  it('chỉ GET khi tải trạng thái; bấm hai dòng chỉ POST một lần, hỏi mỗi 1500 ms tới xong', async () => {
    const { client, store, calls } = setup()
    expect(calls).toHaveLength(0)
    await store.load()
    expect(calls.map((call) => call.method)).toEqual(['GET'])
    expect(getCaseBhytAiStore(client, 'CA-A')).toBe(store)
    const changes: string[] = []
    const unsubscribe = store.subscribe(() => { changes.push(store.getSnapshot().data?.trang_thai ?? 'cho') })
    await Promise.all([store.start(), getCaseBhytAiStore(client, 'CA-A').start()])
    expect(store.getSnapshot().running).toBe(true)
    await vi.advanceTimersByTimeAsync(1499)
    expect(calls).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(1501)
    expect(store.getSnapshot().data?.trang_thai).toBe('xong')
    expect(changes).toContain('xong')
    const count = calls.length
    await store.start()
    await store.load()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(calls).toHaveLength(count)
    expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
    await store.start(true)
    expect(calls.filter((call) => call.method === 'POST')).toHaveLength(2)
    stopCaseBhytAi(client, 'CA-A')
    unsubscribe()
  })

  it.each(['loi', 'tat'] as const)('dừng ngay khi POST trả %s', async (status) => {
    const { store, calls } = setup(status)
    await store.load()
    await store.start()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(store.getSnapshot()).toMatchObject({ running: false, data: { trang_thai: status } })
    expect(calls).toHaveLength(2)
    if (status === 'tat') {
      await store.start(true)
      expect(calls).toHaveLength(2)
    }
  })

  it('rời ca hủy yêu cầu đang bay và không hỏi tiếp kể cả phản hồi về muộn', async () => {
    vi.useFakeTimers()
    let signal: AbortSignal | undefined
    let finish!: (value: KetQuaBHYTAI) => void
    const client = {
      getCaseBhytAi: vi.fn().mockResolvedValueOnce(result('chua_chay')).mockImplementation((_caId, options) => {
        signal = options?.signal
        return new Promise<KetQuaBHYTAI>((resolve) => { finish = resolve })
      }),
      startCaseBhytAi: async () => result('dang_chay'),
    }
    const store = getCaseBhytAiStore(client, 'CA-A')
    await store.load()
    await store.start()
    await vi.advanceTimersByTimeAsync(1500)
    stopCaseBhytAi(client, 'CA-A')
    expect(signal?.aborted).toBe(true)
    finish(result('dang_chay'))
    await vi.advanceTimersByTimeAsync(10_000)
    expect(client.getCaseBhytAi).toHaveBeenCalledTimes(2)
    clearCaseBhytAi(client)
    expect(getCaseBhytAiStore(client, 'CA-A')).not.toBe(store)
  })

  it('không nhận phản hồi cũ sau khi rời ca rồi quay lại', async () => {
    vi.useFakeTimers()
    let finish!: (value: KetQuaBHYTAI) => void
    const client = {
      getCaseBhytAi: vi.fn().mockResolvedValueOnce(result('chua_chay')).mockResolvedValue(result('xong')),
      startCaseBhytAi: () => new Promise<KetQuaBHYTAI>((resolve) => { finish = resolve }),
    }
    const store = getCaseBhytAiStore(client, 'CA-A')
    await store.load()
    const pending = store.start()
    stopCaseBhytAi(client, 'CA-A')
    await store.load()
    finish(result('dang_chay'))
    await pending
    await vi.advanceTimersByTimeAsync(5000)
    expect(store.getSnapshot().data?.trang_thai).toBe('xong')
    expect(client.getCaseBhytAi).toHaveBeenCalledTimes(2)
  })

  it('429 giữ thông báo thời gian chờ và không tự thử lại', async () => {
    vi.useFakeTimers()
    const client = {
      getCaseBhytAi: async () => result('chua_chay'),
      startCaseBhytAi: async () => { throw new ApiError('qua_gioi_han', 'Vui lòng chờ 42 giây.', 429) },
    }
    const store = getCaseBhytAiStore(client, 'CA-A')
    await store.load()
    await store.start()
    expect(store.getSnapshot()).toMatchObject({ running: false, message: 'Vui lòng chờ 42 giây.' })
    expect(vi.getTimerCount()).toBe(0)
  })

  it('giới hạn thời gian 120 giây, không lặp vô hạn', async () => {
    vi.useFakeTimers()
    const client = { getCaseBhytAi: async () => result('dang_chay'), startCaseBhytAi: async () => result('dang_chay') }
    const store = getCaseBhytAiStore(client, 'CA-A')
    await store.load()
    await vi.advanceTimersByTimeAsync(120_000)
    expect(store.getSnapshot().running).toBe(false)
    expect(store.getSnapshot().message).toBeTruthy()
    expect(vi.getTimerCount()).toBe(0)
  })
})
