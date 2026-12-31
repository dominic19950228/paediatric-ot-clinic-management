import { useRef } from 'react'
import type { ChangeEvent } from 'react'
import type { AppointmentStatus } from '../../api/appointments'
import { getAppointmentStatusLabel } from './scheduleLogic'
import type {
  ScheduleFilters as ScheduleFilterValues,
} from './scheduleLogic'
import type { ScheduleLoadStatus } from './scheduleState'
import styles from './ScheduleFilters.module.css'

export interface ScheduleFiltersProps {
  filters: Readonly<ScheduleFilterValues>
  therapistCodes: readonly string[]
  total: number
  visibleCount: number
  status: ScheduleLoadStatus
  onSearchChange: (value: string) => void
  onStatusChange: (value: AppointmentStatus | '') => void
  onTherapistChange: (code: string) => void
  onClearFilters: () => void
}

const APPOINTMENT_STATUSES: readonly AppointmentStatus[] = [
  'Scheduled',
  'Confirmed',
  'Completed',
  'Cancelled',
  'NoShow',
]

function isAppointmentStatus(value: string): value is AppointmentStatus {
  return APPOINTMENT_STATUSES.some((status) => status === value)
}

function SelectChevron() {
  return (
    <svg
      className={styles.selectChevron}
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      pointerEvents="none"
    >
      <path d="M6 9l6 6 6-6" />
    </svg>
  )
}

export function ScheduleFilters({
  filters,
  therapistCodes,
  total,
  visibleCount,
  status,
  onSearchChange,
  onStatusChange,
  onTherapistChange,
  onClearFilters,
}: ScheduleFiltersProps) {
  const searchInputRef = useRef<HTMLInputElement>(null)
  const isReady = status === 'ready'
  const hasActiveFilters =
    filters.search.trim() !== '' ||
    filters.status !== '' ||
    filters.therapistCode !== ''
  const controlsDisabled =
    !isReady || (total === 0 && !hasActiveFilters)
  const showTherapistSelect =
    isReady && !controlsDisabled && therapistCodes.length > 1
  const showResultsBar = isReady && hasActiveFilters
  const searchValue = isReady ? filters.search : ''
  const statusValue = isReady ? filters.status : ''
  const therapistValue = isReady ? filters.therapistCode : ''
  const appointmentNoun = total === 1 ? 'appointment' : 'appointments'

  const handleSearchChange = (
    event: ChangeEvent<HTMLInputElement>,
  ): void => {
    if (controlsDisabled) {
      return
    }

    onSearchChange(event.target.value)
  }

  const handleTherapistChange = (
    event: ChangeEvent<HTMLSelectElement>,
  ): void => {
    if (controlsDisabled) {
      return
    }

    onTherapistChange(event.target.value)
  }

  const handleStatusChange = (
    event: ChangeEvent<HTMLSelectElement>,
  ): void => {
    if (controlsDisabled) {
      return
    }

    const nextStatus = event.target.value

    if (nextStatus === '') {
      onStatusChange('')
      return
    }

    if (isAppointmentStatus(nextStatus)) {
      onStatusChange(nextStatus)
    }
  }

  const handleClearFilters = (): void => {
    if (controlsDisabled) {
      return
    }

    onClearFilters()

    const searchInput = searchInputRef.current
    if (searchInput !== null && !searchInput.disabled) {
      searchInput.focus()
    }
  }

  return (
    <div
      className={styles.filters}
      role="group"
      aria-label="Schedule filters"
    >
      <div className={styles.controls}>
        <div className={styles.searchField}>
          <svg
            className={styles.searchIcon}
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.8}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            focusable="false"
            pointerEvents="none"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-4-4" />
          </svg>
          <input
            ref={searchInputRef}
            type="search"
            className={styles.searchInput}
            placeholder="Search name or code"
            aria-label="Search name or code"
            autoComplete="off"
            spellCheck={false}
            maxLength={150}
            value={searchValue}
            onChange={handleSearchChange}
            disabled={controlsDisabled}
          />
        </div>

        {showTherapistSelect && (
          <div
            className={`${styles.selectField} ${styles.therapistField}`}
          >
            <select
              className={styles.select}
              aria-label="Therapist"
              value={therapistValue}
              onChange={handleTherapistChange}
              disabled={controlsDisabled}
            >
              <option value="">All OTs</option>
              {therapistCodes.map((code) => (
                <option key={code} value={code}>
                  {code}
                </option>
              ))}
            </select>
            <SelectChevron />
          </div>
        )}

        <div className={`${styles.selectField} ${styles.statusField}`}>
          <select
            className={styles.select}
            aria-label="Status"
            value={statusValue}
            onChange={handleStatusChange}
            disabled={controlsDisabled}
          >
            <option value="">All statuses</option>
            {APPOINTMENT_STATUSES.map((statusOption) => (
              <option key={statusOption} value={statusOption}>
                {getAppointmentStatusLabel(statusOption)}
              </option>
            ))}
          </select>
          <SelectChevron />
        </div>
      </div>

      {showResultsBar && (
        <div className={styles.resultsBar}>
          <span
            className={styles.resultCount}
            role="status"
            aria-live="polite"
            aria-atomic="true"
          >
            {`${visibleCount} of ${total} ${appointmentNoun}`}
          </span>
          <button
            type="button"
            className={styles.clearButton}
            onClick={handleClearFilters}
          >
            Clear filters
          </button>
        </div>
      )}
    </div>
  )
}

export default ScheduleFilters
