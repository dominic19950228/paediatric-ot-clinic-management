import type { DailyAppointment } from '../../api/appointments'
import AppointmentDetailsContent from './AppointmentDetailsContent'
import styles from './AppointmentDetails.module.css'

export interface AppointmentDetailsPanelProps {
  appointment: DailyAppointment | null
}

function AppointmentDetailsPanel({
  appointment,
}: AppointmentDetailsPanelProps) {
  return (
    <section className={styles.panel} aria-label="Appointment details">
      {appointment !== null ? (
        <AppointmentDetailsContent appointment={appointment} />
      ) : (
        <div className={styles.empty}>
          <svg
            className={styles.emptyIcon}
            width="30"
            height="30"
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
          <p className={styles.emptyText}>No appointment selected</p>
        </div>
      )}
    </section>
  )
}

export default AppointmentDetailsPanel
