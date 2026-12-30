import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import type { LoginCredentials } from '../../api/auth'
import BrandLogo from '../../shared/BrandLogo'
import Button from '../../shared/Button'
import FeedbackMessage from '../../shared/FeedbackMessage'
import Panel from '../../shared/Panel'
import TextField from '../../shared/TextField'
import type { SessionNotice } from './session'
import styles from './LoginPage.module.css'

export type { LoginCredentials } from '../../api/auth'

export interface LoginPageProps {
  onSignIn: (credentials: LoginCredentials) => void
  isSubmitting?: boolean
  notice: SessionNotice | null
  failureId: number
  onClearNotice: () => void
}

interface ValidationErrors {
  username: string
  password: string
}

const SUPPORT_ID = 'login-support'
const USERNAME_MAX_LENGTH = 150
const EMPTY_USERNAME_ERROR = 'Enter your username.'
const USERNAME_TOO_LONG_ERROR =
  'Username must be 150 characters or fewer.'
const EMPTY_PASSWORD_ERROR = 'Enter your password.'

const NOTICE_MESSAGES: Record<SessionNotice, string> = {
  invalidCredentials: 'Incorrect username or password.',
  invalidInput: 'Check your username and password.',
  csrfFailed:
    'Your sign-in request could not be verified. Please try again.',
  sessionExpired: 'Your session has expired. Sign in again.',
  networkError:
    'Unable to connect to the server. Check your connection and try again.',
  serverError:
    'The service is temporarily unavailable. Please try again.',
  protocolError: 'Something went wrong. Please try again.',
}

function validateUsername(value: string): string {
  const trimmedUsername = value.trim()

  if (trimmedUsername.length === 0) {
    return EMPTY_USERNAME_ERROR
  }

  if (Array.from(trimmedUsername).length > USERNAME_MAX_LENGTH) {
    return USERNAME_TOO_LONG_ERROR
  }

  return ''
}

function validatePassword(value: string): string {
  return value.length === 0 ? EMPTY_PASSWORD_ERROR : ''
}

function LoginPage({
  onSignIn,
  isSubmitting = false,
  notice,
  failureId,
  onClearNotice,
}: LoginPageProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [validationErrors, setValidationErrors] = useState<ValidationErrors>({
    username: '',
    password: '',
  })
  const [hasValidationAttempt, setHasValidationAttempt] = useState(false)
  const [validationAttempt, setValidationAttempt] = useState(0)
  const [passwordFocusAttempt, setPasswordFocusAttempt] = useState(0)
  const [isPasswordVisible, setIsPasswordVisible] = useState(false)
  const [isHelpExpanded, setIsHelpExpanded] = useState(false)
  const [wasSubmitting, setWasSubmitting] = useState(isSubmitting)
  const [handledFailureId, setHandledFailureId] = useState(0)
  const formRef = useRef<HTMLFormElement>(null)
  const pendingFocusFieldRef = useRef<'username' | 'password' | null>(null)
  const lastFocusedPasswordAttemptRef = useRef(0)

  if (isSubmitting !== wasSubmitting) {
    setWasSubmitting(isSubmitting)

    if (isSubmitting && isPasswordVisible) {
      setIsPasswordVisible(false)
    }
  }

  if (failureId !== handledFailureId) {
    setHandledFailureId(failureId)

    if (notice !== null && notice !== 'sessionExpired') {
      setPassword('')
      setIsPasswordVisible(false)
      setPasswordFocusAttempt((attempt) => attempt + 1)
    }
  }

  const passwordVisible = isPasswordVisible && !isSubmitting

  useEffect(() => {
    if (validationAttempt === 0) {
      return
    }

    const fieldName = pendingFocusFieldRef.current
    pendingFocusFieldRef.current = null

    if (!fieldName) {
      return
    }

    const field = formRef.current?.elements.namedItem(fieldName)
    if (field instanceof HTMLInputElement) {
      field.focus()
    }
  }, [validationAttempt])

  useEffect(() => {
    if (
      passwordFocusAttempt === 0 ||
      isSubmitting ||
      lastFocusedPasswordAttemptRef.current === passwordFocusAttempt
    ) {
      return
    }

    const field = formRef.current?.elements.namedItem('password')
    if (field instanceof HTMLInputElement && !field.disabled) {
      lastFocusedPasswordAttemptRef.current = passwordFocusAttempt
      field.focus()
    }
  }, [passwordFocusAttempt, isSubmitting])

  const handleUsernameChange = (event: ChangeEvent<HTMLInputElement>) => {
    const nextUsername = event.target.value
    setUsername(nextUsername)

    if (notice !== null) {
      onClearNotice()
    }

    if (hasValidationAttempt) {
      setValidationErrors((currentErrors) => ({
        ...currentErrors,
        username: validateUsername(nextUsername),
      }))
    }
  }

  const handlePasswordChange = (event: ChangeEvent<HTMLInputElement>) => {
    const nextPassword = event.target.value
    setPassword(nextPassword)

    if (notice !== null) {
      onClearNotice()
    }

    if (hasValidationAttempt) {
      setValidationErrors((currentErrors) => ({
        ...currentErrors,
        password: validatePassword(nextPassword),
      }))
    }
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    if (isSubmitting) {
      return
    }

    setIsPasswordVisible(false)

    const usernameError = validateUsername(username)
    const passwordError = validatePassword(password)

    if (usernameError || passwordError) {
      setValidationErrors({
        username: usernameError,
        password: passwordError,
      })
      setHasValidationAttempt(true)
      pendingFocusFieldRef.current = usernameError ? 'username' : 'password'
      setValidationAttempt((attempt) => attempt + 1)
      return
    }

    setValidationErrors({ username: '', password: '' })
    onSignIn({
      username: username.trim(),
      password,
    })
  }

  const passwordFieldClassName = validationErrors.password
    ? `${styles.passwordField} ${styles.hasError}`
    : styles.passwordField

  return (
    <main className={styles.page}>
      <Panel padded={false} className={styles.panel}>
        <div className={styles.brand}>
          <span className={styles.logoContainer}>
            <BrandLogo />
          </span>
          <span className={styles.brandName}>OT Clinic Manager</span>
        </div>

        <h1 className={styles.title}>Welcome back</h1>
        <p className={styles.description}>
          Sign in to your clinic workspace.
        </p>

        <form
          ref={formRef}
          className={styles.form}
          onSubmit={handleSubmit}
          noValidate
        >
          {notice !== null && (
            <FeedbackMessage
              variant={notice === 'sessionExpired' ? 'warning' : 'error'}
            >
              {NOTICE_MESSAGES[notice]}
            </FeedbackMessage>
          )}

          <TextField
            id="username"
            label="Username"
            name="username"
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            disabled={isSubmitting}
            value={username}
            onChange={handleUsernameChange}
            error={validationErrors.username}
          />

          <div className={passwordFieldClassName}>
            <TextField
              className={styles.passwordTextField}
              id="password"
              label="Password"
              name="password"
              type={passwordVisible ? 'text' : 'password'}
              autoComplete="current-password"
              required
              disabled={isSubmitting}
              value={password}
              onChange={handlePasswordChange}
              error={validationErrors.password}
            />
            <button
              type="button"
              className={styles.eyeButton}
              aria-label={
                passwordVisible ? 'Hide password' : 'Show password'
              }
              aria-controls="password"
              disabled={isSubmitting}
              onClick={() =>
                setIsPasswordVisible((currentlyVisible) => !currentlyVisible)
              }
            >
              <svg
                width="21"
                height="21"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                aria-hidden="true"
                focusable="false"
              >
                <path d="M2 12Q12 -3 22 12Q12 27 2 12Z" />
                <circle cx="12" cy="12" r="3.1" />
                {passwordVisible && <path d="M3 3L21 21" />}
              </svg>
            </button>
          </div>

          <Button
            type="submit"
            variant="primary"
            fullWidth
            isLoading={isSubmitting}
            loadingText="Signing in..."
            className={styles.submitButton}
          >
            Sign in
          </Button>
        </form>

        <button
          type="button"
          className={styles.helpButton}
          aria-expanded={isHelpExpanded}
          aria-controls={SUPPORT_ID}
          onClick={() =>
            setIsHelpExpanded((currentlyExpanded) => !currentlyExpanded)
          }
        >
          <span>Need help signing in?</span>
          <svg
            className={styles.chevron}
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            aria-hidden="true"
            focusable="false"
          >
            <path d="M3 6L8 11L13 6" />
          </svg>
        </button>

        <p
          id={SUPPORT_ID}
          className={styles.support}
          hidden={!isHelpExpanded}
        >
          Contact your clinic administrator for help with your username or
          password.
        </p>
      </Panel>
    </main>
  )
}

export default LoginPage
