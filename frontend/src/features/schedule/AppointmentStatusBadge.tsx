import type { AppointmentStatus } from '../../api/appointments'
import { getAppointmentStatusLabel } from './scheduleLogic'
import styles from './AppointmentStatusBadge.module.css'

export interface AppointmentStatusBadgeProps {
  status: AppointmentStatus
  variant?: 'list' | 'details'
}

const STATUS_CLASS_NAMES: Record<AppointmentStatus, string> = {
  Scheduled: styles.scheduled,
  Confirmed: styles.confirmed,
  Completed: styles.completed,
  Cancelled: styles.cancelled,
  NoShow: styles.noShow,
}

function AppointmentStatusBadge({
  status,
  variant = 'list',
}: AppointmentStatusBadgeProps) {
  const badgeClassName = [
    styles.badge,
    variant === 'list' ? styles.list : '',
    STATUS_CLASS_NAMES[status],
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <span className={badgeClassName}>
      {getAppointmentStatusLabel(status)}
    </span>
  )
}

export default AppointmentStatusBadge
