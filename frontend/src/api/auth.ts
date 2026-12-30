export type WorkspaceRole = 'Owner' | 'Receptionist' | 'OT'

export interface LoginCredentials {
  username: string
  password: string
}

export interface UserProfile {
  id: number
  username: string
  first_name: string
  last_name: string
  roles: WorkspaceRole[]
  therapist_code: string | null
  effective_role: WorkspaceRole | null
}

export interface LoginResult {
  user: UserProfile
  csrfToken: string
}

export type AuthOperation =
  | 'getCsrf'
  | 'signIn'
  | 'getCurrentUser'
  | 'signOut'

export type AuthErrorKind = 'http' | 'network' | 'protocol' | 'aborted'

export class AuthApiError extends Error {
  readonly operation: AuthOperation
  readonly kind: AuthErrorKind
  readonly status?: number

  constructor(
    operation: AuthOperation,
    kind: AuthErrorKind,
    message: string,
    status?: number,
  ) {
    super(message)
    this.name = 'AuthApiError'
    this.operation = operation
    this.kind = kind

    if (status !== undefined) {
      this.status = status
    }
  }
}

export function isAuthApiError(error: unknown): error is AuthApiError {
  return error instanceof AuthApiError
}

const AUTH_BASE_PATH = '/api/v1/auth/'
const JSON_MEDIA_TYPE = 'application/json'
const PROFILE_PROPERTIES = [
  'id',
  'username',
  'first_name',
  'last_name',
  'roles',
  'therapist_code',
  'effective_role',
] as const

interface AuthRequestOptions {
  method: 'GET' | 'POST'
  headers: Record<string, string>
  body?: string
}

interface JsonResponse {
  payload: unknown
  status: number
}

function createAuthError(
  operation: AuthOperation,
  kind: AuthErrorKind,
  status?: number,
): AuthApiError {
  let message: string

  switch (kind) {
    case 'http':
      message =
        status === undefined
          ? 'Authentication request failed.'
          : `Authentication request failed with HTTP status ${status}.`
      break
    case 'network':
      message = 'Unable to reach the authentication service.'
      break
    case 'protocol':
      message = 'The authentication service returned an unexpected response.'
      break
    case 'aborted':
      message = 'The authentication request was aborted.'
      break
  }

  return new AuthApiError(operation, kind, message, status)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function hasExactKeys(
  record: Record<string, unknown>,
  properties: readonly string[],
): boolean {
  return (
    Object.keys(record).length === properties.length &&
    properties.every((property) => Object.hasOwn(record, property))
  )
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

function isAbortedRequest(
  signal: AbortSignal | undefined,
  error?: unknown,
): boolean {
  return signal?.aborted === true || isAbortError(error)
}

function isValidCsrfToken(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function ensureCsrfToken(operation: AuthOperation, csrfToken: unknown): void {
  if (!isValidCsrfToken(csrfToken)) {
    throw createAuthError(operation, 'protocol')
  }
}

function parseWorkspaceRole(value: unknown): WorkspaceRole | null {
  if (value === 'Owner' || value === 'Receptionist' || value === 'OT') {
    return value
  }

  return null
}

function parseUserProfile(value: unknown): UserProfile | null {
  if (
    !isRecord(value) ||
    !hasExactKeys(value, PROFILE_PROPERTIES)
  ) {
    return null
  }

  const id = value.id
  const username = value.username
  const firstName = value.first_name
  const lastName = value.last_name
  const rawRoles = value.roles
  const therapistCode = value.therapist_code
  const rawEffectiveRole = value.effective_role

  if (
    typeof id !== 'number' ||
    !Number.isFinite(id) ||
    !Number.isInteger(id)
  ) {
    return null
  }

  if (typeof username !== 'string' || username.length === 0) {
    return null
  }

  if (typeof firstName !== 'string' || typeof lastName !== 'string') {
    return null
  }

  if (!Array.isArray(rawRoles)) {
    return null
  }

  const roles: WorkspaceRole[] = []
  const seenRoles = new Set<WorkspaceRole>()

  for (const rawRole of rawRoles) {
    const role = parseWorkspaceRole(rawRole)

    if (role === null || seenRoles.has(role)) {
      return null
    }

    seenRoles.add(role)
    roles.push(role)
  }

  if (therapistCode !== null && typeof therapistCode !== 'string') {
    return null
  }

  let effectiveRole: WorkspaceRole | null

  if (rawEffectiveRole === null) {
    effectiveRole = null
  } else {
    const parsedRole = parseWorkspaceRole(rawEffectiveRole)

    if (parsedRole === null) {
      return null
    }

    effectiveRole = parsedRole
  }

  if (
    effectiveRole === 'OT' &&
    (typeof therapistCode !== 'string' ||
      therapistCode.trim().length === 0)
  ) {
    return null
  }

  return {
    id,
    username,
    first_name: firstName,
    last_name: lastName,
    roles,
    therapist_code: therapistCode,
    effective_role: effectiveRole,
  }
}

function parseCsrfPayload(value: unknown): string | null {
  if (!isRecord(value) || !hasExactKeys(value, ['csrfToken'])) {
    return null
  }

  const csrfToken = value.csrfToken
  return isValidCsrfToken(csrfToken) ? csrfToken : null
}

function parseLoginResult(value: unknown): LoginResult | null {
  if (
    !isRecord(value) ||
    !hasExactKeys(value, ['user', 'csrfToken'])
  ) {
    return null
  }

  const user = parseUserProfile(value.user)
  const csrfToken = value.csrfToken

  if (user === null || !isValidCsrfToken(csrfToken)) {
    return null
  }

  return { user, csrfToken }
}

async function sendRequest(
  operation: AuthOperation,
  path: string,
  options: AuthRequestOptions,
  signal?: AbortSignal,
): Promise<Response> {
  if (signal?.aborted) {
    throw createAuthError(operation, 'aborted')
  }

  const requestInit: RequestInit = {
    method: options.method,
    headers: options.headers,
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    signal,
  }

  if (options.body !== undefined) {
    requestInit.body = options.body
  }

  let response: Response

  try {
    response = await fetch(`${AUTH_BASE_PATH}${path}`, requestInit)
  } catch (error) {
    if (isAbortedRequest(signal, error)) {
      throw createAuthError(operation, 'aborted')
    }

    throw createAuthError(operation, 'network')
  }

  if (signal?.aborted) {
    throw createAuthError(operation, 'aborted')
  }

  return response
}

function ensureExpectedStatus(
  operation: AuthOperation,
  response: Response,
  expectedStatus: number,
): void {
  if (response.status === expectedStatus) {
    return
  }

  if (response.status >= 200 && response.status < 300) {
    throw createAuthError(operation, 'protocol', response.status)
  }

  throw createAuthError(operation, 'http', response.status)
}

function hasJsonContentType(response: Response): boolean {
  const contentType = response.headers.get('Content-Type')

  if (contentType === null) {
    return false
  }

  const parameterIndex = contentType.indexOf(';')
  const mediaType =
    parameterIndex === -1
      ? contentType
      : contentType.slice(0, parameterIndex)

  return mediaType.trim().toLowerCase() === JSON_MEDIA_TYPE
}

async function readJsonResponse(
  operation: AuthOperation,
  response: Response,
  signal?: AbortSignal,
): Promise<JsonResponse> {
  if (!hasJsonContentType(response)) {
    throw createAuthError(operation, 'protocol', response.status)
  }

  let payload: unknown

  if (!signal) {
    try {
      payload = await response.json()
    } catch (error) {
      if (isAbortedRequest(signal, error)) {
        throw createAuthError(operation, 'aborted')
      }

      throw createAuthError(operation, 'protocol', response.status)
    }

    return { payload, status: response.status }
  }

  if (signal.aborted) {
    throw createAuthError(operation, 'aborted')
  }

  let abortHandler: (() => void) | undefined

  const abortPromise = new Promise<never>((_, reject) => {
    abortHandler = () => {
      reject(createAuthError(operation, 'aborted'))
    }
    signal.addEventListener('abort', abortHandler, { once: true })
  })

  try {
    const jsonPromise = response.json()
    payload = await Promise.race([jsonPromise, abortPromise])
  } catch (error) {
    if (error instanceof AuthApiError) {
      throw error
    }

    if (isAbortedRequest(signal, error)) {
      throw createAuthError(operation, 'aborted')
    }

    throw createAuthError(operation, 'protocol', response.status)
  } finally {
    if (abortHandler) {
      signal.removeEventListener('abort', abortHandler)
    }
  }

  if (signal.aborted) {
    throw createAuthError(operation, 'aborted')
  }

  return { payload, status: response.status }
}

async function requestJson(
  operation: AuthOperation,
  path: string,
  options: AuthRequestOptions,
  signal?: AbortSignal,
): Promise<JsonResponse> {
  const response = await sendRequest(operation, path, options, signal)
  ensureExpectedStatus(operation, response, 200)
  return readJsonResponse(operation, response, signal)
}

export async function getCsrf(signal?: AbortSignal): Promise<string> {
  const { payload, status } = await requestJson(
    'getCsrf',
    'csrf/',
    {
      method: 'GET',
      headers: { Accept: JSON_MEDIA_TYPE },
    },
    signal,
  )
  const csrfToken = parseCsrfPayload(payload)

  if (csrfToken === null) {
    throw createAuthError('getCsrf', 'protocol', status)
  }

  return csrfToken
}

export async function signIn(
  credentials: LoginCredentials,
  csrfToken: string,
  signal?: AbortSignal,
): Promise<LoginResult> {
  ensureCsrfToken('signIn', csrfToken)

  const requestBody = JSON.stringify({
    username: credentials.username.trim(),
    password: credentials.password,
  })
  const { payload, status } = await requestJson(
    'signIn',
    'login/',
    {
      method: 'POST',
      headers: {
        Accept: JSON_MEDIA_TYPE,
        'Content-Type': JSON_MEDIA_TYPE,
        'X-CSRFToken': csrfToken,
      },
      body: requestBody,
    },
    signal,
  )
  const loginResult = parseLoginResult(payload)

  if (loginResult === null) {
    throw createAuthError('signIn', 'protocol', status)
  }

  return loginResult
}

export async function getCurrentUser(
  signal?: AbortSignal,
): Promise<UserProfile> {
  const { payload, status } = await requestJson(
    'getCurrentUser',
    'me/',
    {
      method: 'GET',
      headers: { Accept: JSON_MEDIA_TYPE },
    },
    signal,
  )
  const profile = parseUserProfile(payload)

  if (profile === null) {
    throw createAuthError('getCurrentUser', 'protocol', status)
  }

  return profile
}

export async function signOut(
  csrfToken: string,
  signal?: AbortSignal,
): Promise<void> {
  ensureCsrfToken('signOut', csrfToken)

  const response = await sendRequest(
    'signOut',
    'logout/',
    {
      method: 'POST',
      headers: {
        Accept: JSON_MEDIA_TYPE,
        'X-CSRFToken': csrfToken,
      },
    },
    signal,
  )

  ensureExpectedStatus('signOut', response, 204)
}
