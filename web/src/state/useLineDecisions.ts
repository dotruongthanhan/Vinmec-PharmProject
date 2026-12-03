import { useCallback, useState } from 'react'
import { loadLineDecisionsJson, saveLineDecisionsJson } from '@/lib/prefs'

export type LineDecisionAction = 'duyet' | 'giu' | 'xoa'

export interface LineDecision {
  action: LineDecisionAction | null
  comment: string
  updatedAt: string
}

export type CaseLineDecisions = Record<string, LineDecision>

export const MAX_LINE_COMMENT_LEN = 500

const VALID_ACTIONS: ReadonlySet<string> = new Set<LineDecisionAction>(['duyet', 'giu', 'xoa'])

export const LINE_DECISION_LABELS: Record<LineDecisionAction, string> = {
  duyet: 'Duyệt',
  giu: 'Giữ',
  xoa: 'Xoá',
}

function sanitizeComment(raw: unknown): string {
  if (typeof raw !== 'string') return ''
  return raw.slice(0, MAX_LINE_COMMENT_LEN)
}

function parseStoredDecisions(): Record<string, CaseLineDecisions> {
  const parsed = loadLineDecisionsJson()
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
  const clean: Record<string, CaseLineDecisions> = {}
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

function persistDecisions(all: Record<string, CaseLineDecisions>): void {
  saveLineDecisionsJson(all)
}

/** Lưu quyết định Duyệt/Giữ/Xoá và ghi chú từng dòng thuốc trên trình duyệt phục vụ demo. */
export function useLineDecisions() {
  const [byCase, setByCase] = useState<Record<string, CaseLineDecisions>>(() =>
    parseStoredDecisions(),
  )

  const updateLine = useCallback(
    (
      caId: string,
      lineKey: string,
      updater: (current: LineDecision | undefined) => LineDecision | null,
    ) => {
      setByCase((prev) => {
        const currentCase = prev[caId] ?? {}
        const nextEntry = updater(currentCase[lineKey])
        const nextCase: CaseLineDecisions = { ...currentCase }
        if (nextEntry === null || (nextEntry.action === null && !nextEntry.comment.trim())) {
          delete nextCase[lineKey]
        } else {
          nextCase[lineKey] = nextEntry
        }
        const nextAll = { ...prev }
        if (Object.keys(nextCase).length === 0) {
          delete nextAll[caId]
        } else {
          nextAll[caId] = nextCase
        }
        persistDecisions(nextAll)
        return nextAll
      })
    },
    [],
  )

  const toggleAction = useCallback(
    (caId: string, lineKey: string, action: LineDecisionAction) => {
      updateLine(caId, lineKey, (current) => {
        const nextAction = current?.action === action ? null : action
        return {
          action: nextAction,
          comment: current?.comment ?? '',
          updatedAt: new Date().toISOString(),
        }
      })
    },
    [updateLine],
  )

  const setComment = useCallback(
    (caId: string, lineKey: string, comment: string) => {
      const cleaned = sanitizeComment(comment).trim()
      updateLine(caId, lineKey, (current) => ({
        action: current?.action ?? null,
        comment: cleaned,
        updatedAt: new Date().toISOString(),
      }))
    },
    [updateLine],
  )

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
