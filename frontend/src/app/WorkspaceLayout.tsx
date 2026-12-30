import type { ReactNode } from 'react'
import type { WorkspaceRole } from '../api/auth'
import AppHeader from './AppHeader'
import styles from './WorkspaceLayout.module.css'

export interface WorkspaceLayoutProps {
  displayName: string
  role: WorkspaceRole
  onSignOut?: () => void
  isSigningOut?: boolean
  children: ReactNode
}

function WorkspaceLayout({
  displayName,
  role,
  onSignOut,
  isSigningOut,
  children,
}: WorkspaceLayoutProps) {
  return (
    <div className={styles.layout}>
      <a className={styles.skipLink} href="#main-content">
        Skip to main content
      </a>
      <AppHeader
        displayName={displayName}
        role={role}
        onSignOut={onSignOut}
        isSigningOut={isSigningOut}
      />
      <main id="main-content" tabIndex={-1} className={styles.main}>
        {children}
      </main>
    </div>
  )
}

export default WorkspaceLayout
