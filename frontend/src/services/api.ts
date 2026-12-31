/**
 * API Service Layer
 * Single source of truth for all backend requests.
 * Axios instance with auto-injected auth token + refresh logic.
 */
import axios, { AxiosInstance, InternalAxiosRequestConfig, AxiosResponse } from 'axios'
import type {
  AuditFilters, AuditPage, DocumentAccess, DocumentPermission, Group, GroupMember, Member, Organization, Role, SystemStatus,
} from '../types'

const BASE_URL = import.meta.env.VITE_API_URL || '/api/v1'
const HEALTH_URL = (() => {
  if (BASE_URL.startsWith('/')) return '/health'
  const url = new URL(BASE_URL)
  url.pathname = '/health'
  url.search = ''
  url.hash = ''
  return url.toString()
})()

const sleep = (milliseconds: number, signal?: AbortSignal) => new Promise<void>((resolve, reject) => {
  const handleAbort = () => {
    window.clearTimeout(timeoutId)
    reject(new DOMException('Request aborted', 'AbortError'))
  }
  const timeoutId = window.setTimeout(() => {
    signal?.removeEventListener('abort', handleAbort)
    resolve()
  }, milliseconds)
  signal?.addEventListener('abort', handleAbort, { once: true })
})

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) return fallback
  if (!error.response) return 'Could not reach the server. Please try again.'

  const detail = error.response.data?.detail
  if (error.response.status === 429) {
    if (typeof detail === 'string' && /^(Document limit|Daily question limit|AI service)/.test(detail)) return detail
    const retryAfter = Number(error.response.headers['retry-after'])
    if (Number.isFinite(retryAfter) && retryAfter > 0) return `Too many requests. Try again in ${Math.ceil(retryAfter)} seconds.`
    return 'Too many requests. Please try again later.'
  }

  if (
    error.response.status === 403
    && typeof detail === 'string'
    && /demo|read.?only/i.test(detail)
  ) {
    return 'This action requires a personal workspace.'
  }
  if (typeof detail === 'string') return detail
  return fallback
}

export async function prewarmApi(): Promise<void> {
  try {
    await axios.get(HEALTH_URL, { timeout: 5000 })
  } catch {
    // Prewarming is intentionally silent; the demo route owns recovery UI.
  }
}

export async function waitForApi(timeoutMs = 60_000, signal?: AbortSignal): Promise<void> {
  const deadline = Date.now() + timeoutMs
  let lastError: unknown = new Error('API unavailable')

  while (Date.now() < deadline) {
    if (signal?.aborted) throw new DOMException('Request aborted', 'AbortError')
    try {
      // Giving up early on a starting server only makes it start again for the next try.
      await axios.get(HEALTH_URL, { timeout: Math.min(20_000, Math.max(1, deadline - Date.now())), signal })
      return
    } catch (error: unknown) {
      lastError = error
      const remaining = deadline - Date.now()
      if (remaining <= 0) break
      await sleep(Math.min(2000, remaining), signal)
    }
  }

  throw lastError
}

// ─── Axios instance ───────────────────────────────────────────────────────────
const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

// A login stays the same through token rotation. Never replay a pending
// upload or question into another browser session.
type SessionRequest = InternalAxiosRequestConfig & { loginId?: string | null }
const loginId = () => localStorage.getItem('login_id')

api.interceptors.request.use((config: SessionRequest) => {
  if (config.loginId !== undefined && config.loginId !== loginId()) throw new axios.CanceledError()
  config.loginId = loginId()
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

const refreshes = new Map<string, Promise<AxiosResponse<{ access_token: string; refresh_token: string }>>>()

// Auto-refresh on 401
api.interceptors.response.use(
  (res: AxiosResponse) => {
    if ((res.config as SessionRequest).loginId !== loginId()) throw new axios.CanceledError()
    return res
  },
  async (error) => {
    const original = error.config
    if (original && original.loginId !== loginId()) throw new axios.CanceledError()
    if (error.response?.status === 401 && original && !original._retry && !/^\/auth\/(login|register|refresh|demo)$/.test(original.url ?? '')) {
      original._retry = true
      const currentAccess = localStorage.getItem('access_token')
      if (currentAccess && original.headers.Authorization !== `Bearer ${currentAccess}`) {
        // A concurrent request already rotated this login's tokens.
        return api(original)
      }
      const refresh = localStorage.getItem('refresh_token')
      if (refresh) {
        try {
          let pending = refreshes.get(refresh)
          if (!pending) {
            pending = axios.post(`${BASE_URL}/auth/refresh`, { refresh_token: refresh }, { timeout: 30000 })
              .finally(() => refreshes.delete(refresh))
            refreshes.set(refresh, pending)
          }
          const { data } = await pending
          const current = localStorage.getItem('refresh_token')
          // A logout or account switch while waiting must win over a late response.
          if (original.loginId !== loginId() || (current !== refresh && current !== data.refresh_token)) return Promise.reject(error)
          localStorage.setItem('access_token', data.access_token)
          localStorage.setItem('refresh_token', data.refresh_token)
          original.headers.Authorization = `Bearer ${data.access_token}`
          return api(original)
        } catch (failure) {
          if (localStorage.getItem('refresh_token') !== refresh ||
              !axios.isAxiosError(failure) || failure.response?.status !== 401) return Promise.reject(error)
          // A returning demo visitor has no password to sign in with: reopen the demo instead.
          const wasDemo = (localStorage.getItem('auth-storage') ?? '').includes('"is_demo":true')
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
          localStorage.removeItem('auth-storage')
          localStorage.removeItem('login_id')
          window.location.href = wasDemo ? '/demo' : '/login?ended'
        }
      }
    }
    return Promise.reject(error)
  }
)

// ─── Auth ─────────────────────────────────────────────────────────────────────
export const authApi = {
  logout: (token: string) => axios.post(`${BASE_URL}/auth/logout`, { refresh_token: token }),
  register: (email: string, password: string, fullName?: string) =>
    api.post('/auth/register', { email, password, full_name: fullName }),

  login: (email: string, password: string) =>
    api.post('/auth/login', { email, password }),

  loginDemo: (signal?: AbortSignal) => api.post('/auth/demo', undefined, { signal }),

  // Verify a new login before publishing either token to the shared store.
  me: (access: string, signal?: AbortSignal) => axios.get(`${BASE_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${access}` }, timeout: 30000, signal,
  }),
}

// ─── Documents ────────────────────────────────────────────────────────────────
export const documentsApi = {
  /** Without an organization the document is personal. */
  upload: (file: File, organizationId?: string, onProgress?: (pct: number) => void) => {
    const fd = new FormData()
    fd.append('file', file)
    if (organizationId) fd.append('organization_id', organizationId)
    return api.post('/documents/upload', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (e) => {
        if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100))
      },
    })
  },

  list: (page = 1, pageSize = 20) =>
    api.get('/documents/', { params: { page, page_size: pageSize } }),

  get: (id: string) => api.get(`/documents/${id}`),

  retry: (id: string) => api.post(`/documents/${id}/retry`),

  getAnalysis: (id: string) => api.get(`/documents/${id}/analysis`),

  /** The original bytes. Fetched with the bearer header, so no token ends up in a URL. */
  file: (id: string) => api.get<Blob>(`/documents/${id}/file`, { responseType: 'blob', timeout: 120000 }),

  delete: (id: string) => api.delete(`/documents/${id}`),

  access: (id: string) => api.get<DocumentAccess>(`/documents/${id}/permissions`),

  grant: (id: string, granteeType: 'user' | 'group', granteeId: string, permissions: DocumentPermission[]) =>
    api.post(`/documents/${id}/permissions`, { grantee_type: granteeType, grantee_id: granteeId, permissions }),

  revoke: (id: string, grantId: string) => api.delete(`/documents/${id}/permissions/${grantId}`),
}

// ─── Query / RAG ──────────────────────────────────────────────────────────────
export const queryApi = {
  ask: (documentId: string, question: string, maxTokens = 800, history: { question: string; answer: string }[] = []) =>
    api.post('/query/', { document_id: documentId, question, max_tokens: maxTokens, history }, { timeout: 120000 }),

  askMulti: (documentIds: string[], question: string, maxTokens = 1000) =>
    api.post('/query/multi', { document_ids: documentIds, question, max_tokens: maxTokens }, { timeout: 120000 }),

  history: (documentId?: string, page = 1) =>
    api.get('/query/history', { params: { document_id: documentId, page } }),
}

// ─── Analytics ────────────────────────────────────────────────────────────────
export const analyticsApi = {
  myStats: () => api.get('/analytics/me'),
  adminStats: () => api.get('/analytics/admin'),
}

// ─── System ───────────────────────────────────────────────────────────────────
export const systemApi = {
  status: () => api.get<SystemStatus>('/system/status'),
}

// ─── Organizations (private mode) ─────────────────────────────────────────────
export const organizationsApi = {
  list: () => api.get<Organization[]>('/organizations'),
  create: (name: string) => api.post<Organization>('/organizations', { name }),

  members: (org: string) => api.get<Member[]>(`/organizations/${org}/members`),
  addMember: (org: string, email: string, role: Role) => api.post(`/organizations/${org}/members`, { email, role }),
  setRole: (org: string, user: string, role: Role) => api.patch(`/organizations/${org}/members/${user}`, { role }),
  removeMember: (org: string, user: string) => api.delete(`/organizations/${org}/members/${user}`),

  groups: (org: string) => api.get<Group[]>(`/organizations/${org}/groups`),
  createGroup: (org: string, name: string) => api.post<Group>(`/organizations/${org}/groups`, { name }),
  deleteGroup: (org: string, group: string) => api.delete(`/organizations/${org}/groups/${group}`),
  groupMembers: (org: string, group: string) => api.get<GroupMember[]>(`/organizations/${org}/groups/${group}/members`),
  addGroupMember: (org: string, group: string, user: string) =>
    api.post(`/organizations/${org}/groups/${group}/members`, { user_id: user }),
  removeGroupMember: (org: string, group: string, user: string) =>
    api.delete(`/organizations/${org}/groups/${group}/members/${user}`),

  audit: (org: string, filters: AuditFilters, cursor?: string, limit = 50) =>
    api.get<AuditPage>(`/organizations/${org}/audit-events`, { params: { ...filters, cursor, limit } }),
  auditCsv: (org: string, filters: AuditFilters) =>
    api.get<Blob>(`/organizations/${org}/audit-events.csv`, { params: filters, responseType: 'blob', timeout: 120000 }),
}

// ─── Evaluation (private mode) ────────────────────────────────────────────────
export const evaluationApi = {
  latest: () => api.get<unknown>('/evaluations/latest'),
}

export default api
