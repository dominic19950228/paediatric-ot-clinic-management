import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from 'react'
import type { ReactNode } from 'react'
import {
  getCsrf,
  getCurrentUser,
  isAuthApiError,
  signIn,
  signOut,
} from '../../api/auth'
import type { AuthApiError, LoginCredentials } from '../../api/auth'
import {
  SessionContext,
  initialSessionState,
  sessionReducer,
} from './session'
import type {
  SessionAction,
  SessionContextValue,
  SessionNotice,
  SessionState,
} from './session'
import {
  concealApplication,
  revealApplication,
  usePageLifecycle,
} from './usePageLifecycle'
import { useSessionTimeout } from './useSessionTimeout'

interface SessionProviderProps {
  children: ReactNode
}

interface OperationHandle {
  generation: number
  controller: AbortController
}

interface SessionCheckOptions {
  previousAuthenticated: boolean
  clearCsrf: boolean
}

function noticeForAuthError(error: AuthApiError): SessionNotice {
  switch (error.kind) {
    case 'network':
    case 'aborted':
      return 'networkError'
    case 'protocol':
      return 'protocolError'
    case 'http':
      if (
        error.status !== undefined &&
        (error.status >= 500 || error.status === 429)
      ) {
        return 'serverError'
      }
      return 'protocolError'
  }
}

function noticeForError(error: unknown): SessionNotice {
  return isAuthApiError(error) ? noticeForAuthError(error) : 'protocolError'
}

function noticeForCsrfError(error: unknown): SessionNotice {
  if (!isAuthApiError(error)) {
    return 'protocolError'
  }

  if (error.kind === 'http' && error.status === 403) {
    return 'csrfFailed'
  }

  return noticeForAuthError(error)
}

function noticeForLoginFailure(error: AuthApiError): SessionNotice {
  if (error.kind === 'http') {
    if (error.status === 400) {
      return 'invalidInput'
    }
    if (error.status === 401) {
      return 'invalidCredentials'
    }
    if (error.status === 403) {
      return 'csrfFailed'
    }
  }

  return noticeForAuthError(error)
}

function isForbiddenError(error: unknown): boolean {
  return (
    isAuthApiError(error) && error.kind === 'http' && error.status === 403
  )
}

function isUncertainLoginFailure(error: AuthApiError): boolean {
  if (error.kind === 'http') {
    return error.status !== undefined && error.status >= 500
  }

  return true
}

function assertNever(value: never): never {
  throw new Error(`Unexpected session value: ${String(value)}`)
}

export default function SessionProvider({ children }: SessionProviderProps) {
  const [state, dispatch] = useReducer(sessionReducer, initialSessionState)
  const [sessionEpoch, setSessionEpoch] = useState(0)
  const [restorationRevision, setRestorationRevision] = useState(0)
  const stateRef = useRef<SessionState>(initialSessionState)
  const sessionEpochRef = useRef(0)
  // Preserve the origin of a session check across transient failures and retries.
  const wasAuthenticatedRef = useRef(false)
  const csrfTokenRef = useRef<string | null>(null)
  const generationRef = useRef(0)
  const controllerRef = useRef<AbortController | null>(null)
  const checkPromiseRef = useRef<Promise<void> | null>(null)
  const mutationInFlightRef = useRef(false)
  const mountedRef = useRef(true)
  const pageSuspendedRef = useRef(false)
  const restorationTokenRef = useRef(0)
  const pendingRestorationTokenRef = useRef<number | null>(null)
  const restorationInProgressRef = useRef(false)
  const restorationStartEpochRef = useRef(0)

  const applyAction = useCallback((action: SessionAction): void => {
    const previousState = stateRef.current
    const nextState = sessionReducer(previousState, action)
    stateRef.current = nextState
    if (nextState.status === 'signedOut') {
      wasAuthenticatedRef.current = false
    }

    if (
      nextState !== previousState &&
      (action.type === 'CHECK_SUCCEEDED' || action.type === 'LOGIN_SUCCEEDED')
    ) {
      wasAuthenticatedRef.current = true
      sessionEpochRef.current += 1
      setSessionEpoch(sessionEpochRef.current)
    }

    dispatch(action)
  }, [])

  const abortActiveController = useCallback((): void => {
    const controller = controllerRef.current
    if (controller !== null) {
      controllerRef.current = null
      controller.abort()
    }
  }, [])

  const beginOperation = useCallback((): OperationHandle => {
    abortActiveController()
    const generation = generationRef.current + 1
    generationRef.current = generation
    const controller = new AbortController()
    controllerRef.current = controller
    return { generation, controller }
  }, [abortActiveController])

  const isCurrent = useCallback((operation: OperationHandle): boolean => {
    return (
      mountedRef.current &&
      generationRef.current === operation.generation &&
      !operation.controller.signal.aborted
    )
  }, [])

  const startSessionCheck = useCallback(
    async (options: SessionCheckOptions): Promise<void> => {
      const operation = beginOperation()

      if (options.clearCsrf) {
        csrfTokenRef.current = null
      }

      applyAction({ type: 'CHECK_STARTED' })

      try {
        const user = await getCurrentUser(operation.controller.signal)

        if (!isCurrent(operation)) {
          return
        }

        applyAction({ type: 'CHECK_SUCCEEDED', user })
      } catch (error) {
        if (!isCurrent(operation)) {
          return
        }

        if (isForbiddenError(error)) {
          if (options.previousAuthenticated) {
            applyAction({ type: 'SESSION_EXPIRED' })
          } else {
            applyAction({ type: 'CHECK_ANONYMOUS' })
          }
          return
        }

        applyAction({ type: 'CHECK_FAILED', notice: noticeForError(error) })
      } finally {
        if (controllerRef.current === operation.controller) {
          controllerRef.current = null
        }
      }
    },
    [applyAction, beginOperation, isCurrent],
  )

  const clearCheckPromise = useCallback(
    (checkPromise: Promise<void>): void => {
      if (checkPromiseRef.current === checkPromise) {
        checkPromiseRef.current = null
      }
    },
    [],
  )

  const beginTrackedCheck = useCallback(
    (options: SessionCheckOptions): Promise<void> => {
      const checkPromise = startSessionCheck(options)
      checkPromiseRef.current = checkPromise
      void checkPromise.then(
        () => clearCheckPromise(checkPromise),
        () => clearCheckPromise(checkPromise),
      )
      return checkPromise
    },
    [clearCheckPromise, startSessionCheck],
  )

  const reconcileLogin = useCallback(
    async (operation: OperationHandle): Promise<void> => {
      if (!isCurrent(operation)) {
        return
      }

      applyAction({ type: 'CHECK_STARTED' })

      try {
        const user = await getCurrentUser(operation.controller.signal)

        if (!isCurrent(operation)) {
          return
        }

        applyAction({ type: 'CHECK_SUCCEEDED', user })
      } catch (error) {
        if (!isCurrent(operation)) {
          return
        }

        if (isForbiddenError(error)) {
          applyAction({ type: 'CHECK_ANONYMOUS' })
          return
        }

        applyAction({ type: 'CHECK_FAILED', notice: noticeForError(error) })
      }
    },
    [applyAction, isCurrent],
  )

  const performLogin = useCallback(
    async (
      credentials: LoginCredentials,
      operation: OperationHandle,
    ): Promise<void> => {
      let csrfToken = csrfTokenRef.current

      if (csrfToken === null) {
        try {
          csrfToken = await getCsrf(operation.controller.signal)
        } catch (error) {
          if (!isCurrent(operation)) {
            return
          }

          applyAction({
            type: 'LOGIN_FAILED',
            notice: noticeForCsrfError(error),
          })
          return
        }

        if (!isCurrent(operation)) {
          return
        }

        csrfTokenRef.current = csrfToken
      }

      try {
        const result = await signIn(
          credentials,
          csrfToken,
          operation.controller.signal,
        )

        if (!isCurrent(operation)) {
          return
        }

        csrfTokenRef.current = result.csrfToken
        applyAction({ type: 'LOGIN_SUCCEEDED', user: result.user })
      } catch (error) {
        if (!isCurrent(operation)) {
          return
        }

        if (!isAuthApiError(error)) {
          applyAction({ type: 'LOGIN_FAILED', notice: 'protocolError' })
          return
        }

        if (error.kind === 'http' && error.status === 403) {
          csrfTokenRef.current = null
          applyAction({ type: 'LOGIN_FAILED', notice: 'csrfFailed' })
          return
        }

        if (isUncertainLoginFailure(error)) {
          csrfTokenRef.current = null
          await reconcileLogin(operation)
          return
        }

        applyAction({
          type: 'LOGIN_FAILED',
          notice: noticeForLoginFailure(error),
        })
      }
    },
    [applyAction, isCurrent, reconcileLogin],
  )

  const login = useCallback(
    async (credentials: LoginCredentials): Promise<void> => {
      if (!mountedRef.current || mutationInFlightRef.current) {
        return
      }

      if (stateRef.current.status !== 'signedOut') {
        return
      }

      mutationInFlightRef.current = true
      const operation = beginOperation()

      try {
        applyAction({ type: 'LOGIN_STARTED' })
        await performLogin(credentials, operation)
      } finally {
        if (controllerRef.current === operation.controller) {
          controllerRef.current = null
        }

        if (generationRef.current === operation.generation) {
          mutationInFlightRef.current = false
        }
      }
    },
    [applyAction, beginOperation, performLogin],
  )

  const reconcileLogout = useCallback(
    async (operation: OperationHandle): Promise<void> => {
      if (!isCurrent(operation)) {
        return
      }

      try {
        await getCurrentUser(operation.controller.signal)

        if (!isCurrent(operation)) {
          return
        }

        applyAction({ type: 'LOGOUT_FAILED', notice: 'csrfFailed' })
      } catch (error) {
        if (!isCurrent(operation)) {
          return
        }

        if (isForbiddenError(error)) {
          applyAction({ type: 'LOGOUT_SUCCEEDED' })
          return
        }

        applyAction({
          type: 'LOGOUT_FAILED',
          notice: noticeForError(error),
        })
      }
    },
    [applyAction, isCurrent],
  )

  const performLogout = useCallback(
    async (operation: OperationHandle): Promise<void> => {
      let csrfToken = csrfTokenRef.current

      if (csrfToken === null) {
        try {
          csrfToken = await getCsrf(operation.controller.signal)
        } catch (error) {
          if (!isCurrent(operation)) {
            return
          }

          csrfTokenRef.current = null
          applyAction({
            type: 'LOGOUT_FAILED',
            notice: noticeForCsrfError(error),
          })
          return
        }

        if (!isCurrent(operation)) {
          return
        }

        csrfTokenRef.current = csrfToken
      }

      try {
        await signOut(csrfToken, operation.controller.signal)

        if (!isCurrent(operation)) {
          return
        }

        csrfTokenRef.current = null
        applyAction({ type: 'LOGOUT_SUCCEEDED' })
      } catch (error) {
        if (!isCurrent(operation)) {
          return
        }

        csrfTokenRef.current = null

        if (isForbiddenError(error)) {
          await reconcileLogout(operation)
          return
        }

        applyAction({
          type: 'LOGOUT_FAILED',
          notice: noticeForError(error),
        })
      }
    },
    [applyAction, isCurrent, reconcileLogout],
  )

  const logout = useCallback(async (): Promise<void> => {
    if (!mountedRef.current || mutationInFlightRef.current) {
      return
    }

    const status = stateRef.current.status
    if (
      status !== 'ready' &&
      status !== 'unavailable' &&
      status !== 'locked' &&
      status !== 'logoutFailed'
    ) {
      return
    }

    mutationInFlightRef.current = true
    const operation = beginOperation()

    try {
      applyAction({ type: 'LOGOUT_STARTED' })
      await performLogout(operation)
    } finally {
      if (controllerRef.current === operation.controller) {
        controllerRef.current = null
      }

      if (generationRef.current === operation.generation) {
        mutationInFlightRef.current = false
      }
    }
  }, [applyAction, beginOperation, performLogout])

  const recheck = useCallback(async (): Promise<void> => {
    if (!mountedRef.current || mutationInFlightRef.current) {
      return
    }

    const activeCheck = checkPromiseRef.current
    if (activeCheck !== null) {
      return activeCheck
    }

    const status = stateRef.current.status
    if (
      status !== 'signedOut' &&
      status !== 'ready' &&
      status !== 'unavailable' &&
      status !== 'locked' &&
      status !== 'checkFailed'
    ) {
      return
    }

    await beginTrackedCheck({
      previousAuthenticated: wasAuthenticatedRef.current,
      clearCsrf: true,
    })
  }, [beginTrackedCheck])

  const clearNotice = useCallback((): void => {
    if (mountedRef.current) {
      applyAction({ type: 'NOTICE_CLEARED' })
    }
  }, [applyAction])

  const lockSession = useCallback(
    (expectedEpoch: number): void => {
      if (!mountedRef.current || mutationInFlightRef.current) {
        return
      }

      if (sessionEpochRef.current !== expectedEpoch) {
        return
      }

      const status = stateRef.current.status
      if (status !== 'ready' && status !== 'unavailable') {
        return
      }

      csrfTokenRef.current = null
      applyAction({ type: 'SESSION_LOCKED' })
    },
    [applyAction],
  )

  const { isExpired } = useSessionTimeout(
    state,
    sessionEpoch,
    lockSession,
  )

  const clearOperationController = useCallback(
    (controller: AbortController): void => {
      if (controllerRef.current === controller) {
        controllerRef.current = null
      }
    },
    [],
  )

  const finishRestoration = useCallback((token: number): void => {
    if (restorationTokenRef.current === token) {
      restorationInProgressRef.current = false
    }
  }, [])

  const trackRestoration = useCallback(
    (token: number, promise: Promise<void>): void => {
      void promise.then(
        () => finishRestoration(token),
        () => finishRestoration(token),
      )
    },
    [finishRestoration],
  )

  const handlePageHidePersisted = useCallback((): void => {
    if (!mountedRef.current) {
      return
    }

    concealApplication()
    pageSuspendedRef.current = true
    restorationTokenRef.current += 1
    pendingRestorationTokenRef.current = null
    restorationInProgressRef.current = false
    abortActiveController()
    generationRef.current += 1
    checkPromiseRef.current = null
    csrfTokenRef.current = null
    mutationInFlightRef.current = false
  }, [abortActiveController])

  const handlePageShowNormal = useCallback((): void => {
    pageSuspendedRef.current = false
    pendingRestorationTokenRef.current = null
    restorationInProgressRef.current = false
    revealApplication()
  }, [])

  const handlePageShowPersisted = useCallback((): void => {
    if (!mountedRef.current) {
      return
    }

    concealApplication()

    const wasSuspended = pageSuspendedRef.current
    pageSuspendedRef.current = false

    if (!wasSuspended && restorationInProgressRef.current) {
      pendingRestorationTokenRef.current = restorationTokenRef.current
      setRestorationRevision((revision) => revision + 1)
      return
    }

    const restorationToken = restorationTokenRef.current + 1
    restorationTokenRef.current = restorationToken
    pendingRestorationTokenRef.current = restorationToken
    restorationInProgressRef.current = true
    restorationStartEpochRef.current = sessionEpochRef.current

    abortActiveController()
    generationRef.current += 1
    checkPromiseRef.current = null
    csrfTokenRef.current = null
    mutationInFlightRef.current = false

    setRestorationRevision((revision) => revision + 1)

    const status = stateRef.current.status

    switch (status) {
      case 'ready':
      case 'unavailable': {
        if (isExpired()) {
          restorationInProgressRef.current = false
          lockSession(sessionEpochRef.current)
          return
        }

        const checkPromise = beginTrackedCheck({
          previousAuthenticated: wasAuthenticatedRef.current,
          clearCsrf: true,
        })
        trackRestoration(restorationToken, checkPromise)
        return
      }

      case 'checking':
      case 'signingIn': {
        const checkPromise = beginTrackedCheck({
          previousAuthenticated: wasAuthenticatedRef.current,
          clearCsrf: true,
        })
        trackRestoration(restorationToken, checkPromise)
        return
      }

      case 'signingOut': {
        const operation = beginOperation()
        const reconcilePromise = reconcileLogout(operation)
        void reconcilePromise.then(
          () => clearOperationController(operation.controller),
          () => clearOperationController(operation.controller),
        )
        trackRestoration(restorationToken, reconcilePromise)
        return
      }

      case 'signedOut':
      case 'locked':
      case 'checkFailed':
      case 'logoutFailed': {
        restorationInProgressRef.current = false
        return
      }

      default:
        return assertNever(status)
    }
  }, [
    abortActiveController,
    beginOperation,
    beginTrackedCheck,
    clearOperationController,
    isExpired,
    lockSession,
    reconcileLogout,
    trackRestoration,
  ])

  useEffect(() => {
    mountedRef.current = true
    void beginTrackedCheck({
      previousAuthenticated: false,
      clearCsrf: true,
    })

    return () => {
      mountedRef.current = false
      generationRef.current += 1
      abortActiveController()
      csrfTokenRef.current = null
      mutationInFlightRef.current = false
      checkPromiseRef.current = null
      pageSuspendedRef.current = false
      restorationTokenRef.current += 1
      pendingRestorationTokenRef.current = null
      restorationInProgressRef.current = false
      revealApplication()
    }
  }, [abortActiveController, beginTrackedCheck])

  usePageLifecycle({
    onPageHidePersisted: handlePageHidePersisted,
    onPageShowPersisted: handlePageShowPersisted,
    onPageShowNormal: handlePageShowNormal,
  })

  useLayoutEffect(() => {
    if (!mountedRef.current) {
      return
    }

    const pendingToken = pendingRestorationTokenRef.current
    if (
      pendingToken === null ||
      pendingToken !== restorationTokenRef.current
    ) {
      return
    }

    const status = state.status
    if (
      (status === 'ready' || status === 'unavailable') &&
      sessionEpochRef.current <= restorationStartEpochRef.current
    ) {
      return
    }

    pendingRestorationTokenRef.current = null
    revealApplication()
  }, [state, restorationRevision])

  const contextValue = useMemo<SessionContextValue>(
    () => ({
      state,
      login,
      logout,
      recheck,
      clearNotice,
    }),
    [state, login, logout, recheck, clearNotice],
  )

  return (
    <SessionContext.Provider
      key={restorationRevision}
      value={contextValue}
    >
      {children}
    </SessionContext.Provider>
  )
}
