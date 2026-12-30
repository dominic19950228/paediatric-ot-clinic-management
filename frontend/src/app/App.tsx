import { useEffect, useState } from 'react'
import { fetchHealth } from '../api/health'
import Button from '../shared/Button'
import FeedbackMessage from '../shared/FeedbackMessage'
import Panel from '../shared/Panel'
import WorkspaceLayout from './WorkspaceLayout'
import styles from './App.module.css'

type ConnectionState = 'checking' | 'connected' | 'failed'

const STATUS_LABELS: Record<ConnectionState, string> = {
  checking: 'Checking...',
  connected: 'Connected',
  failed: 'Connection failed',
}

function App() {
  const [connectionState, setConnectionState] =
    useState<ConnectionState>('checking')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) {
          setConnectionState('connected')
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setConnectionState('failed')
        }
      })

    return () => {
      controller.abort()
    }
  }, [attempt])

  const retry = () => {
    setConnectionState('checking')
    setAttempt((currentAttempt) => currentAttempt + 1)
  }

  // Temporary presentation values; replaced by the authenticated user in Task 3.5.4.
  return (
    <WorkspaceLayout displayName="Alex Morgan" role="Receptionist">
      <div className={styles.content}>
        <p className={styles.previewNotice}>
          Development preview · Demo identity
        </p>
        <section aria-labelledby="app-title">
          <Panel>
            <p className={styles.eyebrow}>Frontend development environment</p>
            <h1 id="app-title" className={styles.title}>
              Development environment
            </h1>
            <div className={styles.status}>
              <p className={styles.statusLabel}>Backend connection:</p>
              {connectionState === 'failed' ? (
                <FeedbackMessage variant="error">
                  {STATUS_LABELS.failed}
                </FeedbackMessage>
              ) : (
                <p
                  className={`${styles.statusValue} ${styles[connectionState]}`}
                  role="status"
                >
                  {STATUS_LABELS[connectionState]}
                </p>
              )}
              {connectionState === 'failed' && (
                <Button type="button" variant="primary" onClick={retry}>
                  Retry
                </Button>
              )}
            </div>
          </Panel>
        </section>
      </div>
    </WorkspaceLayout>
  )
}

export default App
