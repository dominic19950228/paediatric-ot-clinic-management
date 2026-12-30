import type { ReactNode } from 'react'
import styles from './FeedbackMessage.module.css'

export type FeedbackVariant = 'success' | 'error' | 'warning' | 'info'

export interface FeedbackMessageProps {
  variant: FeedbackVariant
  children: ReactNode
  className?: string
}

const VARIANT_LABELS: Record<FeedbackVariant, string> = {
  success: 'Success',
  error: 'Error',
  warning: 'Warning',
  info: 'Info',
}

function FeedbackMessage({
  variant,
  children,
  className,
}: FeedbackMessageProps) {
  const messageClassName = [styles.message, styles[variant], className]
    .filter(Boolean)
    .join(' ')

  return (
    <div
      className={messageClassName}
      role={variant === 'error' ? 'alert' : 'status'}
    >
      <span className={styles.label}>{VARIANT_LABELS[variant]}</span>
      <div className={styles.content}>{children}</div>
    </div>
  )
}

export default FeedbackMessage
