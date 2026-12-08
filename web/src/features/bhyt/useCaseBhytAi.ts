import { useEffect, useMemo, useSyncExternalStore } from 'react'
import { apiClient } from '@/api/index'
import { getCaseBhytAiStore } from './caseBhytAi'

/** Đọc trạng thái khi mở dòng; việc tốn LLM chỉ bắt đầu từ thao tác người dùng. */
export function useCaseBhytAi(caId: string, enabled: boolean) {
  const store = useMemo(() => getCaseBhytAiStore(apiClient, caId), [caId])
  const state = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot)
  useEffect(() => {
    if (enabled) void store.load()
  }, [enabled, store])
  return { ...state, start: store.start }
}
