import { useEffect, useId, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent, SyntheticEvent } from 'react'
import Button from '../../shared/Button'
import { formatScheduleDate } from './scheduleDates'
import styles from './ScheduleDatePicker.module.css'

export interface ScheduleDatePickerProps {
  open: boolean
  date: string
  onConfirm: (date: string) => void
  onClose: () => void
}

const EMPTY_DATE_ERROR = 'Choose a date.'
const INVALID_DATE_ERROR = 'Enter a valid Sydney date.'

function validateDraftDate(value: string): string {
  if (value.length === 0) {
    return EMPTY_DATE_ERROR
  }

  try {
    formatScheduleDate(value)
    return ''
  } catch {
    return INVALID_DATE_ERROR
  }
}

function ScheduleDatePicker({
  open,
  date,
  onConfirm,
  onClose,
}: ScheduleDatePickerProps) {
  const generatedId = useId()
  const titleId = `${generatedId}-title`
  const inputId = `${generatedId}-date`
  const errorId = `${generatedId}-error`
  const dialogRef = useRef<HTMLDialogElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const sessionClosedRef = useRef(false)
  const [draftDate, setDraftDate] = useState(date)
  const [validationError, setValidationError] = useState('')
  const [wasOpen, setWasOpen] = useState(open)
  const [syncedDate, setSyncedDate] = useState(date)

  if (open !== wasOpen) {
    setWasOpen(open)

    if (open) {
      setDraftDate(date)
      setValidationError('')
      setSyncedDate(date)
    } else {
      setDraftDate(date)
      setValidationError('')
    }
  } else if (open && date !== syncedDate) {
    setDraftDate(date)
    setValidationError('')
    setSyncedDate(date)
  }

  useEffect(() => {
    const dialog = dialogRef.current

    if (dialog === null) {
      return
    }

    if (open) {
      sessionClosedRef.current = false

      if (!dialog.open && dialog.isConnected) {
        dialog.showModal()
      }

      inputRef.current?.focus()
    } else if (dialog.open) {
      dialog.close()
    }

    return () => {
      if (dialog.open) {
        dialog.close()
      }
    }
  }, [open])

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

  const handleDateChange = (
    event: ChangeEvent<HTMLInputElement>,
  ): void => {
    setDraftDate(event.target.value)

    if (validationError !== '') {
      setValidationError('')
    }
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault()

    if (sessionClosedRef.current) {
      return
    }

    // A partially entered native date also has an empty string value.
    const error = inputRef.current?.validity.badInput
      ? INVALID_DATE_ERROR
      : validateDraftDate(draftDate)

    if (error !== '') {
      setValidationError(error)
      inputRef.current?.focus()
      return
    }

    sessionClosedRef.current = true
    onConfirm(draftDate)
    onClose()
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={handleCancel}
    >
      <div className={styles.header}>
        <h2 id={titleId} className={styles.heading}>
          Choose date
        </h2>
        <button
          type="button"
          className={styles.closeButton}
          aria-label="Close date picker"
          onClick={() => {
            requestClose()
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
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        <div className={styles.field}>
          <label className={styles.label} htmlFor={inputId}>
            Sydney date
          </label>
          <input
            ref={inputRef}
            id={inputId}
            name="date"
            type="date"
            className={
              validationError !== ''
                ? `${styles.input} ${styles.inputError}`
                : styles.input
            }
            value={draftDate}
            onChange={handleDateChange}
            required
            min="0001-01-02"
            max="9999-12-30"
            aria-invalid={validationError !== '' ? true : undefined}
            aria-describedby={
              validationError !== '' ? errorId : undefined
            }
          />
          {validationError !== '' && (
            <p id={errorId} className={styles.error} role="alert">
              {validationError}
            </p>
          )}
        </div>
        <Button
          type="submit"
          variant="primary"
          fullWidth
          className={styles.submitButton}
        >
          Show schedule
        </Button>
      </form>
    </dialog>
  )
}

export default ScheduleDatePicker
