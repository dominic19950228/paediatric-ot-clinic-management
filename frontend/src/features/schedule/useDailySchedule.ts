import {
  useCallback,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from 'react'
import {
  getDailyAppointments,
  isAppointmentApiError,
} from '../../api/appointments'
import type {
  AppointmentStatus,
  DailyAppointment,
} from '../../api/appointments'
import {
  formatScheduleDate,
  getSydneyDate,
  shiftScheduleDate,
} from './scheduleDates'
import {
  filterAppointments,
  getDailyScheduleSummary,
  getNextAppointment,
  getTherapistCodes,
  resolveAppointmentSelection,
} from './scheduleLogic'
import type {
  DailyScheduleSummary,
  ScheduleFilters,
} from './scheduleLogic'
import {
  createInitialScheduleState,
  scheduleReducer,
} from './scheduleState'
import type {
  DailyScheduleState,
  ScheduleAction,
  ScheduleErrorKind,
  ScheduleLoadStatus,
} from './scheduleState'

export interface UseDailyScheduleResult {
  date: string
  status: ScheduleLoadStatus
  error: ScheduleErrorKind | null
  appointments: readonly DailyAppointment[]
  visibleAppointments: readonly DailyAppointment[]
  filters: ScheduleFilters
  summary: DailyScheduleSummary
  nextAppointment: DailyAppointment | null
  selectedAppointment: DailyAppointment | null
  therapistCodes: readonly string[]
  nowMs: number
  canGoPrevious: boolean
  canGoNext: boolean
  setDate: (date: string) => void
  goToPreviousDay: () => void
  goToNextDay: () => void
  goToToday: () => void
  setSearch: (value: string) => void
  setStatusFilter: (status: AppointmentStatus | '') => void
  setTherapistFilter: (code: string) => void
  clearFilters: () => void
  selectAppointment: (code: string) => void
  clearSelection: () => void
  reload: () => void
}

type ScheduleFailure =
  | { status: 'forbidden' }
  | { status: 'error'; error: ScheduleErrorKind }

function isValidScheduleDate(date: string): boolean {
  if (typeof date !== 'string') {
    return false
  }

  try {
    formatScheduleDate(date)
    return true
  } catch {
    return false
  }
}

function resolveInitialScheduleDate(initialDate: string | undefined): string {
  if (
    initialDate !== undefined &&
    typeof initialDate === 'string' &&
    isValidScheduleDate(initialDate)
  ) {
    return initialDate
  }

  return getSydneyDate(Date.now())
}

function createInitialState(
  initialDate: string | undefined,
): DailyScheduleState {
  return createInitialScheduleState(
    resolveInitialScheduleDate(initialDate),
  )
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

function classifyScheduleError(error: unknown): ScheduleFailure {
  if (isAppointmentApiError(error)) {
    switch (error.kind) {
      case 'invalidDate':
        return { status: 'error', error: 'invalidDate' }
      case 'network':
        return { status: 'error', error: 'network' }
      case 'protocol':
        return { status: 'error', error: 'protocol' }
      case 'aborted':
        return { status: 'error', error: 'network' }
      case 'http': {
        const status = error.status

        if (status === 400) {
          return { status: 'error', error: 'invalidDate' }
        }

        if (status === 403) {
          return { status: 'forbidden' }
        }

        if (
          status === 429 ||
          (status !== undefined && status >= 500 && status < 600)
        ) {
          return { status: 'error', error: 'server' }
        }

        return { status: 'error', error: 'request' }
      }
      default:
        return { status: 'error', error: 'protocol' }
    }
  }

  if (isAbortError(error)) {
    return { status: 'error', error: 'network' }
  }

  return { status: 'error', error: 'protocol' }
}

export function useDailySchedule(
  initialDate?: string,
): UseDailyScheduleResult {
  const [state, dispatch] = useReducer(
    scheduleReducer,
    initialDate,
    createInitialState,
  )
  const [requestRevision, setRequestRevision] = useState(0)
  const [nowMs, setNowMs] = useState(() => Date.now())
  const stateRef = useRef(state)
  const mountedRef = useRef(true)
  const generationRef = useRef(0)
  const controllerRef = useRef<AbortController | null>(null)

  const applyAction = useCallback((action: ScheduleAction): void => {
    const previousState = stateRef.current
    const nextState = scheduleReducer(previousState, action)
    stateRef.current = nextState
    dispatch(action)
  }, [])

  const refreshNow = useCallback((): void => {
    setNowMs(Date.now())
  }, [])

  const cancelActiveRequest = useCallback((): void => {
    generationRef.current += 1
    const controller = controllerRef.current
    controllerRef.current = null

    if (controller !== null) {
      controller.abort()
    }
  }, [])

  const setDate = useCallback(
    (date: string): void => {
      if (!isValidScheduleDate(date)) {
        return
      }

      if (date === stateRef.current.date) {
        return
      }

      cancelActiveRequest()
      applyAction({ type: 'DATE_CHANGED', date })
      setRequestRevision((revision) => revision + 1)
    },
    [applyAction, cancelActiveRequest],
  )

  const goToPreviousDay = useCallback((): void => {
    const previousDate = shiftScheduleDate(stateRef.current.date, -1)

    if (previousDate !== null) {
      setDate(previousDate)
    }
  }, [setDate])

  const goToNextDay = useCallback((): void => {
    const nextDate = shiftScheduleDate(stateRef.current.date, 1)

    if (nextDate !== null) {
      setDate(nextDate)
    }
  }, [setDate])

  const goToToday = useCallback((): void => {
    setDate(getSydneyDate(Date.now()))
  }, [setDate])

  const setSearch = useCallback(
    (value: string): void => {
      applyAction({ type: 'SEARCH_CHANGED', search: value })
    },
    [applyAction],
  )

  const setStatusFilter = useCallback(
    (status: AppointmentStatus | ''): void => {
      applyAction({ type: 'STATUS_FILTER_CHANGED', status })
    },
    [applyAction],
  )

  const setTherapistFilter = useCallback(
    (code: string): void => {
      applyAction({ type: 'THERAPIST_FILTER_CHANGED', therapistCode: code })
    },
    [applyAction],
  )

  const clearFilters = useCallback((): void => {
    applyAction({ type: 'FILTERS_CLEARED' })
  }, [applyAction])

  const selectAppointment = useCallback(
    (code: string): void => {
      applyAction({ type: 'APPOINTMENT_SELECTED', code })
    },
    [applyAction],
  )

  const clearSelection = useCallback((): void => {
    applyAction({ type: 'SELECTION_CLEARED' })
  }, [applyAction])

  const reload = useCallback((): void => {
    const currentState = stateRef.current

    if (currentState.status === 'loading') {
      return
    }

    cancelActiveRequest()
    applyAction({ type: 'REQUEST_STARTED', date: currentState.date })
    setRequestRevision((revision) => revision + 1)
  }, [applyAction, cancelActiveRequest])

  useEffect(() => {
    mountedRef.current = true

    return () => {
      mountedRef.current = false
      generationRef.current += 1
      const controller = controllerRef.current
      controllerRef.current = null

      if (controller !== null) {
        controller.abort()
      }
    }
  }, [])

  useEffect(() => {
    const requestDate = state.date
    const generation = generationRef.current + 1
    generationRef.current = generation

    const previousController = controllerRef.current

    if (previousController !== null) {
      controllerRef.current = null
      previousController.abort()
    }

    const controller = new AbortController()
    controllerRef.current = controller
    let settled = false

    const isCurrent = (): boolean =>
      mountedRef.current &&
      generationRef.current === generation &&
      controllerRef.current === controller &&
      !controller.signal.aborted &&
      stateRef.current.date === requestDate

    const run = async (): Promise<void> => {
      try {
        const response = await getDailyAppointments(
          requestDate,
          controller.signal,
        )

        if (!isCurrent()) {
          return
        }

        const appointments = response.results

        applyAction({
          type: 'REQUEST_SUCCEEDED',
          date: requestDate,
          appointments,
        })

        const therapistCode = stateRef.current.filters.therapistCode

        if (
          therapistCode !== '' &&
          !getTherapistCodes(appointments).includes(therapistCode)
        ) {
          applyAction({
            type: 'THERAPIST_FILTER_CHANGED',
            therapistCode: '',
          })
        }

        refreshNow()
      } catch (error) {
        if (!isCurrent()) {
          return
        }

        const failure = classifyScheduleError(error)

        if (failure.status === 'forbidden') {
          applyAction({
            type: 'REQUEST_FORBIDDEN',
            date: requestDate,
          })
        } else {
          applyAction({
            type: 'REQUEST_FAILED',
            date: requestDate,
            error: failure.error,
          })
        }
      } finally {
        settled = true

        if (controllerRef.current === controller) {
          controllerRef.current = null
        }
      }
    }

    void run()

    return () => {
      if (controllerRef.current === controller) {
        controllerRef.current = null
      }

      if (!settled && !controller.signal.aborted) {
        controller.abort()
      }

      if (generationRef.current === generation) {
        generationRef.current += 1
      }
    }
  }, [applyAction, refreshNow, requestRevision, state.date])

  useEffect(() => {
    let cancelled = false
    let timerId: number | null = null

    const clearTimer = (): void => {
      if (timerId !== null) {
        window.clearTimeout(timerId)
        timerId = null
      }
    }

    const scheduleNext = (): void => {
      if (cancelled) {
        return
      }

      clearTimer()

      if (document.visibilityState === 'hidden') {
        return
      }

      const now = Date.now()
      const delay = 60_000 - (now % 60_000)
      timerId = window.setTimeout(tick, delay)
    }

    const tick = (): void => {
      if (cancelled) {
        return
      }

      timerId = null
      refreshNow()
      scheduleNext()
    }

    const refresh = (): void => {
      if (cancelled) {
        return
      }

      refreshNow()
      scheduleNext()
    }

    const handleFocus = (): void => {
      refresh()
    }

    const handleVisibilityChange = (): void => {
      if (document.visibilityState === 'visible') {
        refresh()
      } else {
        clearTimer()
      }
    }

    if (document.visibilityState !== 'hidden') {
      scheduleNext()
    }

    window.addEventListener('focus', handleFocus)
    document.addEventListener('visibilitychange', handleVisibilityChange)

    return () => {
      cancelled = true
      clearTimer()
      window.removeEventListener('focus', handleFocus)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
    }
  }, [refreshNow])

  const appointments = useMemo<readonly DailyAppointment[]>(
    () => (state.status === 'ready' ? state.appointments : []),
    [state],
  )

  const visibleAppointments = useMemo<readonly DailyAppointment[]>(
    () =>
      state.status === 'ready'
        ? filterAppointments(state.appointments, state.filters)
        : [],
    [state],
  )

  const summary = useMemo<DailyScheduleSummary>(() => {
    if (state.status !== 'ready') {
      return { total: 0, confirmed: 0, upcoming: 0 }
    }

    return getDailyScheduleSummary(state.appointments, nowMs)
  }, [nowMs, state])

  const nextAppointment = useMemo<DailyAppointment | null>(
    () =>
      state.status === 'ready'
        ? getNextAppointment(state.appointments, nowMs)
        : null,
    [nowMs, state],
  )

  const selectedAppointment = useMemo<DailyAppointment | null>(
    () =>
      state.status === 'ready'
        ? resolveAppointmentSelection(
            visibleAppointments,
            state.selectedCode,
            nowMs,
          )
        : null,
    [nowMs, state, visibleAppointments],
  )

  const therapistCodes = useMemo<readonly string[]>(
    () =>
      state.status === 'ready' ? getTherapistCodes(state.appointments) : [],
    [state],
  )

  const canGoPrevious = useMemo(
    () => shiftScheduleDate(state.date, -1) !== null,
    [state.date],
  )

  const canGoNext = useMemo(
    () => shiftScheduleDate(state.date, 1) !== null,
    [state.date],
  )

  const error: ScheduleErrorKind | null =
    state.status === 'error' ? state.error : null

  return {
    date: state.date,
    status: state.status,
    error,
    appointments,
    visibleAppointments,
    filters: state.filters,
    summary,
    nextAppointment,
    selectedAppointment,
    therapistCodes,
    nowMs,
    canGoPrevious,
    canGoNext,
    setDate,
    goToPreviousDay,
    goToNextDay,
    goToToday,
    setSearch,
    setStatusFilter,
    setTherapistFilter,
    clearFilters,
    selectAppointment,
    clearSelection,
    reload,
  }
}
