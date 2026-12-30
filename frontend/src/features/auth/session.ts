import { createContext, useContext } from 'react'
import type {
  LoginCredentials,
  UserProfile,
  WorkspaceRole,
} from '../../api/auth'

export type WorkspaceProfile = UserProfile & {
  effective_role: WorkspaceRole
}

export type UnavailableProfile = UserProfile & {
  effective_role: null
}

export type SessionNotice =
  | 'invalidCredentials'
  | 'invalidInput'
  | 'csrfFailed'
  | 'sessionExpired'
  | 'networkError'
  | 'serverError'
  | 'protocolError'

export type SessionState =
  | {
      status: 'checking'
    }
  | {
      status: 'signedOut'
      notice: SessionNotice | null
      failureId: number
    }
  | {
      status: 'signingIn'
      failureId: number
    }
  | {
      status: 'ready'
      user: WorkspaceProfile
    }
  | {
      status: 'unavailable'
      user: UnavailableProfile
    }
  | {
      status: 'locked'
    }
  | {
      status: 'checkFailed'
      notice: SessionNotice
    }
  | {
      status: 'signingOut'
    }
  | {
      status: 'logoutFailed'
      notice: SessionNotice
    }

export const initialSessionState: SessionState = {
  status: 'checking',
}

export type SessionAction =
  | {
      type: 'CHECK_STARTED'
    }
  | {
      type: 'CHECK_SUCCEEDED'
      user: UserProfile
    }
  | {
      type: 'CHECK_ANONYMOUS'
    }
  | {
      type: 'CHECK_FAILED'
      notice: SessionNotice
    }
  | {
      type: 'LOGIN_STARTED'
    }
  | {
      type: 'LOGIN_SUCCEEDED'
      user: UserProfile
    }
  | {
      type: 'LOGIN_FAILED'
      notice: SessionNotice
    }
  | {
      type: 'LOGOUT_STARTED'
    }
  | {
      type: 'LOGOUT_SUCCEEDED'
    }
  | {
      type: 'LOGOUT_FAILED'
      notice: SessionNotice
    }
  | {
      type: 'SESSION_EXPIRED'
    }
  | {
      type: 'SESSION_LOCKED'
    }
  | {
      type: 'NOTICE_CLEARED'
    }

export interface SessionContextValue {
  state: SessionState
  login: (credentials: LoginCredentials) => Promise<void>
  logout: () => Promise<void>
  recheck: () => Promise<void>
  clearNotice: () => void
}

export const SessionContext = createContext<SessionContextValue | undefined>(
  undefined,
)

function toAuthenticatedState(user: UserProfile): SessionState {
  if (user.effective_role === null) {
    return {
      status: 'unavailable',
      user: {
        ...user,
        effective_role: null,
      },
    }
  }

  return {
    status: 'ready',
    user: {
      ...user,
      effective_role: user.effective_role,
    },
  }
}

function assertNever(value: never): never {
  throw new Error(`Unexpected session value: ${String(value)}`)
}

export function sessionReducer(
  state: SessionState,
  action: SessionAction,
): SessionState {
  switch (action.type) {
    case 'CHECK_STARTED':
      switch (state.status) {
        case 'checking':
        case 'signedOut':
        case 'ready':
        case 'unavailable':
        case 'locked':
        case 'checkFailed':
        case 'signingIn':
          return { status: 'checking' }
        case 'signingOut':
        case 'logoutFailed':
          return state
        default:
          return assertNever(state)
      }

    case 'CHECK_SUCCEEDED':
      return state.status === 'checking'
        ? toAuthenticatedState(action.user)
        : state

    case 'CHECK_ANONYMOUS':
      return state.status === 'checking'
        ? {
            status: 'signedOut',
            notice: null,
            failureId: 0,
          }
        : state

    case 'CHECK_FAILED':
      return state.status === 'checking'
        ? {
            status: 'checkFailed',
            notice: action.notice,
          }
        : state

    case 'LOGIN_STARTED':
      return state.status === 'signedOut'
        ? {
            status: 'signingIn',
            failureId: state.failureId,
          }
        : state

    case 'LOGIN_SUCCEEDED':
      return state.status === 'signingIn'
        ? toAuthenticatedState(action.user)
        : state

    case 'LOGIN_FAILED':
      return state.status === 'signingIn'
        ? {
            status: 'signedOut',
            notice: action.notice,
            failureId: state.failureId + 1,
          }
        : state

    case 'LOGOUT_STARTED':
      switch (state.status) {
        case 'ready':
        case 'unavailable':
        case 'locked':
        case 'logoutFailed':
          return { status: 'signingOut' }
        case 'checking':
        case 'signedOut':
        case 'signingIn':
        case 'signingOut':
        case 'checkFailed':
          return state
        default:
          return assertNever(state)
      }

    case 'LOGOUT_SUCCEEDED':
      return state.status === 'signingOut'
        ? {
            status: 'signedOut',
            notice: null,
            failureId: 0,
          }
        : state

    case 'LOGOUT_FAILED':
      return state.status === 'signingOut'
        ? {
            status: 'logoutFailed',
            notice: action.notice,
          }
        : state

    case 'SESSION_EXPIRED':
      switch (state.status) {
        case 'checking':
        case 'ready':
        case 'unavailable':
        case 'locked':
        case 'checkFailed':
          return {
            status: 'signedOut',
            notice: 'sessionExpired',
            failureId: 0,
          }
        case 'signedOut':
        case 'signingIn':
        case 'signingOut':
        case 'logoutFailed':
          return state
        default:
          return assertNever(state)
      }

    case 'SESSION_LOCKED':
      switch (state.status) {
        case 'ready':
        case 'unavailable':
          return { status: 'locked' }
        case 'checking':
        case 'signedOut':
        case 'signingIn':
        case 'checkFailed':
        case 'signingOut':
        case 'logoutFailed':
        case 'locked':
          return state
        default:
          return assertNever(state)
      }

    case 'NOTICE_CLEARED':
      if (state.status !== 'signedOut' || state.notice === null) {
        return state
      }

      return {
        ...state,
        notice: null,
      }

    default:
      return assertNever(action)
  }
}

export function useSession(): SessionContextValue {
  const context = useContext(SessionContext)

  if (context === undefined) {
    throw new Error('useSession must be used within a SessionProvider.')
  }

  return context
}
