import { useCallback, useEffect, useRef, useState } from 'react'
import { loadLineDecisionsJson, saveLineDecisionsJson } from '@/lib/prefs'

export type LineDecisionAction = 'duyet' | 'tu_choi'

export interface LineDecision {
  action: LineDecisionAction | null
  comment: string
  updatedAt: string
}

export type CaseLineDecisions = Record<string, LineDecision>
export type AllLineDecisions = Record<string, CaseLineDecisions>

export const MAX_LINE_COMMENT_LEN = 500

const VALID_ACTIONS: ReadonlySet<string> = new Set<LineDecisionAction>(['duyet', 'tu_choi'])

export const LINE_DECISION_LABELS: Record<LineDecisionAction, string> = {
  duyet: 'Duyệt',
  tu_choi: 'Từ chối',
}

export const LINE_DECISION_STATUS_LABELS: Record<LineDecisionAction, string> = {
  duyet: 'Đã duyệt',
  tu_choi: 'Từ chối',
}

function sanitizeComment(raw: unknown): string {
  if (typeof raw !== 'string') return ''
  return raw.slice(0, MAX_LINE_COMMENT_LEN)
}

/** Làm sạch dữ liệu quyết định từng dòng đọc từ bộ nhớ phiên, bỏ hành động không hợp lệ. */
export function sanitizeStoredLineDecisions(parsed: unknown): AllLineDecisions {
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
  const clean: AllLineDecisions = {}
  for (const [caId, entries] of Object.entries(parsed as Record<string, unknown>)) {
    if (!caId || !entries || typeof entries !== 'object' || Array.isArray(entries)) continue
    const caseMap: CaseLineDecisions = {}
    for (const [lineKey, value] of Object.entries(entries as Record<string, unknown>)) {
      if (!lineKey || !value || typeof value !== 'object' || Array.isArray(value)) continue
      const obj = value as Record<string, unknown>
      const action =
        typeof obj.action === 'string' && VALID_ACTIONS.has(obj.action)
          ? (obj.action as LineDecisionAction)
          : null
      const comment = sanitizeComment(obj.comment)
      if (action === null && !comment.trim()) continue
      caseMap[lineKey] = {
        action,
        comment,
        updatedAt: typeof obj.updatedAt === 'string' ? obj.updatedAt : '',
      }
    }
    if (Object.keys(caseMap).length > 0) {
      clean[caId] = caseMap
    }
  }
  return clean
}

function parseStoredDecisions(): AllLineDecisions {
  return sanitizeStoredLineDecisions(loadLineDecisionsJson())
}

function updateLineInMap(
  prev: AllLineDecisions,
  caId: string,
  lineKey: string,
  updater: (current: LineDecision | undefined) => LineDecision | null,
): AllLineDecisions {
  const currentCase = prev[caId] ?? {}
  const nextEntry = updater(currentCase[lineKey])
  const nextCase: CaseLineDecisions = { ...currentCase }
  if (nextEntry === null || (nextEntry.action === null && !nextEntry.comment.trim())) {
    delete nextCase[lineKey]
  } else {
    nextCase[lineKey] = nextEntry
  }
  const nextAll: AllLineDecisions = { ...prev }
  if (Object.keys(nextCase).length === 0) {
    delete nextAll[caId]
  } else {
    nextAll[caId] = nextCase
  }
  return nextAll
}

/** Bật/tắt quyết định Duyệt hoặc Từ chối cho một dòng thuốc (hàm thuần). */
export function applyLineDecisionToggle(
  prev: AllLineDecisions,
  caId: string,
  lineKey: string,
  action: LineDecisionAction,
  updatedAt: string = new Date().toISOString(),
): AllLineDecisions {
  return updateLineInMap(prev, caId, lineKey, (current) => {
    const nextAction = current?.action === action ? null : action
    return {
      action: nextAction,
      comment: current?.comment ?? '',
      updatedAt,
    }
  })
}

/** Cập nhật ghi chú (tối đa 500 ký tự) cho một dòng thuốc (hàm thuần). */
export function applyLineDecisionComment(
  prev: AllLineDecisions,
  caId: string,
  lineKey: string,
  comment: string,
  updatedAt: string = new Date().toISOString(),
): AllLineDecisions {
  const cleaned = sanitizeComment(comment).trim()
  return updateLineInMap(prev, caId, lineKey, (current) => ({
    action: current?.action ?? null,
    comment: cleaned,
    updatedAt,
  }))
}

/** Lưu quyết định Duyệt/Từ chối và ghi chú từng dòng thuốc tạm trong bộ nhớ phiên của tab hiện tại. */
export function useLineDecisions() {
  const [byCase, setByCase] = useState<AllLineDecisions>(() => parseStoredDecisions())
  const hasPendingSaveRef = useRef(false)

  useEffect(() => {
    if (!hasPendingSaveRef.current) {
      return
    }
    hasPendingSaveRef.current = false
    saveLineDecisionsJson(byCase)
  }, [byCase])

  const toggleAction = useCallback(
    (caId: string, lineKey: string, action: LineDecisionAction) => {
      hasPendingSaveRef.current = true
      const nowIso = new Date().toISOString()
      setByCase((prev) => applyLineDecisionToggle(prev, caId, lineKey, action, nowIso))
    },
    [],
  )

  const setComment = useCallback((caId: string, lineKey: string, comment: string) => {
    hasPendingSaveRef.current = true
    const nowIso = new Date().toISOString()
    setByCase((prev) => applyLineDecisionComment(prev, caId, lineKey, comment, nowIso))
  }, [])

  const getDecisionsForCase = useCallback(
    (caId: string): CaseLineDecisions => byCase[caId] ?? {},
    [byCase],
  )

  return {
    getDecisionsForCase,
    toggleAction,
    setComment,
  }
}
