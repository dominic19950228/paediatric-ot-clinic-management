import { useId } from 'react'
import type { InputHTMLAttributes } from 'react'
import styles from './TextField.module.css'

interface TextFieldProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'size'> {
  label: string
  type?: 'text' | 'email' | 'password' | 'search' | 'tel'
  hint?: string
  error?: string
}

function TextField({
  label,
  type = 'text',
  hint,
  error,
  id,
  className,
  'aria-describedby': ariaDescribedBy,
  'aria-invalid': ariaInvalid,
  ...inputProps
}: TextFieldProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const hintId = `${inputId}-hint`
  const errorId = `${inputId}-error`
  const errorMessage = error?.trim() ? error : undefined
  const hintMessage = hint?.trim() ? hint : undefined
  const describedBy =
    [
      ariaDescribedBy,
      hintMessage ? hintId : null,
      errorMessage ? errorId : null,
    ]
      .filter(Boolean)
      .join(' ') || undefined

  const fieldClassName = [styles.field, className].filter(Boolean).join(' ')
  const inputClassName = [
    styles.input,
    errorMessage ? styles.inputError : null,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className={fieldClassName}>
      <label className={styles.label} htmlFor={inputId}>
        {label}
      </label>
      <input
        {...inputProps}
        id={inputId}
        type={type}
        className={inputClassName}
        aria-describedby={describedBy}
        aria-invalid={errorMessage ? true : ariaInvalid}
      />
      {hintMessage && (
        <p id={hintId} className={styles.hint}>
          {hintMessage}
        </p>
      )}
      {errorMessage && (
        <p id={errorId} className={styles.error}>
          {errorMessage}
        </p>
      )}
    </div>
  )
}

export default TextField
export type { TextFieldProps }
