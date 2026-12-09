import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Orbit, LogIn, ShieldCheck, TriangleAlert, Loader2 } from 'lucide-react'
import { homeFor, useAuth } from '../services/auth'

export default function LoginPage() {
  const { user, login, loading } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  if (!loading && user) return <Navigate to={user.must_change_password ? '/change-password' : homeFor(user)} replace />

  const submit = async (e) => {
    e.preventDefault()
    setErr(''); setBusy(true)
    try {
      const u = await login(email.trim(), password)
      nav(u.must_change_password ? '/change-password' : (loc.state?.from || homeFor(u)), { replace: true })
    } catch (e2) {
      setErr(e2.status === 0 || e2.message === 'Failed to fetch' ? 'Cannot reach the MAITRI server.' : e2.message)
    } finally { setBusy(false) }
  }

  return (
    <main className="grid min-h-full place-items-center p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center">
          <div className="grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-cyan-400/30 to-blue-500/30 ring-1 ring-cyan-300/40">
            <Orbit size={30} className="text-cyan-200" />
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-[0.4em] text-white">MAITRI</h1>
          <p className="mt-1 text-[11px] uppercase tracking-[0.25em] text-cyan-300/70">Crew Well-Being Console</p>
        </div>

        <form onSubmit={submit} className="panel space-y-4 p-6" noValidate>
          <div>
            <label className="label" htmlFor="email">Email</label>
            <input id="email" type="email" autoComplete="username" autoFocus required className="input"
              value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@mission.org" />
          </div>
          <div>
            <label className="label" htmlFor="password">Password</label>
            <input id="password" type="password" autoComplete="current-password" required className="input"
              value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          {err && (
            <p role="alert" className="flex items-start gap-2 rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-xs text-red-200">
              <TriangleAlert size={14} className="mt-0.5 shrink-0" />{err}
            </p>
          )}
          <button className="btn w-full py-2.5 text-sm" disabled={busy || !email || !password}>
            {busy ? <Loader2 size={15} className="animate-spin" /> : <LogIn size={15} />}Sign in
          </button>
          <p className="text-center text-[11px] leading-snug text-slate-500">
            Accounts are created by your administrator. There is no public sign-up.
          </p>
        </form>

        <p className="mt-4 flex items-center justify-center gap-1.5 text-[11px] text-slate-500">
          <ShieldCheck size={12} className="text-emerald-400" />
          Local processing - academic prototype, not a medical device.
        </p>
      </div>
    </main>
  )
}
