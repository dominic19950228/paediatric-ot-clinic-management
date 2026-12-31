import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { DailyAppointment } from '../../api/appointments'
import AppointmentDetailsDialog from './AppointmentDetailsDialog'
import AppointmentDetailsPanel from './AppointmentDetailsPanel'
import AppointmentList from './AppointmentList'
import DailyScheduleWorkspace from './DailyScheduleWorkspace'
import { useDailySchedule } from './useDailySchedule'

type MobileDetailsIntent = {
  date: string
  code: string
} | null

function isUsableFocusTarget(
  element: HTMLElement | null,
): element is HTMLElement {
  if (
    element === null ||
    !element.isConnected ||
    element.hidden ||
    element.closest('[hidden]') !== null
  ) {
    return false
  }

  if (
    element instanceof HTMLButtonElement ||
    element instanceof HTMLInputElement
  ) {
    if (element.disabled || element.matches(':disabled')) {
      return false
    }
  }

  const style = window.getComputedStyle(element)

  if (style.display === 'none' || style.visibility === 'hidden') {
    return false
  }

  return element.getClientRects().length > 0
}

function DailySchedulePage() {
  const schedule = useDailySchedule()
  const pageRef = useRef<HTMLDivElement>(null)
  const triggerButtonRef = useRef<HTMLButtonElement | null>(null)
  const wasDialogOpenRef = useRef(false)
  const mediaQuery = useMemo(
    () => window.matchMedia('(max-width: 930px)'),
    [],
  )
  const [isCompact, setIsCompact] = useState(() => mediaQuery.matches)
  const [mobileIntent, setMobileIntent] =
    useState<MobileDetailsIntent>(null)

  useEffect(() => {
    const handleMediaQueryChange = (
      event: MediaQueryListEvent,
    ): void => {
      const nextIsCompact =
        typeof event.matches === 'boolean'
          ? event.matches
          : mediaQuery.matches

      setIsCompact(nextIsCompact)

      if (!nextIsCompact) {
        setMobileIntent(null)
      }
    }

    mediaQuery.addEventListener('change', handleMediaQueryChange)

    return () => {
      mediaQuery.removeEventListener('change', handleMediaQueryChange)
    }
  }, [mediaQuery])

  let dialogAppointment: DailyAppointment | null = null
  let hasValidIntent = false

  if (
    isCompact &&
    schedule.status === 'ready' &&
    mobileIntent !== null &&
    mobileIntent.date === schedule.date &&
    schedule.selectedAppointment?.code === mobileIntent.code
  ) {
    const matchingAppointment = schedule.visibleAppointments.find(
      (appointment) => appointment.code === mobileIntent.code,
    )

    if (matchingAppointment !== undefined) {
      dialogAppointment = matchingAppointment
      hasValidIntent = true
    }
  }

  if (mobileIntent !== null && !hasValidIntent) {
    setMobileIntent(null)
  }

  const isDialogOpen = dialogAppointment !== null

  useLayoutEffect(() => {
    const wasDialogOpen = wasDialogOpenRef.current
    wasDialogOpenRef.current = isDialogOpen

    if (!wasDialogOpen || isDialogOpen) {
      return
    }

    const trigger = triggerButtonRef.current
    triggerButtonRef.current = null

    if (document.querySelector('dialog[open]') !== null) {
      return
    }

    const pageElement = pageRef.current

    if (pageElement === null) {
      return
    }

    const searchInput = pageElement.querySelector<HTMLInputElement>(
      'input[type="search"], input[aria-label="Search name or code"]',
    )
    const chooseDateButton = pageElement.querySelector<HTMLButtonElement>(
      'button[aria-label="Choose date"]',
    )
    const focusTargets: readonly (HTMLElement | null)[] = [
      trigger,
      searchInput,
      chooseDateButton,
    ]
    const target = focusTargets.find(isUsableFocusTarget)

    if (target !== undefined && document.activeElement !== target) {
      target.focus({ preventScroll: true })
    }
  }, [isDialogOpen])

  const handleSelect = (
    code: string,
    trigger: HTMLButtonElement,
  ): void => {
    if (schedule.status !== 'ready') {
      return
    }

    if (
      !schedule.visibleAppointments.some(
        (appointment) => appointment.code === code,
      )
    ) {
      return
    }

    const pageElement = pageRef.current

    if (
      pageElement !== null &&
      pageElement.querySelector('dialog[open]') !== null
    ) {
      return
    }

    schedule.selectAppointment(code)

    if (!isCompact) {
      return
    }

    triggerButtonRef.current = trigger
    setMobileIntent({ date: schedule.date, code })
  }

  const handleClose = (): void => {
    setMobileIntent(null)
  }

  const details =
    !isCompact && schedule.status === 'ready' ? (
      <AppointmentDetailsPanel appointment={schedule.selectedAppointment} />
    ) : null

  return (
    <div ref={pageRef}>
      <DailyScheduleWorkspace schedule={schedule} details={details}>
        {schedule.status === 'ready' && (
          <AppointmentList
            appointments={schedule.visibleAppointments}
            selectedCode={schedule.selectedAppointment?.code ?? null}
            nextCode={schedule.nextAppointment?.code ?? null}
            onSelect={handleSelect}
          />
        )}
      </DailyScheduleWorkspace>
      <AppointmentDetailsDialog
        open={isDialogOpen}
        appointment={dialogAppointment}
        onClose={handleClose}
      />
    </div>
  )
}

export default DailySchedulePage
