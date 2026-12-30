import type { DailyScheduleSummary } from './scheduleLogic'
import type { ScheduleLoadStatus } from './scheduleState'
import { formatScheduleDate, formatSydneyTime } from './scheduleDates'
import styles from './ScheduleBanner.module.css'

export interface ScheduleBannerProps {
  date: string
  nowMs: number
  status: ScheduleLoadStatus
  summary: DailyScheduleSummary
  onChooseDate: () => void
}

function ScheduleBanner({
  date,
  nowMs,
  status,
  summary,
  onChooseDate,
}: ScheduleBannerProps) {
  const metrics =
    status === 'ready'
      ? [
          { label: 'total', value: summary.total },
          { label: 'confirmed', value: summary.confirmed },
          { label: 'upcoming', value: summary.upcoming },
        ]
      : []

  return (
    <section className={styles.banner}>
      <p className={styles.eyebrow}>
        {'Daily schedule '}
        <span aria-hidden="true">·</span>
        {' Sydney '}
        <span className={styles.clock}>{formatSydneyTime(nowMs)}</span>
      </p>
      <div className={styles.dateRow}>
        <h1 className={styles.heading}>
          <time dateTime={date}>{formatScheduleDate(date)}</time>
        </h1>
        <button
          type="button"
          className={styles.calendarButton}
          aria-label="Choose date"
          onClick={() => {
            onChooseDate()
          }}
        >
          <svg
            width="21"
            height="21"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.8}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            focusable="false"
          >
            <path d="M4 5h16v16H4z M8 3v4m8-4v4M4 10h16M8 14h1m3 0h1m3 0h1M8 17h1m3 0h1" />
          </svg>
        </button>
      </div>
      <p className={styles.summary}>
        {status === 'ready' ? (
          metrics.map((metric) => (
            <span key={metric.label} className={styles.metric}>
              <strong className={styles.metricValue}>{metric.value}</strong>{' '}
              <span>{metric.label}</span>{' '}
            </span>
          ))
        ) : status === 'loading' ? (
          'Loading schedule…'
        ) : (
          'Schedule unavailable'
        )}
      </p>
    </section>
  )
}

export default ScheduleBanner
