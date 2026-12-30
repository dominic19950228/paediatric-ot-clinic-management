# Session API and workspace roles

[Project overview](../README.md) · [Routes](../backend/clinic/api/urls.py) · [Profile contract tests](../backend/clinic/test_auth_effective_role.py)

## API Endpoints

The authentication endpoints return JSON responses, except that a successful logout returns an empty HTTP 204 response. The health endpoint returns JSON by default and may additionally expose the browsable API renderer when `DEBUG` is enabled.

| Method | Endpoint | Authentication | CSRF required | Purpose | Success status |
| --- | --- | --- | --- | --- | --- |
| GET | `/api/v1/health/` | None | No | Lightweight liveness check (does not access the database) | 200 |
| GET | `/api/v1/auth/csrf/` | None | No | Issue a masked CSRF token and set the CSRF cookie | 200 |
| POST | `/api/v1/auth/login/` | None | Yes | Establish a Django session for valid credentials | 200 |
| GET | `/api/v1/auth/me/` | Session | No (safe method) | Return the authenticated user's profile | 200 |
| POST | `/api/v1/auth/logout/` | Session | Yes | Invalidate the current session | 204 |

### Session authentication flow

1. `GET /api/v1/auth/csrf/` and retain the CSRF cookie.
2. `POST /api/v1/auth/login/` with the username and password as JSON. Send the masked `csrfToken` from the JSON response in the `X-CSRFToken` header together with the corresponding CSRF cookie. The masked token does not need to equal the raw cookie value.
3. Retain the authenticated session cookie and the refreshed CSRF token returned by the login response.
4. `GET /api/v1/auth/me/` to retrieve the authenticated user's profile.
5. `POST /api/v1/auth/logout/` with the current CSRF token to invalidate the session.

The examples use fictional credentials and an illustrative ID.

CSRF token response — `GET /api/v1/auth/csrf/`

```json
{ "csrfToken": "<masked-csrf-token>" }
```

Login request — `POST /api/v1/auth/login/`

```json
{ "username": "demo_ot1", "password": "<user-supplied-password>" }
```

Successful login response — `POST /api/v1/auth/login/`

```json
{
    "user": {
        "id": 1,
        "username": "demo_ot1",
        "first_name": "Demo",
        "last_name": "Therapist One",
        "roles": ["OT"],
        "therapist_code": "OT1",
        "effective_role": "OT"
    },
    "csrfToken": "<fresh-masked-csrf-token>"
}
```

Current-user response — `GET /api/v1/auth/me/`

```json
{
    "id": 1,
    "username": "demo_ot1",
    "first_name": "Demo",
    "last_name": "Therapist One",
    "roles": ["OT"],
    "therapist_code": "OT1",
    "effective_role": "OT"
}
```

### Response codes

| Code | Meaning on these endpoints |
| --- | --- |
| 200 OK | Successful read or login |
| 204 No Content | Successful logout (empty body) |
| 400 Bad Request | Missing, empty or invalid login fields, or unexpected fields in the login payload |
| 401 Unauthorized | Unknown username, incorrect password or inactive account (single generic message) |
| 403 Forbidden | Missing or invalid CSRF token, or unauthenticated access to a protected endpoint |
| 405 Method Not Allowed | Unsupported HTTP method on an endpoint |
| 406 Not Acceptable | Authentication endpoint request accepts only response formats other than JSON |

## Try a session

After [local setup](../README.md#run-locally), use a private PowerShell terminal. Choose `demo_ot1` and the password set by `setup_demo_users`. This example uses the same cookie jar and host throughout. The request body contains the password in memory, so avoid logging it.

```powershell
$base = 'http://127.0.0.1:8000/api/v1/auth'
$credential = Get-Credential -UserName 'demo_ot1' -Message 'Local synthetic account'
$csrf = Invoke-RestMethod -Uri "$base/csrf/" -SessionVariable clinicSession
$headers = @{ 'X-CSRFToken' = $csrf.csrfToken }
$body = @{
    username = $credential.UserName
    password = $credential.GetNetworkCredential().Password
} | ConvertTo-Json
try {
    $login = Invoke-RestMethod -Method Post -Uri "$base/login/" -WebSession $clinicSession -Headers $headers -ContentType 'application/json' -Body $body
    $headers['X-CSRFToken'] = $login.csrfToken
    try {
        Invoke-RestMethod -Uri "$base/me/" -WebSession $clinicSession
        $api = 'http://127.0.0.1:8000/api/v1'
        $day = Invoke-RestMethod -Uri "$api/appointments/?date=2027-05-05" -WebSession $clinicSession
        $day.results | Select-Object code,start,status
        $slot = $day.results | Where-Object { $_.code -eq 'A16' } | Select-Object -First 1
        if ($slot) {
            $code = [Uri]::EscapeDataString($slot.client.code)
            $child = Invoke-RestMethod -Uri "$api/clients/$code/" -WebSession $clinicSession
            $child.contacts | Select-Object code,name,is_primary
        }
    } finally {
        Invoke-RestMethod -Method Post -Uri "$base/logout/" -Headers $headers -WebSession $clinicSession
    }
} finally {
    Remove-Variable body,credential,headers,csrf,clinicSession,login,api,day,slot,code,child -ErrorAction SilentlyContinue
}
```

On the original seed, OT1 sees six [appointments](daily-appointments.md). A16 leads to [client C16](client-profile.md) and primary guardian G16. The example skips the lookup if A16 is absent. The inner `finally` logs out even if a read fails.

## Workspace eligibility

Use `user.effective_role` on login and `effective_role` at the root of the Me response. Both use the same [serializer](../backend/clinic/api/auth_serializers.py). The key is required, read-only and nullable. Consumers with a strict six-field schema must add it. Supplying it during login returns 400 with valid CSRF credentials.

| Profile field | Meaning |
| --- | --- |
| `id`, `username`, `first_name`, `last_name` | Account identity |
| `roles` | Sorted recognised business group names. Unrelated groups are ignored. |
| `therapist_code` | Linked profile code or null, independent of business role |
| `effective_role` | Current workspace eligibility, recalculated for each response |

| Authenticated account | Result |
| --- | --- |
| Owner or Receptionist as the only recognised group | `Owner` or `Receptionist` |
| OT with a linked therapist | `OT` |
| OT without a linked therapist | `null` |
| No recognised group, conflicting roles or superuser | `null` |

The staff flag does not select a workspace. Removing a model permission restricts that resource without changing the role. Direct grants cannot create a role. Passwords, email addresses, staff flags, permission lists and session identifiers are omitted from profiles.

**Example transition.** After an OT switches to Receptionist, the next Me response shows `roles: ["Receptionist"]` and `effective_role: "Receptionist"`. The linked `therapist_code` remains `"OT1"` until the link changes. See [same-session tests](../backend/clinic/test_auth_effective_role_changes.py).

### Client handling

- A 200 with explicit `null` means the account is signed in without workspace access. Offer recheck and logout. A missing or unknown role value should block workspace rendering and prompt a retry.
- A 403 from Me means there is no usable authenticated profile. This also occurs while an account is inactive. Other 403 responses can indicate a CSRF problem. Check session state before deciding to sign out.
- On reload, fetch Me before showing protected records. Clear cached records on logout or identity, role or therapist changes. Avoid background polling that keeps a session alive.

## Session and CSRF Security

The API uses Django's database-backed sessions and CSRF middleware. See the [Django settings](../backend/config/settings.py) for the full configuration.

| Setting | Value | Purpose |
| --- | --- | --- |
| `SESSION_COOKIE_HTTPONLY` | `True` | Session cookie is not readable by client-side script |
| `CSRF_COOKIE_HTTPONLY` | `True` | CSRF cookie is not readable by script. Tokens are obtained via JSON responses instead |
| `SESSION_COOKIE_SAMESITE` / `CSRF_COOKIE_SAMESITE` | `"Lax"` | Cookies are sent on same-site requests and top-level navigations |
| `SESSION_COOKIE_PATH` / `CSRF_COOKIE_PATH` | `"/"` | Cookies are sent for all application paths |
| `SESSION_COOKIE_AGE` | `1800` | Server-side session expires 30 minutes after last activity |
| `SESSION_SAVE_EVERY_REQUEST` | `True` | Eligible requests refresh the session expiry (sliding expiry) |
| `SESSION_EXPIRE_AT_BROWSER_CLOSE` | `True` | Requests a browser-session cookie rather than a persistent cookie |
| `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` | `not DEBUG` | Secure attribute enabled outside development |

- Sessions expire 30 minutes after the last eligible HTTP request. The expiry slides forward with activity. Background requests such as polling or prefetching may also extend a session, so this is not a strict human-inactivity timeout.
- `SESSION_EXPIRE_AT_BROWSER_CLOSE` asks the browser for a session cookie, but browser session restoration may preserve cookies. It does not guarantee server-side invalidation on browser close.
- `HttpOnly` reduces the exposure of cookies to script-based attacks but does not prevent XSS by itself. `SameSite` complements CSRF validation rather than replacing it.
- CSRF tokens are returned as masked tokens in JSON responses. Login rotates the CSRF secret and returns a fresh token. Starting a session from an anonymous one also rotates the session key. Logout flushes the session so it cannot be reused.
- Authentication responses include `Cache-Control: no-store` protections.
- `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE` are enabled when `DEBUG` is false, so production deployments require HTTPS. The `Secure` attribute controls cookie transmission only. It does not configure HTTPS or perform HTTP-to-HTTPS redirects.

| Setting | Development (`DJANGO_DEBUG=true`) | Debug disabled (`DJANGO_DEBUG=false`) |
| --- | --- | --- |
| `DEBUG` | `True` | `False` |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `False` (plain HTTP on localhost) | `True` (requires HTTPS) |
