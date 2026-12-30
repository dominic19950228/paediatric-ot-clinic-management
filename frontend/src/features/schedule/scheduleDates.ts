import type { DailyAppointment } from '../../api/appointments'

export const SCHEDULE_TIMEZONE = 'Australia/Sydney'

interface DateParts {
  year: number
  month: number
  day: number
}

interface SydneyParts extends DateParts {
  hour: number
  minute: number
  second: number
  era: string
}

const INVALID_SCHEDULE_DATE_MESSAGE = 'Invalid schedule date.'
const INVALID_INSTANT_MESSAGE = 'Invalid instant.'
const INVALID_TIMESTAMP_MESSAGE = 'Invalid timestamp.'

const INSTANT_PATTERN =
  /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?(?:(Z)|([+-])([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?)$/

const SYDNEY_PARTS_FORMATTER = new Intl.DateTimeFormat(
  'en-US-u-ca-gregory-nu-latn',
  {
    timeZone: SCHEDULE_TIMEZONE,
    era: 'short',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  },
)

const SCHEDULE_HEADING_FORMATTER = new Intl.DateTimeFormat('en-AU', {
  timeZone: 'UTC',
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})

const MONTH_SHORT_FORMATTER = new Intl.DateTimeFormat('en-AU', {
  timeZone: 'UTC',
  month: 'short',
})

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
  if (typeof value !== 'string' || value.length !== 10) {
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

function parseScheduleDate(value: string): DateParts | null {
  const parts = parseCalendarDate(value)

  return parts !== null && isWithinSupportedRange(parts) ? parts : null
}

function isWithinSupportedRange(parts: DateParts): boolean {
  if (parts.year < 1 || parts.year > 9999) {
    return false
  }

  if (parts.year === 1 && parts.month === 1 && parts.day === 1) {
    return false
  }

  if (parts.year === 9999 && parts.month === 12 && parts.day === 31) {
    return false
  }

  return true
}

function formatDateParts(parts: DateParts): string {
  const year = String(parts.year).padStart(4, '0')
  const month = String(parts.month).padStart(2, '0')
  const day = String(parts.day).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function daysFromCivil(year: number, month: number, day: number): number {
  const adjustedYear = month <= 2 ? year - 1 : year
  const era = Math.floor(adjustedYear / 400)
  const yearOfEra = adjustedYear - era * 400
  const adjustedMonth = month > 2 ? month - 3 : month + 9
  const dayOfYear = Math.floor((153 * adjustedMonth + 2) / 5) + day - 1
  const dayOfEra =
    yearOfEra * 365 +
    Math.floor(yearOfEra / 4) -
    Math.floor(yearOfEra / 100) +
    dayOfYear

  return era * 146097 + dayOfEra - 719468
}

function floorDivide(value: bigint, divisor: bigint): bigint {
  const quotient = value / divisor
  const remainder = value % divisor
  return remainder < 0n ? quotient - 1n : quotient
}

function parseInstantString(value: string): bigint | null {
  const match = INSTANT_PATTERN.exec(value)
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
  const microsecond =
    match[7] === undefined ? 0 : Number(match[7].padEnd(6, '0'))

  if (hour > 23 || minute > 59 || second > 59) {
    return null
  }

  let offsetSeconds = 0

  if (match[8] !== 'Z') {
    const offsetHour = Number(match[10])
    const offsetMinute = Number(match[11])
    const offsetSecond = match[12] === undefined ? 0 : Number(match[12])

    if (offsetHour > 23 || offsetMinute > 59 || offsetSecond > 59) {
      return null
    }

    const magnitude =
      offsetHour * 3600 + offsetMinute * 60 + offsetSecond
    offsetSeconds = match[9] === '-' ? -magnitude : magnitude
  }

  const days = daysFromCivil(dateParts.year, dateParts.month, dateParts.day)
  const localSeconds = days * 86400 + hour * 3600 + minute * 60 + second
  const utcSeconds = localSeconds - offsetSeconds

  return BigInt(utcSeconds) * 1_000_000n + BigInt(microsecond)
}

export function parseInstantToMicroseconds(
  instant: string | number,
): bigint {
  if (typeof instant === 'string') {
    const parsed = parseInstantString(instant)

    if (parsed === null) {
      throw new RangeError(INVALID_INSTANT_MESSAGE)
    }

    return parsed
  }

  if (typeof instant === 'number' && Number.isFinite(instant)) {
    const wholeMilliseconds = Math.trunc(instant)
    const fractionalMilliseconds = instant - wholeMilliseconds
    let microseconds = BigInt(wholeMilliseconds) * 1000n

    if (fractionalMilliseconds !== 0) {
      microseconds += BigInt(
        Math.trunc(fractionalMilliseconds * 1000),
      )
    }

    return microseconds
  }

  throw new RangeError(INVALID_INSTANT_MESSAGE)
}

function instantToDate(microseconds: bigint): Date {
  const milliseconds = Number(floorDivide(microseconds, 1000n))
  const date = new Date(milliseconds)

  if (Number.isNaN(date.getTime())) {
    throw new RangeError(INVALID_INSTANT_MESSAGE)
  }

  return date
}

function getSydneyParts(date: Date): SydneyParts | null {
  let year = Number.NaN
  let month = Number.NaN
  let day = Number.NaN
  let hour = Number.NaN
  let minute = Number.NaN
  let second = Number.NaN
  let era = ''

  for (const part of SYDNEY_PARTS_FORMATTER.formatToParts(date)) {
    switch (part.type) {
      case 'year':
        year = Number(part.value)
        break
      case 'month':
        month = Number(part.value)
        break
      case 'day':
        day = Number(part.value)
        break
      case 'hour':
        hour = Number(part.value)
        break
      case 'minute':
        minute = Number(part.value)
        break
      case 'second':
        second = Number(part.value)
        break
      case 'era':
        era = part.value
        break
    }
  }

  if (
    era !== 'AD' ||
    !Number.isInteger(year) ||
    !Number.isInteger(month) ||
    !Number.isInteger(day) ||
    !Number.isInteger(hour) ||
    !Number.isInteger(minute) ||
    !Number.isInteger(second) ||
    year < 1 ||
    year > 9999
  ) {
    return null
  }

  return { era, year, month, day, hour, minute, second }
}

function getSydneyPartsFromInstant(instant: bigint): SydneyParts {
  const parts = getSydneyParts(instantToDate(instant))

  if (parts === null) {
    throw new RangeError(INVALID_INSTANT_MESSAGE)
  }

  return parts
}

function formatClockTime(hour: number, minute: number): string {
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`
}

function getOffsetSeconds(instant: bigint, parts: SydneyParts): number {
  const instantSeconds = Number(floorDivide(instant, 1_000_000n))
  const wallSeconds =
    daysFromCivil(parts.year, parts.month, parts.day) * 86400 +
    parts.hour * 3600 +
    parts.minute * 60 +
    parts.second

  return wallSeconds - instantSeconds
}

function formatOffset(offsetSeconds: number): string {
  const sign = offsetSeconds < 0 ? '-' : '+'
  const absolute = Math.abs(offsetSeconds)
  const hours = Math.floor(absolute / 3600)
  const minutes = Math.floor((absolute % 3600) / 60)
  const seconds = absolute % 60
  const base = `${sign}${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`

  return seconds === 0
    ? base
    : `${base}:${String(seconds).padStart(2, '0')}`
}

function isLocalTimeAmbiguous(
  instant: bigint,
  parts: SydneyParts,
): boolean {
  const oneHour = 3_600_000_000n

  for (const delta of [-oneHour, oneHour]) {
    let candidateParts: SydneyParts | null

    try {
      candidateParts = getSydneyParts(instantToDate(instant + delta))
    } catch {
      continue
    }

    if (candidateParts === null) {
      continue
    }

    if (
      candidateParts.year === parts.year &&
      candidateParts.month === parts.month &&
      candidateParts.day === parts.day &&
      candidateParts.hour === parts.hour &&
      candidateParts.minute === parts.minute &&
      candidateParts.second === parts.second
    ) {
      return true
    }
  }

  return false
}

function isSameCalendarDate(first: DateParts, second: DateParts): boolean {
  return (
    first.year === second.year &&
    first.month === second.month &&
    first.day === second.day
  )
}

function getMonthShort(month: number): string {
  const date = new Date(0)
  date.setUTCFullYear(2000, month - 1, 1)
  date.setUTCHours(0, 0, 0, 0)
  return MONTH_SHORT_FORMATTER.format(date)
}

function formatEndDateSuffix(
  start: SydneyParts,
  end: SydneyParts,
): string {
  if (isSameCalendarDate(start, end)) {
    return ''
  }

  const month = getMonthShort(end.month)

  if (start.year === end.year) {
    return ` (${end.day} ${month})`
  }

  return ` (${end.day} ${month} ${end.year})`
}

export function getSydneyDate(nowMs: number): string {
  if (typeof nowMs !== 'number' || !Number.isFinite(nowMs)) {
    throw new RangeError(INVALID_TIMESTAMP_MESSAGE)
  }

  let parts: SydneyParts | null

  try {
    parts = getSydneyPartsFromInstant(
      parseInstantToMicroseconds(nowMs),
    )
  } catch {
    throw new RangeError(INVALID_TIMESTAMP_MESSAGE)
  }

  return formatDateParts(parts)
}

export function shiftScheduleDate(
  date: string,
  direction: -1 | 1,
): string | null {
  if (direction !== -1 && direction !== 1) {
    return null
  }

  const parts = parseScheduleDate(date)

  if (parts === null) {
    return null
  }

  let year = parts.year
  let month = parts.month
  let day = parts.day

  if (direction === 1) {
    day += 1

    if (day > daysInMonth(year, month)) {
      day = 1
      month += 1

      if (month > 12) {
        month = 1
        year += 1
      }
    }
  } else {
    day -= 1

    if (day < 1) {
      month -= 1

      if (month < 1) {
        month = 12
        year -= 1
      }

      day = daysInMonth(year, month)
    }
  }

  const shifted = { year, month, day }

  if (!isWithinSupportedRange(shifted)) {
    return null
  }

  return formatDateParts(shifted)
}

export function formatScheduleDate(date: string): string {
  const parts = parseScheduleDate(date)

  if (parts === null) {
    throw new RangeError(INVALID_SCHEDULE_DATE_MESSAGE)
  }

  const utcDate = new Date(0)
  utcDate.setUTCFullYear(parts.year, parts.month - 1, parts.day)
  utcDate.setUTCHours(0, 0, 0, 0)

  let weekday = ''
  let day = ''
  let month = ''
  let year = ''

  for (const part of SCHEDULE_HEADING_FORMATTER.formatToParts(utcDate)) {
    switch (part.type) {
      case 'weekday':
        weekday = part.value
        break
      case 'day':
        day = part.value
        break
      case 'month':
        month = part.value
        break
      case 'year':
        year = part.value
        break
    }
  }

  return `${weekday} ${day} ${month} ${year}`
}

export function formatSydneyTime(instant: string | number): string {
  const microseconds = parseInstantToMicroseconds(instant)
  const parts = getSydneyPartsFromInstant(microseconds)
  return formatClockTime(parts.hour, parts.minute)
}

export function formatAppointmentTimeRange(
  appointment: Pick<DailyAppointment, 'start' | 'end'>,
): string {
  const startInstant = parseInstantToMicroseconds(appointment.start)
  const endInstant = parseInstantToMicroseconds(appointment.end)
  const startParts = getSydneyPartsFromInstant(startInstant)
  const endParts = getSydneyPartsFromInstant(endInstant)
  const startOffset = getOffsetSeconds(startInstant, startParts)
  const endOffset = getOffsetSeconds(endInstant, endParts)
  const showOffsets =
    startOffset !== endOffset ||
    isLocalTimeAmbiguous(startInstant, startParts) ||
    isLocalTimeAmbiguous(endInstant, endParts)
  const startTime = formatClockTime(startParts.hour, startParts.minute)
  const endTime = formatClockTime(endParts.hour, endParts.minute)

  const startDisplay = showOffsets
    ? `${startTime} (${formatOffset(startOffset)})`
    : startTime
  const endDisplay = showOffsets
    ? `${endTime} (${formatOffset(endOffset)})`
    : endTime
  const dateSuffix = formatEndDateSuffix(startParts, endParts)

  return `${startDisplay}–${endDisplay}${dateSuffix}`
}
