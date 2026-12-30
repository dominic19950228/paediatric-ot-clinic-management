# React session architecture and API contract

**Task 3.5.4A | Design for the React workspace**

Baseline [ed424b9](https://github.com/dominic19950228/paediatric-ot-clinic-management/tree/ed424b9). The backend is implemented. The React integration below is planned for 3.5.4B-F.

[OpenAPI 3.1](authentication.openapi.json) · [Backend behaviour and setup](authentication.md) · [Django views](../backend/clinic/api/auth_views.py) · [Profile fields](../backend/clinic/api/auth_serializers.py) · [Role rules](../backend/clinic/access.py)

## Boundaries

Use one SessionProvider above App. It owns the current authenticated identity, request ordering and the masked CSRF token. App renders exactly one screen. Keep credentials in LoginPage and the current request only. Let Django authenticate, determine workspace eligibility and enforce every resource grant. Keep React, native fetch and the existing Vite proxy. No new packages, backend routes, token storage or client router are needed.

| Planned module under frontend/src | Responsibility |
| --- | --- |
| api/auth.ts | Typed operations, runtime validation of unknown JSON and safe errors. No React state, UI, storage or automatic retries. |
| features/auth/session.ts | Session state, context, useSession and pure transitions. No token or password in the public context. |
| features/auth/SessionProvider.tsx | Bootstrap, sign-in, sign-out, rechecks, cancellation and stale-response protection. Keep the token in a private ref. |
| features/auth/LoginPage.tsx | Existing validation, password masking, pending state, field focus and safe notices. |
| app/App.tsx | Select loading, login, unavailable, workspace and recovery views. Use the existing WorkspaceLayout only for eligible users. |

Keep one definition of WorkspaceRole and LoginCredentials. In B, move the type declarations to api/auth.ts and re-export them from their current modules for compatibility. Use type-only imports. Keep the transport independent of React.

## Wire contract

Use relative paths with trailing slashes. During development, open http://127.0.0.1:5173 and let [Vite](../frontend/vite.config.ts) proxy /api unchanged. Use the same hostname throughout. Both cookies are HttpOnly. Let the browser manage them. Use credentials same-origin, cache no-store, redirect error and Accept application/json. Set Content-Type application/json for the login body only. Never put a password or token into a URL, browser storage, analytics, logs or a reported exception.

| Method and path | Input | Required success | Expected failures |
| --- | --- | --- | --- |
| GET /api/v1/auth/csrf/ | No body | 200 with csrfToken and a browser-managed CSRF cookie | Network, protocol or server error |
| POST /api/v1/auth/login/ | X-CSRFToken plus JSON containing only username and password | 200 with user and a **new** csrfToken | 400 bad input, 401 invalid credentials, 403 CSRF |
| GET /api/v1/auth/me/ | Session cookie | 200 with the profile at the root | 403 no usable session |
| POST /api/v1/auth/logout/ | Session cookie and X-CSRFToken, no body | 204 with an empty body | 403 missing session or CSRF rejection |

```ts
type WorkspaceRole = 'Owner' | 'Receptionist' | 'OT'
interface LoginCredentials { username: string; password: string }
interface UserProfile {
  id: number
  username: string
  first_name: string
  last_name: string
  roles: WorkspaceRole[]
  therapist_code: string | null
  effective_role: WorkspaceRole | null
}
interface LoginResult { user: UserProfile; csrfToken: string }
declare function getCsrf(signal?: AbortSignal): Promise<string>
declare function signIn(credentials: LoginCredentials, csrfToken: string, signal?: AbortSignal): Promise<LoginResult>
declare function getCurrentUser(signal?: AbortSignal): Promise<UserProfile>
declare function signOut(csrfToken: string, signal?: AbortSignal): Promise<void>
```

- Trim username only. Preserve case and the 150-code-point limit. Preserve password whitespace exactly. Construct the two-key body explicitly. Never send role or therapist fields.
- Treat response data as unknown. Check exact success status, JSON media type and required field types before use. Accept empty first and last names. Require integer id, nonempty username and token, known role strings and both nullable fields explicitly present. An OT workspace requires a nonempty therapist code. A non-OT can retain a therapist code. Unknown or missing effective_role is a protocol error. Explicit null is valid.
- Use only effective_role for workspace selection. Never infer it from roles, staff status or therapist_code. Render the trimmed full name with username fallback. A null role covers superusers, conflicting or absent roles and unlinked OTs. Do not automatically redirect to Admin.
- Use a discriminated error with operation and kind (http, network, protocol, aborted), plus HTTP status when available. Map known failures to local copy. Preserve status even for an unexpected error body. Treat invalid 2xx data, HTML fallback and unexpected success codes as protocol failures. Never call json() on 204. Do not surface raw response bodies.

## State and screen transitions

Keep the session state as a discriminated union. Only ready contains a workspace profile with a non-null role. Use a sign-in notice code instead of exposing backend errors. Expose state, login(credentials), logout() and recheck() through context. Use one in-flight guard for mutations, set synchronously before the first await.

| State | Screen and allowed transitions |
| --- | --- |
| checking | Start here. GET me before rendering protected data. Valid profile goes to ready or unavailable. A 403 goes to signedOut. Other errors go to checkFailed. |
| signedOut | LoginPage. Submit valid input to signingIn. An initial anonymous visit shows no expired notice. |
| signingIn | Keep the same LoginPage mounted with isSubmitting. Obtain CSRF if absent, then POST login once. Save the rotated token. Route directly from user.effective_role. |
| ready | WorkspaceLayout receives displayName, role and onSignOut. Until 3.5.5, show a minimal signed-in landing view. |
| unavailable | Authenticated with null role. Show Workspace unavailable, Check again and Sign out. Fetch no clinic records. |
| checkFailed | Hide workspace. Offer Retry to call me. Never assume the user is signed out on a network failure. |
| signingOut | Immediately unmount clinic data and mask identity. Use the current token or GET csrf after a reload. POST logout once. |
| logoutFailed | Keep data hidden. Explain that sign-out could not be confirmed. Offer Retry sign out. Never restore cached records. |

### Failure recovery

1. For login 400, show “Check your username and password.” For 401, show “Incorrect username or password.” Preserve username, clear and mask password, focus the password field once enabled. Clear stale notices on edit. Use an incrementing failure id for repeated identical responses. Never retain credentials for retry.
2. For login 403, discard the token and require a new user submission with fresh CSRF. A failed CSRF bootstrap must not send login. If a submitted POST has an uncertain result (connection lost, 5xx or malformed success), check me once before deciding which screen is safe. Never replay credentials automatically.
3. Logout 204 clears the token and all user state. For logout 403, discard the token and call me once. If me returns 403, return to signedOut. If still authenticated, keep the screen locked and offer an explicit retry with fresh CSRF. On timeout, network failure or unconfirmed response, keep logoutFailed. A client-side clear alone cannot confirm server logout.
4. A 403 from a future [schedule](daily-appointments.md) or [profile](client-profile.md) request clears the affected data immediately. Coordinate one shared me check, separate from the blocking startup check. If me is 403, clear all data and show “Your session has expired. Sign in again.” If identity is unchanged, deny only the affected resource. A contact denial leaves an authorised schedule available. A profile 404 clears the selection and refreshes the schedule once. Never retry a denied request in a loop.

### Request ordering and lifecycle

- Use a provider generation counter and AbortController for reads. Check the generation after each await before committing results. Cleanup must tolerate StrictMode remounts. Ignore stale cancellations. A newer logout invalidates outstanding reads. Cancelling a POST does not undo server state.
- Drop cached data and invalidate in-flight clinic reads on changes to id, effective_role or therapist_code. Key the workspace by this identity. Discard old CSRF on a session switch. On restored browser history (pageshow.persisted), hide prior data and recheck me before reuse.
- Django has a sliding 1,800-second session. Avoid background polling. A local clock cannot determine whether a session is valid. On an idle screen, hide stale records at the local timeout and offer an explicit session check. Do not announce a confirmed logout until the server establishes it.
- Reuse the existing LoginPage callback and isSubmitting. Replace its temporary “Sign-in is not connected yet” path when wired. Keep no demo account on screen. A failed login must not mention account existence or inactivity.

## Delivery and acceptance

| Task | Evidence required |
| --- | --- |
| B | Test four typed operations, exact payload, rotated token, malformed JSON, unknown role, empty 204, HTTP failure and abort. No UI change. |
| C | Provider transitions, stale me after logout, duplicate submit guard, StrictMode cleanup and recheck coalescing. |
| D | Wire login, reload and logout through Vite. Exercise fresh-CSRF logout after reload. |
| E | Verify null role, denied resource, login 401/403, uncertain network outcome, failed logout and retry. |
| F | Browser walkthrough with synthetic Owner, Receptionist, OT1 and OT2 accounts. Check refresh, expiry, history restoration, token rotation and no credential persistence. Run frontend checks and Django regression tests. |

M3.5.5 and M3.5.6 consume the same identity and recovery rules for clinic data. Final acceptance of those screens requires their own integration tests.
