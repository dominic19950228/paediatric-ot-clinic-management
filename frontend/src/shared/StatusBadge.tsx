import styles from './StatusBadge.module.css'

export type AppointmentStatus =
  | 'Scheduled'
  | 'Confirmed'
  | 'Completed'
  | 'Cancelled'
  | 'NoShow'

export interface StatusBadgeProps {
  status: AppointmentStatus
  className?: string
}

const STATUS_LABELS: Record<AppointmentStatus, string> = {
  Scheduled: 'Scheduled',
  Confirmed: 'Confirmed',
  Completed: 'Completed',
  Cancelled: 'Cancelled',
  NoShow: 'No show',
}

const STATUS_CLASS_NAMES: Record<AppointmentStatus, string> = {
  Scheduled: styles.scheduled,
  Confirmed: styles.confirmed,
  Completed: styles.completed,
  Cancelled: styles.cancelled,
  NoShow: styles.noShow,
}

function StatusBadge({ status, className }: StatusBadgeProps) {
  const badgeClassName = [
    styles.badge,
    STATUS_CLASS_NAMES[status],
    className,
  ]
    .filter(Boolean)
    .join(' ')

  return <span className={badgeClassName}>{STATUS_LABELS[status]}</span>
}

export default StatusBadge
