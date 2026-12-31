import { useId, useState } from 'react'
import type { ReactNode } from 'react'
import ScheduleBanner from './ScheduleBanner'
import ScheduleDateNavigation from './ScheduleDateNavigation'
import ScheduleDatePicker from './ScheduleDatePicker'
import ScheduleFilters from './ScheduleFilters'
import type { UseDailyScheduleResult } from './useDailySchedule'
import styles from './DailyScheduleWorkspace.module.css'

export interface DailyScheduleWorkspaceProps {
  schedule: UseDailyScheduleResult
  children?: ReactNode
  details?: ReactNode
}

function DailyScheduleWorkspace({
  schedule,
  children,
  details,
}: DailyScheduleWorkspaceProps) {
  const headingId = useId()
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false)

  return (
    <div className={styles.workspace}>
      <ScheduleBanner
        date={schedule.date}
        nowMs={schedule.nowMs}
        status={schedule.status}
        summary={schedule.summary}
        onChooseDate={() => {
          setIsDatePickerOpen(true)
        }}
      />

      <div className={styles.grid}>
        <section className={styles.appointments} aria-labelledby={headingId}>
          <div className={styles.headingRow}>
            <h2 id={headingId} className={styles.heading}>
              Appointments
            </h2>
            <ScheduleDateNavigation
              canGoPrevious={schedule.canGoPrevious}
              canGoNext={schedule.canGoNext}
              onPreviousDay={schedule.goToPreviousDay}
              onToday={schedule.goToToday}
              onNextDay={schedule.goToNextDay}
            />
          </div>

          <ScheduleFilters
            filters={schedule.filters}
            therapistCodes={schedule.therapistCodes}
            total={schedule.appointments.length}
            visibleCount={schedule.visibleAppointments.length}
            status={schedule.status}
            onSearchChange={schedule.setSearch}
            onStatusChange={schedule.setStatusFilter}
            onTherapistChange={schedule.setTherapistFilter}
            onClearFilters={schedule.clearFilters}
          />

          {children}
        </section>

        <div className={styles.details}>{details}</div>
      </div>

      <ScheduleDatePicker
        open={isDatePickerOpen}
        date={schedule.date}
        onConfirm={schedule.setDate}
        onClose={() => {
          setIsDatePickerOpen(false)
        }}
      />
    </div>
  )
}

export default DailyScheduleWorkspace
