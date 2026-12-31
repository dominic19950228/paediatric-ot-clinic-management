import type { DailyAppointment } from '../../api/appointments'
import AppointmentRow from './AppointmentRow'
import gridStyles from './AppointmentGrid.module.css'
import styles from './AppointmentList.module.css'

export interface AppointmentListProps {
  appointments: readonly DailyAppointment[]
  selectedCode: string | null
  nextCode: string | null
  onSelect: (code: string, trigger: HTMLButtonElement) => void
}

function AppointmentList({
  appointments,
  selectedCode,
  nextCode,
  onSelect,
}: AppointmentListProps) {
  if (appointments.length === 0) {
    return null
  }

  return (
    <div className={styles.list}>
      <div
        className={`${gridStyles.columns} ${styles.headers}`}
        aria-hidden="true"
      >
        <span>Time</span>
        <span>Client</span>
        <span>OT / Room</span>
        <span>Status</span>
        <span />
      </div>

      <ul
        className={styles.appointments}
        role="list"
        aria-label="Daily appointments"
      >
        {appointments.map((appointment) => (
          <li key={appointment.code} className={styles.item}>
            <AppointmentRow
              appointment={appointment}
              isSelected={appointment.code === selectedCode}
              isNext={appointment.code === nextCode}
              onSelect={onSelect}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}

export default AppointmentList
