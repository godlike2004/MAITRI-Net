import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { KeyRound, LogOut, TriangleAlert } from 'lucide-react'
import { homeFor, useAuth } from '../services/auth'

export default function ChangePasswordPage() {
  const { user, loading, changePassword, logout } = useAuth()
  const nav = useNavigate()
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  if (loading) return null
  if (!user) return <Navigate to="/login" replace />
  if (!user.must_change_password) return <Navigate to={homeFor(user)} replace />

  const submit = async (e) => {
    e.preventDefault()
    if (next !== again) return setErr('The new passwords do not match.')
    setErr(''); setBusy(true)
    try { const u = await changePassword(cur, next); nav(homeFor(u), { replace: true }) }
    catch (e2) { setErr(e2.message) } finally { setBusy(false) }
  }

  return (
    <main className="grid min-h-full place-items-center p-4">
      <form onSubmit={submit} className="panel w-full max-w-sm space-y-4 p-6">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-white"><KeyRound size={18} className="text-cyan-300" />Set a new password</h1>
          <p className="mt-1 text-xs text-slate-400">Hello {user.name}. Your administrator issued a temporary password; choose your own to continue.</p>
        </div>
        <div><label className="label" htmlFor="cur">Temporary password</label>
          <input id="cur" type="password" autoComplete="current-password" required className="input" value={cur} onChange={(e) => setCur(e.target.value)} /></div>
        <div><label className="label" htmlFor="new">New password (min. 10 characters)</label>
          <input id="new" type="password" autoComplete="new-password" required minLength={10} className="input" value={next} onChange={(e) => setNext(e.target.value)} /></div>
        <div><label className="label" htmlFor="again">Repeat new password</label>
          <input id="again" type="password" autoComplete="new-password" required className="input" value={again} onChange={(e) => setAgain(e.target.value)} /></div>
        {err && <p role="alert" className="flex items-start gap-2 rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-xs text-red-200"><TriangleAlert size={14} className="mt-0.5 shrink-0" />{err}</p>}
        <button className="btn w-full py-2.5 text-sm" disabled={busy || !cur || !next || !again}>Change password</button>
        <button type="button" className="btn w-full" onClick={logout}><LogOut size={14} />Sign out</button>
      </form>
    </main>
  )
}
