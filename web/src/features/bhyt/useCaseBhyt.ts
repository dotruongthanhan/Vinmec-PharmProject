import { useEffect, useState } from 'react'
import { apiClient } from '@/api/index'
import { CASE_BHYT_LOADING, loadCaseBhyt } from './caseBhyt'
import type { CaseBhytState } from './caseBhyt'
import { stopCaseBhytAi } from './caseBhytAi'

/** Nhận kết quả đã khởi chạy cùng tải ca; bỏ kết quả cũ khi chuyển ca. */
export function useCaseBhyt(caId: string): CaseBhytState {
  const [state, setState] = useState<{ caId: string; result: CaseBhytState } | null>(null)
  useEffect(() => {
    let active = true
    void loadCaseBhyt(apiClient, caId).then((result) => {
      if (active) setState({ caId, result })
    })
    return () => { active = false; stopCaseBhytAi(apiClient, caId) }
  }, [caId])
  return state?.caId === caId ? state.result : CASE_BHYT_LOADING
}
