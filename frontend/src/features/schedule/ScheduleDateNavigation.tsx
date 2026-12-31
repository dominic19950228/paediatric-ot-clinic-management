import styles from './ScheduleDateNavigation.module.css'

export interface ScheduleDateNavigationProps {
  canGoPrevious: boolean
  canGoNext: boolean
  onPreviousDay: () => void
  onToday: () => void
  onNextDay: () => void
}

function ScheduleDateNavigation({
  canGoPrevious,
  canGoNext,
  onPreviousDay,
  onToday,
  onNextDay,
}: ScheduleDateNavigationProps) {
  return (
    <div
      className={styles.navigation}
      role="group"
      aria-label="Schedule date navigation"
    >
      <button
        type="button"
        className={styles.arrowButton}
        aria-label="Previous day"
        disabled={!canGoPrevious}
        onClick={() => {
          onPreviousDay()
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
          <path d="M15 6l-6 6 6 6" />
        </svg>
      </button>
      <button
        type="button"
        className={styles.todayButton}
        onClick={() => {
          onToday()
        }}
      >
        Today
      </button>
      <button
        type="button"
        className={styles.arrowButton}
        aria-label="Next day"
        disabled={!canGoNext}
        onClick={() => {
          onNextDay()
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
          <path d="M9 6l6 6-6 6" />
        </svg>
      </button>
    </div>
  )
}

export default ScheduleDateNavigation
