# Client profile and family contacts · API v1

**Task 3.5 · Implemented contract.** From a [daily appointment](daily-appointments.md), use client.code to fetch the selected child's profile. The endpoint is read-only. Use only synthetic data.

## Request

```http
GET /api/v1/clients/C01/ HTTP/1.1
Accept: application/json
```

Django path `clients/<str:code>/` under the existing v1 prefix. Reverse name `clinic_api:client-detail`, keyword `code`. Match the decoded code exactly and case-sensitively. No numeric primary-key fallback, trimming, case conversion or hardcoded C prefix. Use a single URL-encoded path segment. This contract applies to requests matching the route.

## Authorisation and processing order

1. Use the same JSON-only negotiation as daily appointments, including in DEBUG. Unacceptable Accept returns 406. Disable the format query override locally. Keep global settings unchanged.
2. Use SessionAuthentication, IsAuthenticated, HasClinicWorkspaceAccess and a dedicated client profile read permission. Require all three grants in the effective role definition and its matching Group on every request: `clinic.view_client`, `clinic.view_clientguardian`, `clinic.view_guardian`. A missing grant returns 403 before parameter validation or record lookup, even for clients without contacts. Direct grants, unrelated groups and staff status cannot replace a missing business grant. Appointment permission is independent.
3. For authorised GET and HEAD, reject any query parameter, including format, with 400 and `{"detail":"Unsupported query parameter."}`.
4. Look up the code only within `visible_clients_for(user)`. Owner and Receptionist see all client statuses. A linked OT sees only active clients currently assigned to that OT, independent of appointment history. Return the identical 404 body `{"detail":"Not found."}` for absent and out-of-scope clients. An overlength code also gets this response.
5. Scope `visible_client_guardians_for(user)` to this client, intersect with `visible_guardians_for(user)` and join the guardian. Do not expand a guardian's reverse relationships. Derive is_primary from this specific link. Resolve assigned_therapist_code through `visible_therapists_for(user)`. Never fall back to an unrestricted related value.
6. Return the current authorised data on each new request. Transfer, deactivation, revoked access and restored access must take effect without a new login.

## Response

Full example for C01 in the synthetic seed:

```json
{
  "code": "C01",
  "name": "Demo Child 01",
  "status": "active",
  "assigned_therapist_code": "OT1",
  "contacts": [
    {"code": "G01", "name": "Demo Guardian 01", "email": "g1@example.invalid", "is_primary": true},
    {"code": "G41", "name": "Demo Guardian 41", "email": "g41@example.invalid", "is_primary": false}
  ]
}
```

- Exact keys at both levels. Codes, names and email are strings. Client status is active, waiting or inactive. Only assigned_therapist_code permits null, for an unassigned client or a hidden therapist. No DOB, database IDs, timestamps, appointments, siblings, unrelated contacts or account fields.
- contacts is an unpaginated array, empty when no links are visible. Sort primary first, then guardian code ascending. is_primary is boolean. Never promote a secondary contact when there is no primary.
- The seed links G01 to C01 and C02. C02 returns G01 alone. For cross-OT tests use a separate fixture where the shared contact is primary for only one client. Confirm no sibling code, name, relationship or secondary contact crosses profiles.
- All handled responses include Cache-Control directives private and no-store. JSON errors contain only a non-empty detail string. Do not reflect user input or private data. HEAD follows GET with no body. Authenticated and authorised OPTIONS allows GET, HEAD, OPTIONS. POST, PUT, PATCH and DELETE with valid CSRF and access return 405 without modifying data. Session CSRF checks can return 403 first.

## React and delivery

Fetch on selection. Clear the previous profile immediately and ignore late results after a switch. On 403 check the existing me endpoint once. If only contact access is missing, keep the authorised schedule available. On 404 clear the profile and refresh the schedule. Show a distinct empty state for zero contacts.

- **3.5B** Write contract tests with real session login, relationship fixtures, access changes and HTTP controls.
- **3.5C** Implement scoped lookup, read-only serializers, permission, view and URL. Run integration tests and the full regression suite before committing.
