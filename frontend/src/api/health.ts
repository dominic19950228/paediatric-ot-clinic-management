export type HealthResponse = {
  status: 'ok'
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch('/api/v1/health/', {
    method: 'GET',
    headers: {
      Accept: 'application/json',
    },
    credentials: 'same-origin',
    signal,
  })

  if (!response.ok) {
    throw new Error('Health check failed.')
  }

  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new Error('Health response was not valid JSON.')
  }

  if (
    typeof payload !== 'object' ||
    payload === null ||
    !('status' in payload) ||
    payload.status !== 'ok'
  ) {
    throw new Error('Health response had an unexpected structure.')
  }

  return { status: 'ok' }
}
