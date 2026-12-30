import type { ReactNode } from 'react'
import LoginPage from '../features/auth/LoginPage'
import { useSession } from '../features/auth/session'
import type { WorkspaceProfile } from '../features/auth/session'
import BrandLogo from '../shared/BrandLogo'
import Button from '../shared/Button'
import Panel from '../shared/Panel'
import WorkspaceLayout from './WorkspaceLayout'
import styles from './App.module.css'

interface StandaloneScreenProps {
  children: ReactNode
}

interface RecoveryScreenProps {
  heading: string
  message: string
  children: ReactNode
}

function getDisplayName(user: WorkspaceProfile): string {
  const fullName = [user.first_name.trim(), user.last_name.trim()]
    .filter((part) => part.length > 0)
    .join(' ')

  return fullName.length > 0 ? fullName : user.username
}

function assertNever(value: never): never {
  throw new Error(`Unexpected session status: ${String(value)}`)
}

function StandaloneScreen({ children }: StandaloneScreenProps) {
  return (
    <main className={styles.screen}>
      <Panel padded={false} className={styles.panel}>
        <div className={styles.brand}>
          <span className={styles.logoContainer}>
            <BrandLogo />
          </span>
          <span className={styles.brandName}>OT Clinic Manager</span>
        </div>
        {children}
      </Panel>
    </main>
  )
}

function SessionLoadingScreen({ message }: { message: string }) {
  return (
    <StandaloneScreen>
      <p className={styles.status} role="status" aria-live="polite">
        {message}
      </p>
    </StandaloneScreen>
  )
}

function RecoveryScreen({
  heading,
  message,
  children,
}: RecoveryScreenProps) {
  return (
    <StandaloneScreen>
      <h1 className={styles.title}>{heading}</h1>
      <p className={styles.message} role="status">
        {message}
      </p>
      {children}
    </StandaloneScreen>
  )
}

function App() {
  const { state, login, logout, recheck, clearNotice } = useSession()

  switch (state.status) {
    case 'checking':
      return <SessionLoadingScreen message="Checking your session..." />

    case 'signedOut':
    case 'signingIn':
      return (
        <LoginPage
          onSignIn={login}
          isSubmitting={state.status === 'signingIn'}
          notice={state.status === 'signingIn' ? null : state.notice}
          failureId={state.failureId}
          onClearNotice={clearNotice}
        />
      )

    case 'ready': {
      const { user } = state

      return (
        <WorkspaceLayout
          key={`${user.id}:${user.effective_role}:${user.therapist_code ?? ''}`}
          displayName={getDisplayName(user)}
          role={user.effective_role}
          onSignOut={() => {
            void logout()
          }}
        >
          <Panel padded={false} className={styles.workspacePanel}>
            <h1 className={styles.workspaceTitle}>Clinic workspace</h1>
            <p className={styles.workspaceMessage}>
              You are signed in to OT Clinic Manager.
            </p>
          </Panel>
        </WorkspaceLayout>
      )
    }

    case 'unavailable':
      return (
        <RecoveryScreen
          heading="Workspace unavailable"
          message="Your account does not currently have access to the clinic workspace. Contact your clinic administrator for assistance."
        >
          <div className={styles.actions}>
            <Button
              variant="primary"
              onClick={() => {
                void recheck()
              }}
            >
              Check again
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                void logout()
              }}
            >
              Sign out
            </Button>
          </div>
        </RecoveryScreen>
      )

    case 'locked':
      return (
        <RecoveryScreen
          heading="Workspace locked"
          message="Your workspace has been locked due to inactivity. Check your session to continue."
        >
          <div className={styles.actions}>
            <Button
              variant="primary"
              onClick={() => {
                void recheck()
              }}
            >
              Check session
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                void logout()
              }}
            >
              Sign out
            </Button>
          </div>
        </RecoveryScreen>
      )

    case 'checkFailed':
      return (
        <RecoveryScreen
          heading="Unable to check your session"
          message="We could not confirm your session. Please try again."
        >
          <div className={styles.actions}>
            <Button
              variant="primary"
              onClick={() => {
                void recheck()
              }}
            >
              Retry
            </Button>
          </div>
        </RecoveryScreen>
      )

    case 'signingOut':
      return <SessionLoadingScreen message="Signing out..." />

    case 'logoutFailed':
      return (
        <RecoveryScreen
          heading="Sign-out could not be confirmed"
          message="We could not confirm that you have signed out. Please try again."
        >
          <div className={styles.actions}>
            <Button
              variant="primary"
              onClick={() => {
                void logout()
              }}
            >
              Retry sign out
            </Button>
          </div>
        </RecoveryScreen>
      )
  }

  return assertNever(state)
}

export default App
