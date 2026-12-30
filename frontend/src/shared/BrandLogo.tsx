import styles from './BrandLogo.module.css'

interface BrandLogoProps {
  className?: string
}

function BrandLogo({ className }: BrandLogoProps) {
  const logoClassName = className
    ? `${styles.logo} ${className}`
    : styles.logo

  return (
    <svg
      className={logoClassName}
      viewBox="0 0 40 40"
      aria-hidden="true"
      focusable="false"
    >
      <circle className={styles.sun} cx="20" cy="9" r="6" />
      <path
        className={styles.mintLeaf}
        d="M2 13Q20 13 19 35Q2 33 2 13"
      />
      <path
        className={styles.paleLeaf}
        d="M38 13Q20 13 21 35Q38 33 38 13"
      />
    </svg>
  )
}

export default BrandLogo
