import { useLayoutEffect, useRef } from 'react'
import type { SyntheticEvent } from 'react'
import type { DailyAppointment } from '../../api/appointments'
import Button from '../../shared/Button'
import AppointmentDetailsContent from './AppointmentDetailsContent'
import styles from './AppointmentDetailsDialog.module.css'

export interface AppointmentDetailsDialogProps {
  open: boolean
  appointment: DailyAppointment | null
  onClose: () => void
}

function AppointmentDetailsDialog({
  open,
  appointment,
  onClose,
}: AppointmentDetailsDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  const sessionClosedRef = useRef(false)
  const previousCodeRef = useRef<string | null>(null)
  const isActive = open && appointment !== null
  const appointmentCode = appointment?.code ?? null

  useLayoutEffect(() => {
    const dialog = dialogRef.current

    if (dialog === null) {
      return
    }

    if (isActive) {
      sessionClosedRef.current = false

      if (!dialog.open) {
        dialog.showModal()
      }

      const content = contentRef.current

      if (content !== null) {
        content.scrollTop = 0
        content.focus({ preventScroll: true })
      }
    } else if (dialog.open) {
      dialog.close()
    }

    return () => {
      if (dialog.open) {
        dialog.close()
      }
    }
  }, [isActive])

  useLayoutEffect(() => {
    if (!isActive || appointmentCode === null) {
      previousCodeRef.current = null
      return
    }

    const previousCode = previousCodeRef.current
    previousCodeRef.current = appointmentCode

    if (previousCode !== null && previousCode !== appointmentCode) {
      const content = contentRef.current

      if (content !== null) {
        content.scrollTop = 0
      }
    }
  }, [isActive, appointmentCode])

  const requestClose = (): void => {
    if (sessionClosedRef.current) {
      return
    }

    sessionClosedRef.current = true
    onClose()
  }

  const handleCancel = (
    event: SyntheticEvent<HTMLDialogElement>,
  ): void => {
    event.preventDefault()
    requestClose()
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-label="Appointment details"
      onCancel={handleCancel}
    >
      {isActive && appointment !== null && (
        <>
          <div
            ref={contentRef}
            className={styles.content}
            tabIndex={0}
            role="region"
            aria-label="Appointment information"
          >
            <AppointmentDetailsContent appointment={appointment} />
          </div>
          <footer className={styles.footer}>
            <Button
              type="button"
              variant="primary"
              fullWidth
              onClick={() => {
                requestClose()
              }}
            >
              Back to schedule
            </Button>
          </footer>
        </>
      )}
    </dialog>
  )
}

export default AppointmentDetailsDialog
