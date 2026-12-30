import type {
  AppointmentStatus,
  DailyAppointment,
} from '../../api/appointments'
import { parseInstantToMicroseconds } from './scheduleDates'

export interface DailyScheduleSummary {
  total: number
  confirmed: number
  upcoming: number
}

export interface ScheduleFilters {
  search: string
  status: AppointmentStatus | ''
  therapistCode: string
}

const APPOINTMENT_STATUS_LABELS: Record<AppointmentStatus, string> = {
  Scheduled: 'Scheduled',
  Confirmed: 'Confirmed',
  Completed: 'Completed',
  Cancelled: 'Cancelled',
  NoShow: 'No show',
}

export function getDailyScheduleSummary(
  appointments: readonly DailyAppointment[],
  nowMs: number,
): DailyScheduleSummary {
  const nowMicroseconds = parseInstantToMicroseconds(nowMs)
  let confirmed = 0
  let upcoming = 0

  for (const appointment of appointments) {
    if (appointment.status !== 'Confirmed') {
      continue
    }

    confirmed += 1

    if (parseInstantToMicroseconds(appointment.start) > nowMicroseconds) {
      upcoming += 1
    }
  }

  return {
    total: appointments.length,
    confirmed,
    upcoming,
  }
}

export function getNextAppointment(
  appointments: readonly DailyAppointment[],
  nowMs: number,
): DailyAppointment | null {
  const nowMicroseconds = parseInstantToMicroseconds(nowMs)

  for (const appointment of appointments) {
    if (
      appointment.status === 'Confirmed' &&
      parseInstantToMicroseconds(appointment.start) > nowMicroseconds
    ) {
      return appointment
    }
  }

  return null
}

export function filterAppointments(
  appointments: readonly DailyAppointment[],
  filters: Readonly<ScheduleFilters>,
): DailyAppointment[] {
  const search = filters.search.trim().toLowerCase()
  const status = filters.status
  const therapistCode = filters.therapistCode

  return appointments.filter((appointment) => {
    if (status !== '' && appointment.status !== status) {
      return false
    }

    if (
      therapistCode !== '' &&
      appointment.therapist_code !== therapistCode
    ) {
      return false
    }

    if (search === '') {
      return true
    }

    return (
      appointment.code.toLowerCase().includes(search) ||
      appointment.client.code.toLowerCase().includes(search) ||
      appointment.client.name.toLowerCase().includes(search)
    )
  })
}

export function getTherapistCodes(
  appointments: readonly DailyAppointment[],
): string[] {
  const codes: string[] = []
  const seen = new Set<string>()

  for (const appointment of appointments) {
    const code = appointment.therapist_code

    if (code !== null && !seen.has(code)) {
      seen.add(code)
      codes.push(code)
    }
  }

  return codes
}

export function resolveAppointmentSelection(
  visibleAppointments: readonly DailyAppointment[],
  selectedCode: string | null,
  nowMs: number,
): DailyAppointment | null {
  if (selectedCode !== null) {
    const selected = visibleAppointments.find(
      (appointment) => appointment.code === selectedCode,
    )

    if (selected !== undefined) {
      return selected
    }
  }

  const next = getNextAppointment(visibleAppointments, nowMs)

  if (next !== null) {
    return next
  }

  return visibleAppointments.length > 0 ? visibleAppointments[0] : null
}

export function getAppointmentStatusLabel(
  status: AppointmentStatus,
): string {
  return APPOINTMENT_STATUS_LABELS[status]
}
