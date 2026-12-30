import type { WorkspaceRole } from '../api/auth'
import BrandLogo from '../shared/BrandLogo'
import styles from './AppHeader.module.css'

export type { WorkspaceRole } from '../api/auth'

export interface AppHeaderProps {
  displayName: string
  role: WorkspaceRole
  onSignOut?: () => void
  isSigningOut?: boolean
}

function AppHeader({
  displayName,
  role,
  onSignOut,
  isSigningOut = false,
}: AppHeaderProps) {
  return (
    <header className={styles.header}>
      <div className={styles.inner}>
        <div className={styles.brand}>
          <BrandLogo />
          <span className={styles.brandName}>OT Clinic Manager</span>
        </div>
        <div className={styles.account}>
          <div className={styles.identity}>
            <span className={styles.displayName}>{displayName}</span>
            <span className={styles.role}>{role}</span>
          </div>
          <button
            type="button"
            className={styles.signOutButton}
            onClick={onSignOut}
            disabled={!onSignOut || isSigningOut}
          >
            {isSigningOut ? 'Signing out...' : 'Sign out'}
          </button>
        </div>
      </div>
    </header>
  )
}

export default AppHeader
