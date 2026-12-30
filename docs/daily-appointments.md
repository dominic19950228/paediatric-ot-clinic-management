# Daily appointments · API v1

**Task 3.3 · Read-only endpoint.** The [daily appointment view](../backend/clinic/api/appointment_views.py) returns one Sydney calendar day. The [OpenAPI document](daily-appointments.openapi.json) contains the full six-row demo, empty and restricted responses. See [session authentication](authentication.md) and the [record access matrix](../README.md#who-can-see-what).

## Request

```http
GET /api/v1/appointments/?date=2027-05-05 HTTP/1.1
Accept: application/json
```

Use the existing Django session cookie. GET requires no CSRF header and accepts no business input from the body. Use the trailing slash. Django reverse name: `clinic_api:appointment-list`. The server determines the user, role, therapist and timezone. The client supplies only the calendar date.

### Processing order

1. Negotiate JSON only, including in DEBUG. Accept an omitted Accept header, wildcards accepting JSON or application/json. An incompatible Accept header returns 406. Disable DRF's query-string renderer override **on this view** so even `?format=xml` is handled as an unknown key after authorisation.
2. Apply SessionAuthentication, IsAuthenticated, HasClinicWorkspaceAccess and the two required group grants below. With JSON accepted, unauthorised requests return 403 before date validation.
3. For GET and HEAD check the decoded query keys first, then the number of date values, then the raw date string. Return the first applicable 400 below. Use `request.query_params.getlist("date")` to detect duplicates. Do not trim, normalise, or default to today.
4. Return the scoped day in one response. Disable pagination on this view only. An empty list is a successful response. Do not redirect to Admin.

| HTTP | Condition | Exact JSON detail for 400, example for other statuses |
| --- | --- | --- |
| 400 | Any other key, including page, format, status, therapist, site or Date | Unsupported query parameter. |
| 400 | Missing date or repeated date, including identical values | Provide exactly one date parameter. |
| 400 | Empty, whitespace, non-ASCII digits, bad padding, timestamp, invalid calendar date or unrepresentable bounds | Provide a valid Sydney date in YYYY-MM-DD format. |
| 403 | Missing or expired session, inactive account, ineligible role or missing required grant | You do not have permission to perform this action. |
| 405 | Authorised POST, PUT, PATCH or DELETE with valid CSRF | Method "POST" not allowed. |
| 406 | No acceptable JSON representation | Could not satisfy the request Accept header. |

Errors use a single non-empty string field, for example `{"detail":"Provide exactly one date parameter."}`. Never echo submitted values, account details or record counts. Consumers must not branch on DRF's human-readable 403/405/406 messages. Unsafe requests can fail CSRF with 403 before method dispatch. HEAD mirrors GET status and headers without a body. Authorised OPTIONS may expose standard DRF metadata without a date or records. Allow GET, HEAD and OPTIONS only. Keep all handled responses private with Cache-Control directives `private` and `no-store`, including errors. Additional cache directives are allowed.

## Access decisions

| Account or condition | Result |
| --- | --- |
| Owner or Receptionist with required grants | All appointments starting on that Sydney date, including inactive clients and all appointment statuses |
| Eligible linked OT with required grants | Only active clients currently assigned to this OT **and** appointments whose therapist is this OT |
| Eligible user with no matching rows | 200 with an empty results array, even if other users have appointments |
| Anonymous, inactive, superuser, no recognised role, conflicting business roles or unlinked OT | 403 |
| Either required group grant missing | 403, including on a day with no records |
| Room or therapist reference data unavailable | Keep the appointment and return null for each hidden reference separately |

- Recheck on every request. Both `clinic.view_appointment` and `clinic.view_client` must be defined for the effective role and held by its matching Django group. Direct user grants, unrelated groups and staff status cannot supply missing grants. A missing guardian or waitlist grant has no effect here.
- The required-grant check must precede the query. The existing selectors return empty querysets for both missing access and zero rows. Do not infer permission from whether data exists. Share the recognised-group check with the selectors to prevent drift.
- Start from `visible_appointments_for(request.user)`. It already scopes clients. Never fetch all records and filter them in the browser. Use `visible_rooms_for` and `visible_therapists_for` for each reference code. Room visibility is independent of site visibility. Do not substitute the current user's therapist code.
- Use a bounded query plan, for example a joined client and scoped subqueries for the two codes. Avoid permission checks or lazy relationship queries per row. Compare SQL counts for 1 and 30 visible rows using the same session setup.

## Time and ordering

Pass the sole decoded value to [sydney_day_bounds](../backend/clinic/api/schedule_dates.py). Map its ValueError to the invalid-date response. Filter by `start >= start_utc AND start < end_utc`. Each appointment belongs to its start day only, even when its end falls on a later date. A carry-in from the previous day is excluded. Sort by start instant ascending, then unique appointment code ascending using database string ordering. Compare instants, not formatted local times.

| Sydney date | Inclusive UTC start | Exclusive UTC end | Hours |
| --- | --- | --- | --- |
| 2027-05-05 | 2027-05-04T14:00:00Z | 2027-05-05T14:00:00Z | 24 |
| 2027-04-04 | 2027-04-03T13:00:00Z | 2027-04-04T14:00:00Z | 25 |
| 2027-10-03 | 2027-10-02T14:00:00Z | 2027-10-03T13:00:00Z | 23 |

## Success body

All keys below are required. Only the two reference codes allow null. Return exactly these fields. The example shows an eligible linked OT with no visible appointments.

```json
{
  "date": "2027-05-05",
  "timezone": "Australia/Sydney",
  "results": []
}
```

Example item from the same date for OT1:

```json
{
  "code": "A16",
  "start": "2027-05-05T13:00:00+10:00",
  "end": "2027-05-05T14:00:00+10:00",
  "status": "Confirmed",
  "client": {"code": "C16", "name": "Demo Child 16"},
  "therapist_code": "OT1",
  "room_code": "R1"
}
```

| Field | Contract |
| --- | --- |
| date, timezone | Requested date verbatim and the constant Australia/Sydney |
| results | Entire ordered array, no count, next, previous, summary or pagination wrapper |
| code | Stable appointment code, up to 20 characters. Use as the row key |
| start, end | Offset-aware ISO 8601 in Australia/Sydney, seconds included, six fractional digits for non-zero microseconds. Convert each instant separately. End must be later than start |
| status | Scheduled, Confirmed, Completed, Cancelled or NoShow, exactly as stored |
| client | Only code (up to 20 characters) and name (up to 150 characters) |
| therapist_code, room_code | Appointment reference codes (up to 20 characters), or null if hidden |

No database IDs, date of birth, guardian details, emails, account attributes, site, notes or audit timestamps. Use `client.code` to request the [client profile and authorised contacts](client-profile.md) separately.

## React handoff and acceptance

For the [synthetic data](../clinic.json) at 2027-05-05 12:00 Sydney, Owner, Receptionist and OT1 see A13 through A18 in order. OT2 sees zero. The demo clock is a UI fixture, never a query parameter.

- Derive total from the whole authorised array (6). Confirmed counts exact status matches (4). Upcoming requires Confirmed and start strictly after the reference instant (3). A15 remains Confirmed at noon. A16 is next. Local search and status filters leave these totals unchanged.
- Support all five statuses, including Scheduled even though it is absent from the demo day. Display NoShow as “No show”. Use a dash for null reference codes. Show the end date when it differs. On a repeated local hour include offsets to disambiguate.
- On date change clear previous details and ignore stale responses. Distinguish an empty day from no local filter matches. On 400 correct the request. On 403 clear protected data and check /api/v1/auth/me/ once to distinguish lost session from denied access. On network or server error show retry without stale records.

### Implementation and test sequence

| Task | Acceptance gate |
| --- | --- |
| 3.3B.1 | Write failing response tests for exact keys, demo ordering, empty day, all statuses, equal-start ties, cross-midnight records and more than 25 rows |
| 3.3B.2 | Write request tests for missing, blank, repeated and unknown parameters, invalid dates, exact boundaries, both DST days and repeated local times |
| 3.3C | Implement read-only serialization and the required group permission check. Test each missing grant, direct grants, unrelated groups and independent null references |
| 3.3D | Wire the view and URL. Verify JSON, cache directives, session/CSRF, unsupported methods, anonymous invalid date and no data mutations |
| 3.4 | Expand cross-OT and reassignment tests, revoke grants during a live session, compare query counts and run the full suite |

Never expose an unscoped route between tasks. The read contract excludes create, cancel, reschedule, waiting list, server-side search and weekly reporting.
