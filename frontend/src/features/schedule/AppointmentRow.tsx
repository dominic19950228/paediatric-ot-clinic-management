import type { DailyAppointment } from '../../api/appointments'
import AppointmentStatusBadge from './AppointmentStatusBadge'
import AppointmentTime from './AppointmentTime'
import gridStyles from './AppointmentGrid.module.css'
import styles from './AppointmentRow.module.css'

export interface AppointmentRowProps {
  appointment: DailyAppointment
  isSelected: boolean
  isNext: boolean
  onSelect: (code: string, trigger: HTMLButtonElement) => void
}

function AppointmentRow({
  appointment,
  isSelected,
  isNext,
  onSelect,
}: AppointmentRowProps) {
  const therapistCode = appointment.therapist_code ?? '—'
  const roomCode = appointment.room_code ?? '—'
  const rowClassName = [
    gridStyles.columns,
    styles.row,
    isSelected ? styles.selected : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <button
      type="button"
      className={rowClassName}
      aria-pressed={isSelected}
      onClick={(event) => {
        onSelect(appointment.code, event.currentTarget)
      }}
    >
      <span className={styles.timeCell}>
        <AppointmentTime
          appointment={appointment}
          isNext={isNext}
          variant="list"
        />
      </span>

      <span className={styles.client}>
        <span className={styles.clientName}>{appointment.client.name}</span>
        <span className={styles.clientCodes}>
          {`${appointment.client.code} · ${appointment.code}`}
        </span>
      </span>

      <span className={styles.references}>
        <span className={styles.visuallyHidden}>Therapist </span>
        {therapistCode}
        <span aria-hidden="true"> / </span>
        <span className={styles.visuallyHidden}> Room </span>
        {roomCode}
      </span>

      <span className={styles.statusCell}>
        <AppointmentStatusBadge status={appointment.status} variant="list" />
      </span>

      <svg
        className={styles.chevron}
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
      >
        <path d="M9 6l6 6-6 6" />
      </svg>
    </button>
  )
}

export default AppointmentRow
