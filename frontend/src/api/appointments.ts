export type AppointmentStatus =
  | 'Scheduled'
  | 'Confirmed'
  | 'Completed'
  | 'Cancelled'
  | 'NoShow'

export interface AppointmentClient {
  code: string
  name: string
}

export interface DailyAppointment {
  code: string
  start: string
  end: string
  status: AppointmentStatus
  client: AppointmentClient
  therapist_code: string | null
  room_code: string | null
}

export interface DailyAppointmentsResponse {
  date: string
  timezone: 'Australia/Sydney'
  results: DailyAppointment[]
}

export type AppointmentApiErrorKind =
  | 'invalidDate'
  | 'http'
  | 'network'
  | 'protocol'
  | 'aborted'

export class AppointmentApiError extends Error {
  readonly kind: AppointmentApiErrorKind
  readonly status?: number

  constructor(
    kind: AppointmentApiErrorKind,
    message: string,
    status?: number,
  ) {
    super(message)
    this.name = 'AppointmentApiError'
    this.kind = kind

    if (status !== undefined) {
      this.status = status
    }
  }
}

export function isAppointmentApiError(
  error: unknown,
): error is AppointmentApiError {
  return error instanceof AppointmentApiError
}

interface DateParts {
  year: number
  month: number
  day: number
}

const APPOINTMENTS_PATH = '/api/v1/appointments/'
const JSON_MEDIA_TYPE = 'application/json'
const SYDNEY_TIMEZONE = 'Australia/Sydney'
const ROOT_PROPERTIES = ['date', 'timezone', 'results'] as const
const APPOINTMENT_PROPERTIES = [
  'code',
  'start',
  'end',
  'status',
  'client',
  'therapist_code',
  'room_code',
] as const
const CLIENT_PROPERTIES = ['code', 'name'] as const
const TIMESTAMP_PATTERN =
  /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{6}))?\+([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?$/

const SYDNEY_TIME_FORMATTER = new Intl.DateTimeFormat(
  'en-US-u-ca-gregory-nu-latn',
  {
    timeZone: SYDNEY_TIMEZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  },
)

function createAppointmentError(
  kind: AppointmentApiErrorKind,
  status?: number,
): AppointmentApiError {
  let message: string

  switch (kind) {
    case 'invalidDate':
      message = 'Provide a valid date in YYYY-MM-DD format.'
      break
    case 'http':
      message =
        status === undefined
          ? 'The appointment request failed.'
          : `The appointment request failed with HTTP status ${status}.`
      break
    case 'network':
      message = 'Unable to reach the appointment service.'
      break
    case 'protocol':
      message = 'The appointment service returned an unexpected response.'
      break
    case 'aborted':
      message = 'The appointment request was aborted.'
      break
  }

  return new AppointmentApiError(kind, message, status)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function hasExactKeys(
  record: Record<string, unknown>,
  properties: readonly string[],
): boolean {
  return (
    Object.keys(record).length === properties.length &&
    properties.every((property) => Object.hasOwn(record, property))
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

function isAbortedRequest(
  signal: AbortSignal | undefined,
  error?: unknown,
): boolean {
  return signal?.aborted === true || isAbortError(error)
}

function isLeapYear(year: number): boolean {
  return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)
}

function daysInMonth(year: number, month: number): number {
  switch (month) {
    case 2:
      return isLeapYear(year) ? 29 : 28
    case 4:
    case 6:
    case 9:
    case 11:
      return 30
    default:
      return 31
  }
}

function parseCalendarDate(value: string): DateParts | null {
  if (value.length !== 10) {
    return null
  }

  const match = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/.exec(value)
  if (match === null) {
    return null
  }

  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])

  if (year < 1 || year > 9999) {
    return null
  }

  if (month < 1 || month > 12) {
    return null
  }

  if (day < 1 || day > daysInMonth(year, month)) {
    return null
  }

  return { year, month, day }
}

function parseScheduleDate(value: unknown): DateParts | null {
  if (typeof value !== 'string') {
    return null
  }

  const parts = parseCalendarDate(value)
  if (parts === null) {
    return null
  }

  if (parts.year === 1 && parts.month === 1 && parts.day === 1) {
    return null
  }

  if (parts.year === 9999 && parts.month === 12 && parts.day === 31) {
    return null
  }

  return parts
}

// A Sydney wall time must round-trip through its supplied offset. Both
// occurrences of a repeated hour are valid, but a skipped hour is not.
function matchesSydneyTime(utcSeconds: number, match: RegExpExecArray): boolean {
  const fields = SYDNEY_TIME_FORMATTER.formatToParts(utcSeconds * 1000)
  const parts = Object.fromEntries(fields.map(({ type, value }) => [type, value]))
  return (
    parts.year.padStart(4, '0') === match[1] &&
    parts.month === match[2] &&
    parts.day === match[3] &&
    parts.hour === match[4] &&
    parts.minute === match[5] &&
    parts.second === match[6]
  )
}

function parseTimestamp(value: unknown): bigint | null {
  if (typeof value !== 'string') {
    return null
  }

  const match = TIMESTAMP_PATTERN.exec(value)
  if (match === null) {
    return null
  }

  const dateParts = parseCalendarDate(`${match[1]}-${match[2]}-${match[3]}`)
  if (dateParts === null) {
    return null
  }

  const hour = Number(match[4])
  const minute = Number(match[5])
  const second = Number(match[6])
  const microsecond = match[7] === undefined ? 0 : Number(match[7])
  const offsetHour = Number(match[8])
  const offsetMinute = Number(match[9])
  const offsetSecond = match[10] === undefined ? 0 : Number(match[10])

  if (
    hour > 23 ||
    minute > 59 ||
    second > 59 ||
    offsetHour > 23 ||
    offsetMinute > 59 ||
    offsetSecond > 59
  ) {
    return null
  }

  // Parse the validated whole seconds in UTC, keeping microseconds separate.
  const localSeconds = Date.parse(value.slice(0, 19) + 'Z') / 1000
  const utcSeconds =
    localSeconds - (offsetHour * 3600 + offsetMinute * 60 + offsetSecond)

  if (!Number.isFinite(utcSeconds) || !matchesSydneyTime(utcSeconds, match)) {
    return null
  }

  return BigInt(utcSeconds) * 1_000_000n + BigInt(microsecond)
}

function isNonBlankString(
  value: unknown,
  maxCodePoints: number,
): value is string {
  return (
    typeof value === 'string' &&
    value.length > 0 &&
    value.trim().length > 0 &&
    Array.from(value).length <= maxCodePoints
  )
}

function isNullableCode(value: unknown): value is string | null {
  return value === null || isNonBlankString(value, 20)
}

function parseAppointmentStatus(value: unknown): AppointmentStatus | null {
  switch (value) {
    case 'Scheduled':
    case 'Confirmed':
    case 'Completed':
    case 'Cancelled':
    case 'NoShow':
      return value
    default:
      return null
  }
}

function parseClient(value: unknown): AppointmentClient | null {
  if (!isRecord(value) || !hasExactKeys(value, CLIENT_PROPERTIES)) {
    return null
  }

  const code = value.code
  const name = value.name

  if (!isNonBlankString(code, 20) || !isNonBlankString(name, 150)) {
    return null
  }

  return { code, name }
}

function parseAppointment(
  value: unknown,
  requestedDate: string,
): DailyAppointment | null {
  if (!isRecord(value) || !hasExactKeys(value, APPOINTMENT_PROPERTIES)) {
    return null
  }

  const code = value.code
  const start = value.start
  const end = value.end
  const status = parseAppointmentStatus(value.status)
  const client = parseClient(value.client)
  const therapistCode = value.therapist_code
  const roomCode = value.room_code

  if (
    !isNonBlankString(code, 20) ||
    status === null ||
    client === null ||
    !isNullableCode(therapistCode) ||
    !isNullableCode(roomCode) ||
    typeof start !== 'string' ||
    typeof end !== 'string'
  ) {
    return null
  }

  const startInstant = parseTimestamp(start)
  const endInstant = parseTimestamp(end)

  if (startInstant === null || endInstant === null) {
    return null
  }

  if (endInstant <= startInstant) {
    return null
  }

  if (start.slice(0, 10) !== requestedDate) {
    return null
  }

  return {
    code,
    start,
    end,
    status,
    client,
    therapist_code: therapistCode,
    room_code: roomCode,
  }
}

function validateDailyAppointments(
  payload: unknown,
  requestedDate: string,
): DailyAppointmentsResponse {
  if (!isRecord(payload) || !hasExactKeys(payload, ROOT_PROPERTIES)) {
    throw createAppointmentError('protocol', 200)
  }

  const date = payload.date
  const timezone = payload.timezone
  const results = payload.results

  if (
    typeof date !== 'string' ||
    date !== requestedDate ||
    timezone !== SYDNEY_TIMEZONE ||
    !Array.isArray(results)
  ) {
    throw createAppointmentError('protocol', 200)
  }

  const appointments: DailyAppointment[] = []
  const seenCodes = new Set<string>()

  for (const item of results) {
    const appointment = parseAppointment(item, requestedDate)

    if (appointment === null || seenCodes.has(appointment.code)) {
      throw createAppointmentError('protocol', 200)
    }

    seenCodes.add(appointment.code)
    appointments.push(appointment)
  }

  return {
    date: requestedDate,
    timezone: SYDNEY_TIMEZONE,
    results: appointments,
  }
}

function ensureSuccessStatus(response: Response): void {
  if (response.status === 200) {
    return
  }

  if (response.status >= 200 && response.status < 300) {
    throw createAppointmentError('protocol', response.status)
  }

  throw createAppointmentError('http', response.status)
}

function hasJsonContentType(response: Response): boolean {
  const contentType = response.headers.get('Content-Type')

  if (contentType === null) {
    return false
  }

  const parameterIndex = contentType.indexOf(';')
  const mediaType =
    parameterIndex === -1
      ? contentType
      : contentType.slice(0, parameterIndex)

  return mediaType.trim().toLowerCase() === JSON_MEDIA_TYPE
}

async function readJsonResponse(
  response: Response,
  signal?: AbortSignal,
): Promise<unknown> {
  if (!hasJsonContentType(response)) {
    throw createAppointmentError('protocol', response.status)
  }

  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  if (!signal) {
    try {
      return await response.json()
    } catch (error) {
      if (isAbortedRequest(signal, error)) {
        throw createAppointmentError('aborted')
      }

      throw createAppointmentError('protocol', response.status)
    }
  }

  let abortHandler: (() => void) | undefined

  const abortPromise = new Promise<never>((_, reject) => {
    abortHandler = () => {
      reject(createAppointmentError('aborted'))
    }
    signal.addEventListener('abort', abortHandler, { once: true })
  })

  try {
    const jsonPromise = response.json()
    const payload = await Promise.race([jsonPromise, abortPromise])

    if (signal.aborted) {
      throw createAppointmentError('aborted')
    }

    return payload
  } catch (error) {
    if (error instanceof AppointmentApiError) {
      throw error
    }

    if (isAbortedRequest(signal, error)) {
      throw createAppointmentError('aborted')
    }

    throw createAppointmentError('protocol', response.status)
  } finally {
    if (abortHandler) {
      signal.removeEventListener('abort', abortHandler)
    }
  }
}

async function sendRequest(
  date: string,
  signal?: AbortSignal,
): Promise<Response> {
  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  const searchParams = new URLSearchParams({ date })
  const url = `${APPOINTMENTS_PATH}?${searchParams.toString()}`

  let response: Response

  try {
    response = await fetch(url, {
      method: 'GET',
      headers: { Accept: JSON_MEDIA_TYPE },
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
      signal,
    })
  } catch (error) {
    if (isAbortedRequest(signal, error)) {
      throw createAppointmentError('aborted')
    }

    throw createAppointmentError('network')
  }

  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  return response
}

export async function getDailyAppointments(
  date: string,
  signal?: AbortSignal,
): Promise<DailyAppointmentsResponse> {
  const requestedDateParts = parseScheduleDate(date)

  if (requestedDateParts === null) {
    throw createAppointmentError('invalidDate')
  }

  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  const response = await sendRequest(date, signal)
  ensureSuccessStatus(response)
  const payload = await readJsonResponse(response, signal)

  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  const validatedResponse = validateDailyAppointments(payload, date)

  if (signal?.aborted) {
    throw createAppointmentError('aborted')
  }

  return validatedResponse
}
