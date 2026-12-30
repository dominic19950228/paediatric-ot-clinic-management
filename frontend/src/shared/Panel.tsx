import type { HTMLAttributes } from 'react'
import styles from './Panel.module.css'

export interface PanelProps extends HTMLAttributes<HTMLDivElement> {
  padded?: boolean
}

function Panel({
  padded = true,
  className,
  children,
  ...panelProps
}: PanelProps) {
  const panelClassName = [
    styles.panel,
    padded ? styles.padded : null,
    className,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div {...panelProps} className={panelClassName}>
      {children}
    </div>
  )
}

export default Panel
