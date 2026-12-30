import { useCallback, useEffect, useRef } from 'react'
import type { SessionState } from './session'

export const SESSION_TIMEOUT_MS = 30 * 60 * 1000

export interface SessionTimeoutControls {
  isExpired: () => boolean
}

export function useSessionTimeout(
  session: SessionState,
  sessionEpoch: number,
  onTimeout: (expectedEpoch: number) => void,
): SessionTimeoutControls {
  const deadlineRef = useRef<number | null>(null)
  const timerRef = useRef<number | null>(null)
  const generationRef = useRef(0)

  const isExpired = useCallback((): boolean => {
    const deadline = deadlineRef.current
    return deadline !== null && Date.now() >= deadline
  }, [])

  useEffect(() => {
    const isAuthenticated =
      session.status === 'ready' || session.status === 'unavailable'

    if (!isAuthenticated) {
      deadlineRef.current = null

      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current)
        timerRef.current = null
      }

      return
    }

    const generation = generationRef.current + 1
    generationRef.current = generation

    const clearTimer = (): void => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }

    const isCurrent = (): boolean => generationRef.current === generation

    const triggerLock = (): void => {
      if (!isCurrent() || deadlineRef.current === null) {
        return
      }

      deadlineRef.current = null
      clearTimer()
      onTimeout(sessionEpoch)
    }

    const schedule = (): void => {
      if (!isCurrent()) {
        return
      }

      const deadline = deadlineRef.current
      if (deadline === null) {
        return
      }

      clearTimer()

      const remaining = deadline - Date.now()

      if (remaining <= 0) {
        triggerLock()
        return
      }

      timerRef.current = window.setTimeout(schedule, remaining)
    }

    const checkDeadline = (): void => {
      if (!isCurrent()) {
        return
      }

      const deadline = deadlineRef.current
      if (deadline === null) {
        return
      }

      if (Date.now() >= deadline) {
        triggerLock()
        return
      }

      schedule()
    }

    const handleVisibilityChange = (): void => {
      if (document.visibilityState === 'visible') {
        checkDeadline()
      }
    }

    const handleFocus = (): void => {
      checkDeadline()
    }

    deadlineRef.current = Date.now() + SESSION_TIMEOUT_MS
    schedule()
    document.addEventListener('visibilitychange', handleVisibilityChange)
    window.addEventListener('focus', handleFocus)

    return () => {
      generationRef.current += 1
      deadlineRef.current = null
      clearTimer()
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      window.removeEventListener('focus', handleFocus)
    }
  }, [session, sessionEpoch, onTimeout])

  return { isExpired }
}
