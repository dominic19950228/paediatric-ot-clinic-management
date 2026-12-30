import type {
  AppointmentStatus,
  DailyAppointment,
} from '../../api/appointments'
import { formatScheduleDate } from './scheduleDates'
import { filterAppointments } from './scheduleLogic'
import type { ScheduleFilters } from './scheduleLogic'

export type ScheduleLoadStatus =
  | 'loading'
  | 'ready'
  | 'error'
  | 'forbidden'

export type ScheduleErrorKind =
  | 'invalidDate'
  | 'network'
  | 'server'
  | 'protocol'
  | 'request'

export type DailyScheduleState =
  | {
      status: 'loading'
      date: string
      filters: ScheduleFilters
      selectedCode: null
    }
  | {
      status: 'ready'
      date: string
      filters: ScheduleFilters
      selectedCode: string | null
      appointments: readonly DailyAppointment[]
    }
  | {
      status: 'error'
      date: string
      filters: ScheduleFilters
      selectedCode: null
      error: ScheduleErrorKind
    }
  | {
      status: 'forbidden'
      date: string
      filters: ScheduleFilters
      selectedCode: null
    }

export type ScheduleAction =
  | {
      type: 'DATE_CHANGED'
      date: string
    }
  | {
      type: 'REQUEST_STARTED'
      date?: string
    }
  | {
      type: 'REQUEST_SUCCEEDED'
      date?: string
      appointments: readonly DailyAppointment[]
    }
  | {
      type: 'REQUEST_FAILED'
      date?: string
      error: ScheduleErrorKind
    }
  | {
      type: 'REQUEST_FORBIDDEN'
      date?: string
    }
  | {
      type: 'SEARCH_CHANGED'
      search: string
    }
  | {
      type: 'STATUS_FILTER_CHANGED'
      status: AppointmentStatus | ''
    }
  | {
      type: 'THERAPIST_FILTER_CHANGED'
      therapistCode: string
    }
  | {
      type: 'FILTERS_CLEARED'
    }
  | {
      type: 'APPOINTMENT_SELECTED'
      code: string
    }
  | {
      type: 'SELECTION_CLEARED'
    }

function assertNever(value: never): never {
  throw new Error(`Unexpected schedule value: ${String(value)}`)
}

function createEmptyFilters(): ScheduleFilters {
  return {
    search: '',
    status: '',
    therapistCode: '',
  }
}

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

function matchesSelectedDate(
  state: DailyScheduleState,
  date: string | undefined,
): boolean {
  return date === undefined || date === state.date
}

function filtersMatch(
  first: ScheduleFilters,
  second: ScheduleFilters,
): boolean {
  return (
    first.search === second.search &&
    first.status === second.status &&
    first.therapistCode === second.therapistCode
  )
}

function applyFilters(
  state: DailyScheduleState,
  nextFilters: ScheduleFilters,
): DailyScheduleState {
  if (filtersMatch(state.filters, nextFilters)) {
    return state
  }

  switch (state.status) {
    case 'ready': {
      const selectedCode = state.selectedCode

      if (
        selectedCode !== null &&
        !filterAppointments(state.appointments, nextFilters).some(
          (appointment) => appointment.code === selectedCode,
        )
      ) {
        return {
          ...state,
          filters: nextFilters,
          selectedCode: null,
        }
      }

      return {
        ...state,
        filters: nextFilters,
      }
    }
    case 'loading':
    case 'error':
    case 'forbidden':
      return {
        ...state,
        filters: nextFilters,
      }
    default:
      return assertNever(state)
  }
}

export function createInitialScheduleState(
  date: string,
): DailyScheduleState {
  return {
    status: 'loading',
    date,
    filters: createEmptyFilters(),
    selectedCode: null,
  }
}

export function scheduleReducer(
  state: DailyScheduleState,
  action: ScheduleAction,
): DailyScheduleState {
  switch (action.type) {
    case 'DATE_CHANGED': {
      if (action.date === state.date) {
        return state
      }

      if (!isValidScheduleDate(action.date)) {
        return state
      }

      return createInitialScheduleState(action.date)
    }

    case 'REQUEST_STARTED': {
      if (!matchesSelectedDate(state, action.date)) {
        return state
      }

      if (state.status === 'loading') {
        return state
      }

      return {
        status: 'loading',
        date: state.date,
        filters: state.filters,
        selectedCode: null,
      }
    }

    case 'REQUEST_SUCCEEDED': {
      if (!matchesSelectedDate(state, action.date)) {
        return state
      }

      return {
        status: 'ready',
        date: state.date,
        filters: state.filters,
        selectedCode: null,
        appointments: action.appointments,
      }
    }

    case 'REQUEST_FAILED': {
      if (!matchesSelectedDate(state, action.date)) {
        return state
      }

      return {
        status: 'error',
        date: state.date,
        filters: state.filters,
        selectedCode: null,
        error: action.error,
      }
    }

    case 'REQUEST_FORBIDDEN': {
      if (!matchesSelectedDate(state, action.date)) {
        return state
      }

      return {
        status: 'forbidden',
        date: state.date,
        filters: state.filters,
        selectedCode: null,
      }
    }

    case 'SEARCH_CHANGED':
      return applyFilters(state, {
        ...state.filters,
        search: action.search,
      })

    case 'STATUS_FILTER_CHANGED':
      return applyFilters(state, {
        ...state.filters,
        status: action.status,
      })

    case 'THERAPIST_FILTER_CHANGED':
      return applyFilters(state, {
        ...state.filters,
        therapistCode: action.therapistCode,
      })

    case 'FILTERS_CLEARED':
      return applyFilters(state, createEmptyFilters())

    case 'APPOINTMENT_SELECTED': {
      if (state.status !== 'ready' || state.selectedCode === action.code) {
        return state
      }

      const visibleAppointments = filterAppointments(
        state.appointments,
        state.filters,
      )

      if (
        !visibleAppointments.some(
          (appointment) => appointment.code === action.code,
        )
      ) {
        return state
      }

      return {
        ...state,
        selectedCode: action.code,
      }
    }

    case 'SELECTION_CLEARED': {
      if (state.status !== 'ready' || state.selectedCode === null) {
        return state
      }

      return {
        ...state,
        selectedCode: null,
      }
    }

    default:
      return assertNever(action)
  }
}
