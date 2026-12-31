import type { DailyAppointment } from '../../api/appointments'
import AppointmentStatusBadge from './AppointmentStatusBadge'
import AppointmentTime from './AppointmentTime'
import styles from './AppointmentDetails.module.css'

export interface AppointmentDetailsContentProps {
  appointment: DailyAppointment
}

function getClientInitials(name: string): string {
  const words = name
    .trim()
    .split(/\s+/)
    .filter((word) => word.length > 0)

  if (words.length === 0) {
    return '?'
  }

  const initials = words
    .slice(0, 2)
    .map((word) => Array.from(word)[0]?.toUpperCase() ?? '')
    .join('')

  return initials === '' ? '?' : initials
}

function AppointmentDetailsContent({
  appointment,
}: AppointmentDetailsContentProps) {
  const initials = getClientInitials(appointment.client.name)
  const therapistCode = appointment.therapist_code ?? '—'
  const roomCode = appointment.room_code ?? '—'

  return (
    <div className={styles.content}>
      <div className={styles.header}>
        <span className={styles.headerLabel}>
          {`APPOINTMENT ${appointment.code}`}
        </span>
        <AppointmentStatusBadge
          status={appointment.status}
          variant="details"
        />
      </div>

      <div className={styles.identity}>
        <span className={styles.avatar} aria-hidden="true">
          {initials}
        </span>
        <div className={styles.clientInfo}>
          <h2 className={styles.clientName}>{appointment.client.name}</h2>
          <span className={styles.clientCode}>
            {appointment.client.code}
          </span>
        </div>
      </div>

      <dl className={styles.infoList}>
        <div className={styles.infoRow}>
          <dt className={styles.label}>
            <svg
              className={styles.infoIcon}
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2" />
            </svg>
            Time
          </dt>
          <dd className={styles.value}>
            <AppointmentTime appointment={appointment} variant="details" />
          </dd>
        </div>

        <div className={styles.infoRow}>
          <dt className={styles.label}>
            <svg
              className={styles.infoIcon}
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2q0-4 8-4t8 4v2" />
            </svg>
            Therapist
          </dt>
          <dd className={styles.value}>{therapistCode}</dd>
        </div>

        <div className={styles.infoRow}>
          <dt className={styles.label}>
            <svg
              className={styles.infoIcon}
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M3 21h18M6 21V4h12v17M14 13h.5" />
            </svg>
            Room
          </dt>
          <dd className={styles.value}>{roomCode}</dd>
        </div>
      </dl>
    </div>
  )
}

export default AppointmentDetailsContent
