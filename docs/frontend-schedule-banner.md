# Daily schedule banner

Task 3.5.5D.1 · OT Clinic Manager · en-AU

The banner is the first section inside WorkspaceLayout's existing main. It answers three questions at a glance. Which day is selected? What time is it in Sydney now? How many authorised appointments are on that day?

## Public interface

Create a default export ScheduleBanner in frontend/src/features/schedule/ScheduleBanner.tsx and a sibling ScheduleBanner.module.css. Export ScheduleBannerProps with these required fields.

| Prop | Type | Meaning |
| --- | --- | --- |
| date | string | Valid selected Sydney calendar date, YYYY-MM-DD |
| nowMs | number | Current instant from useDailySchedule, including when browsing another day |
| status | ScheduleLoadStatus | Type-only import from ./scheduleState |
| summary | DailyScheduleSummary | Type-only import from ./scheduleLogic, based on all authorised appointments before filters |
| onChooseDate | () => void | Ask the parent to open the date picker. D.2 owns the picker |

Use a section with one h1 containing a time element with dateTime={date}. Use formatScheduleDate(date) and formatSydneyTime(nowMs) from ./scheduleDates. The parent will replace the temporary workspace landing heading when wiring the page. No extra main, nav, panel or app header.

## Content order

1. Small upper line “Daily schedule · Sydney 12:00” with a spaced middle dot. Use CSS uppercase. This is the current clock. Do not add a live region that announces each minute.
2. Date row “Wednesday 5 May 2027” with a 44 × 44 native button, type button, aria-label “Choose date”. Call onChooseDate exactly once on activation. Keep enabled in every state. Use a decorative inline SVG, 21 × 21, viewBox 0 0 24 24, fill none, stroke currentColor, strokeWidth 1.8, round caps and joins. Path data from the prototype is below.
3. One summary line. Keep the slot at least 23px tall on desktop and 18px on mobile to avoid layout jumps. Render text in DOM order. Hide visual separators from assistive technology using CSS borders.

~~~text
M4 5h16v16H4z M8 3v4m8-4v4M4 10h16M8 14h1m3 0h1m3 0h1M8 17h1m3 0h1
~~~

| Status | Summary content |
| --- | --- |
| ready | Bold count then lower-case label for total, confirmed, upcoming, in that order. Show zeroes on a valid empty day |
| loading | Loading schedule… |
| error or forbidden | Schedule unavailable |

Only ready may render counts, even if a previous non-zero summary is passed. Leave detailed error messages and retry controls to the list. Do not derive counts or show client names here.

## Layout and colour

Use the existing global font, focus outlines and CSS variables. Scope all new selectors to the module. Keep outer margin zero. WorkspaceLayout supplies top padding. The future parent owns the gap to the appointments panel (20px desktop, 16px tablet, 12px mobile).

- Full available width, no fixed height. Relative positioning, isolation isolate, overflow hidden, 18px radius, no border or shadow. Match the sky's left stop with #e1f1eb. Avoid a visible seam with the slightly different shared banner token.
- Place the decorative landscape in an empty ::before layer, position absolute, right 0, bottom 0, z-index -1, pointer-events none. Use url('../../assets/schedule-landscape.svg') right bottom / 100% 100% no-repeat. Keep the original preserveAspectRatio setting. Do not use cover or include another illustration.
- Upper line 12px/1.45, weight 700, tracking 1.55px, #26655d. Date row flex, centre aligned, gap 8px, margins 4px 0 10px. Reset global heading margin. Heading clamp(26px, 2.5vw, 34px), line-height 1.18, weight 700, tracking -1.2px, var(--color-brand-dark).
- Calendar button never shrinks. Centre icon using grid, radius 10px, colour var(--color-primary), background #ffffff78, 1px border #c4dcd3, white hover. Retain visible keyboard focus.
- Summary flex wrap, 14px/1.2, #335952. Align each number and label on the baseline, gap 6px. Bold numbers 19px in var(--color-brand-dark). Separate adjacent metrics with 1px #b9d6cc left borders and 17px inline padding, omitting the first left border and left padding. Use tabular numerals for the clock.

| Viewport | Banner padding | Landscape width × height | Adjustments |
| --- | --- | --- | --- |
| Above 1120px | 21px 28px 22px | 57% × 100% | Base style |
| 931–1120px | 21px 28px 22px | 52% × 100% | Base typography |
| 681–930px | 18px | 46% × 100% | Date gap 6px, metric inline padding 11px |
| Up to 680px | 14px 14px 55px | 68% × 58px | Put artwork below text, date row space-between, margin 0 0 4px, transparent borderless calendar button |
| Up to 415px | As above | As above | Reduce metric inline padding to 5px |
| Up to 355px | 14px 10px 55px | As above | Metric inline padding 4px, labels 11px |

At 680px and below use a 10px upper line with 1px tracking, heading clamp(20px, 5.7vw, 26px) with -0.8px tracking, summary labels 12px, numbers 15px, gap 4px. Allow long dates to wrap naturally. Keep text clear of trees, sun and kite. At narrow tablet widths constrain the date row if needed. Do not truncate dates, hide metrics or shrink the button.

## Acceptance examples

- Mixed clinic preview at 2027-05-05T02:00:00Z uses 7 total, 2 confirmed, 2 upcoming. The backend demo for the same instant uses 6, 4, 3. Neither set belongs in the implementation.
- Changing only nowMs updates the Sydney clock without moving the selected date. A filter change must not affect the supplied full-day counts.
- Check 320, 390, 680, 681, 768, 1024 and 1360px, a long date such as Wednesday 30 September 2026, three-digit counts, keyboard focus and 200% zoom.
- No fetch, timers, local state, session logic, data storage, routing, demo controls or changes to the current landing page in D.1.
