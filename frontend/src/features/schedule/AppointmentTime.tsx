import type { DailyAppointment } from '../../api/appointments'
import { formatAppointmentTimeRange } from './scheduleDates'
import styles from './AppointmentTime.module.css'

export interface AppointmentTimeProps {
  appointment: Pick<DailyAppointment, 'start' | 'end'>
  isNext?: boolean
  variant?: 'list' | 'details'
}

function AppointmentTime({
  appointment,
  isNext = false,
  variant = 'list',
}: AppointmentTimeProps) {
  const timeRange = formatAppointmentTimeRange(appointment)
  const variantClassName =
    variant === 'details' ? styles.details : styles.list

  return (
    <span className={`${styles.time} ${variantClassName}`}>
      <span className={styles.range}>{timeRange}</span>
      {isNext && variant === 'list' && (
        <span className={styles.nextUp}>NEXT UP</span>
      )}
    </span>
  )
}

export default AppointmentTime
