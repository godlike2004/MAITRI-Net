// REST client for the MAITRI backend. Auth lives in httpOnly cookies (never readable from JS);
// every request sends the CSRF header; a 401 triggers one silent token refresh before giving up.
const HEADERS = { 'X-Requested-With': 'maitri' }
let refreshing = null

const raw = (method, url, body) =>
  fetch(url, {
    method,
    credentials: 'include',
    headers: body ? { ...HEADERS, 'Content-Type': 'application/json' } : HEADERS,
    body: body ? JSON.stringify(body) : undefined,
  })

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status }
}

async function req(method, url, body, retry = true) {
  const res = await raw(method, url, body)
  if (res.status === 401 && retry && !url.startsWith('/api/auth/')) {
    refreshing ||= raw('POST', '/api/auth/refresh').finally(() => { refreshing = null })
    if ((await refreshing).ok) return req(method, url, body, false)
    window.dispatchEvent(new Event('maitri:unauthorized'))
  }
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail || msg } catch { /* not JSON */ }
    if (res.status === 403 && msg === 'password_change_required') window.dispatchEvent(new Event('maitri:password-change'))
    throw new ApiError(msg, res.status)
  }
  return res.json()
}

const get = (u) => req('GET', u)
const post = (u, b) => req('POST', u, b)

export const api = {
  // auth
  login: (email, password) => post('/api/auth/login', { email, password }),
  logout: () => post('/api/auth/logout'),
  me: () => get('/api/auth/me'),
  refresh: () => raw('POST', '/api/auth/refresh'),
  changePassword: (current_password, new_password) => post('/api/auth/change-password', { current_password, new_password }),
  // monitoring
  health: () => get('/api/health'),
  startSession: (mode) => post('/api/session/start', { mode }),
  stopSession: () => post('/api/session/stop'),
  camera: (a) => post(`/api/monitor/camera/${a}`),
  mic: (a) => post(`/api/monitor/mic/${a}`),
  demoScenarios: () => get('/api/demo/scenarios'),
  demoStart: (scenario) => post('/api/demo/start', { scenario }),
  demoStop: () => post('/api/demo/stop'),
  demoScenario: (scenario) => post('/api/demo/scenario', { scenario }),
  chat: (text) => post('/api/chat', { text }),
  quick: (kind) => post(`/api/quick/${kind}`),
  chatHistory: () => get('/api/chat/history'),
  alerts: () => get('/api/alerts'),
  ack: (id) => post(`/api/alerts/${id}/ack`),
  recommendations: () => get('/api/recommendations'),
  history: (session = 'current') => get(`/api/history?session=${session}`),
  summary: (session = 'current') => get(`/api/summary?session=${session}`),
  paperMetrics: () => get('/api/metrics/paper'),
  prototypeMetrics: () => get('/api/metrics/prototype'),
  setBio: (b) => post('/api/bio-adaptive', b),
  // me
  settings: () => get('/api/me/settings'),
  setSettings: (t) => req('PUT', '/api/me/settings', t),
  deleteMyData: (password) => req('DELETE', '/api/me/data', { password }),
  // ground control
  crew: () => get('/api/crew'),
  crewSummary: (id) => get(`/api/crew/${id}/summary`),
  crewHistory: (id) => get(`/api/crew/${id}/history`),
  crewAlerts: (id) => get(`/api/crew/${id}/alerts`),
  crewAck: (id, aid) => post(`/api/crew/${id}/alerts/${aid}/ack`),
  notifications: () => get('/api/ground/notifications'),
  // admin
  users: () => get('/api/admin/users'),
  createUser: (u) => post('/api/admin/users', u),
  patchUser: (id, p) => req('PATCH', `/api/admin/users/${id}`, p),
  resetPassword: (id) => post(`/api/admin/users/${id}/reset-password`),
  unlockUser: (id) => post(`/api/admin/users/${id}/unlock`),
  audit: () => get('/api/admin/audit'),
}

export const reportUrl = (fmt, session = 'all') => `/api/reports/${fmt}?session=${session}`
export const crewReportUrl = (id, fmt) => `/api/crew/${id}/report/${fmt}`
export const EXPORT_URL = '/api/me/export'
