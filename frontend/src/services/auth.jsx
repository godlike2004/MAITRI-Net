import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from './api'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

export const homeFor = (user) => (user?.role === 'ground_control' ? '/ground-control' : '/monitor')

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  // restore the session on load: /me, or a silent refresh if only the refresh cookie is still valid
  useEffect(() => {
    let off = false
    ;(async () => {
      try { setUser((await api.me()).user) }
      catch {
        try { if ((await api.refresh()).ok) setUser((await api.me()).user) } catch { /* signed out */ }
      } finally { if (!off) setLoading(false) }
    })()
    return () => { off = true }
  }, [])

  useEffect(() => {
    const out = () => setUser(null)
    const must = () => setUser((u) => (u ? { ...u, must_change_password: true } : u))
    window.addEventListener('maitri:unauthorized', out)
    window.addEventListener('maitri:password-change', must)
    return () => { window.removeEventListener('maitri:unauthorized', out); window.removeEventListener('maitri:password-change', must) }
  }, [])

  const login = useCallback(async (email, password) => { const r = await api.login(email, password); setUser(r.user); return r.user }, [])
  const logout = useCallback(async () => { try { await api.logout() } finally { setUser(null) } }, [])
  const changePassword = useCallback(async (cur, next) => { const r = await api.changePassword(cur, next); setUser(r.user); return r.user }, [])

  const value = useMemo(() => ({ user, loading, login, logout, changePassword }), [user, loading, login, logout, changePassword])
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>
}
