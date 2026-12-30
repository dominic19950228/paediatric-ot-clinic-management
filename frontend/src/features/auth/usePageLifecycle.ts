import { useEffect } from 'react'

const CONCEAL_ATTRIBUTE = 'data-session-concealed'

export interface PageLifecycleHandlers {
  onPageHidePersisted: () => void
  onPageShowPersisted: () => void
  onPageShowNormal: () => void
}

export function concealApplication(): void {
  document.documentElement.setAttribute(CONCEAL_ATTRIBUTE, 'true')
}

export function revealApplication(): void {
  document.documentElement.removeAttribute(CONCEAL_ATTRIBUTE)
}

export function usePageLifecycle({
  onPageHidePersisted,
  onPageShowPersisted,
  onPageShowNormal,
}: PageLifecycleHandlers): void {
  useEffect(() => {
    const handlePageHide = (event: PageTransitionEvent): void => {
      if (event.persisted) {
        onPageHidePersisted()
      }
    }

    const handlePageShow = (event: PageTransitionEvent): void => {
      if (event.persisted) {
        onPageShowPersisted()
      } else {
        onPageShowNormal()
      }
    }

    window.addEventListener('pagehide', handlePageHide)
    window.addEventListener('pageshow', handlePageShow)

    return () => {
      window.removeEventListener('pagehide', handlePageHide)
      window.removeEventListener('pageshow', handlePageShow)
    }
  }, [onPageHidePersisted, onPageShowPersisted, onPageShowNormal])
}
