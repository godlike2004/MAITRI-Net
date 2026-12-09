import { useCallback, useEffect, useState } from 'react'
import { ClipboardCopy, KeyRound, ListChecks, Lock, Unlock, UserPlus, Users } from 'lucide-react'
import { Panel, Note } from '../components/ui'
import { api } from '../services/api'
import { useAuth } from '../services/auth'

const ROLES = [['astronaut', 'Astronaut'], ['ground_control', 'Ground Control'], ['admin', 'Admin']]

function Secret({ info, onClose }) {
  const [copied, setCopied] = useState(false)
  return (
    <div role="status" className="rounded-lg border border-amber-400/40 bg-amber-400/10 p-3 text-xs text-amber-100">
      <div className="font-semibold">{info.label}</div>
      <div className="mt-1 flex items-center gap-2">
        <code className="select-all rounded bg-black/40 px-2 py-1 font-mono text-sm text-white">{info.password}</code>
        <button className="btn" onClick={() => { navigator.clipboard?.writeText(info.password); setCopied(true) }}>
          <ClipboardCopy size={13} />{copied ? 'Copied' : 'Copy'}</button>
        <button className="btn" onClick={onClose}>Done</button>
      </div>
      <p className="mt-1 opacity-80">Shown only once. The user must set their own password at first sign-in.</p>
    </div>
  )
}

export default function AdminPage() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState([])
  const [audit, setAudit] = useState([])
  const [secret, setSecret] = useState(null)
  const [err, setErr] = useState('')
  const [form, setForm] = useState({ email: '', name: '', role: 'astronaut' })

  const load = useCallback(() => {
    api.users().then(setUsers).catch((e) => setErr(e.message))
    api.audit().then(setAudit).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])

  const run = async (fn) => { setErr(''); try { await fn(); load() } catch (e) { setErr(e.message) } }
  const create = (e) => {
    e.preventDefault()
    run(async () => {
      const r = await api.createUser(form)
      setSecret({ label: `Temporary password for ${r.user.email}`, password: r.temporary_password })
      setForm({ email: '', name: '', role: 'astronaut' })
    })
  }
  const names = Object.fromEntries(users.map((u) => [u.id, u.email]))

  return (
    <div className="space-y-4">
      {err && <div role="alert" className="rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-xs text-red-200">{err}</div>}
      {secret && <Secret info={secret} onClose={() => setSecret(null)} />}

      <Panel title="Create account" icon={UserPlus}>
        <form onSubmit={create} className="grid grid-cols-1 items-end gap-3 md:grid-cols-4">
          <div><label className="label" htmlFor="n">Name</label><input id="n" required className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div><label className="label" htmlFor="e">Email</label><input id="e" type="email" required className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
          <div><label className="label" htmlFor="r">Role</label>
            <select id="r" className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
          <button className="btn py-2.5 text-sm">Create account</button>
        </form>
        <Note>A temporary password is generated and shown once; the user must change it at first sign-in.</Note>
      </Panel>

      <Panel title="Users" icon={Users}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500"><th className="py-1">Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last sign-in</th><th className="text-right">Actions</th></tr></thead>
            <tbody>
              {users.map((u) => {
                const self = u.id === me.id
                return (
                  <tr key={u.id} className="border-t border-cyan-400/10">
                    <td className="py-1.5 text-slate-200">{u.name}{self && <span className="ml-1 text-slate-500">(you)</span>}</td>
                    <td className="font-mono text-slate-400">{u.email}</td>
                    <td>
                      <select aria-label={`Role of ${u.email}`} disabled={self} value={u.role} className="rounded border border-cyan-400/20 bg-space-900 px-1 py-0.5"
                        onChange={(e) => run(() => api.patchUser(u.id, { role: e.target.value }))}>
                        {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                    </td>
                    <td>
                      {!u.is_active ? <span className="tag border border-slate-500/40 text-slate-400">disabled</span>
                        : u.locked ? <span className="tag border border-red-400/40 text-red-300">locked</span>
                        : u.must_change_password ? <span className="tag border border-amber-400/40 text-amber-300">pending password</span>
                        : <span className="tag border border-emerald-400/40 text-emerald-300">active</span>}
                    </td>
                    <td className="text-slate-500">{u.last_login ? new Date(u.last_login * 1000).toLocaleString() : 'never'}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      <button className="btn" disabled={self} onClick={() => run(() => api.patchUser(u.id, { is_active: !u.is_active }))}>
                        {u.is_active ? 'Disable' : 'Enable'}</button>
                      <button className="btn" title="Issue a new temporary password" onClick={() => run(async () => {
                        const r = await api.resetPassword(u.id)
                        setSecret({ label: `New temporary password for ${u.email}`, password: r.temporary_password })
                      })}><KeyRound size={12} />Reset</button>
                      {u.locked && <button className="btn" onClick={() => run(() => api.unlockUser(u.id))}><Unlock size={12} />Unlock</button>}
                    </td>
                  </tr>)
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Audit log" icon={ListChecks}>
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-[11px]">
            <thead><tr className="text-left text-slate-500"><th className="py-1">Time</th><th>Action</th><th>User</th><th>Detail</th><th>IP</th></tr></thead>
            <tbody>
              {audit.map((a) => (
                <tr key={a.id} className="border-t border-cyan-400/10">
                  <td className="py-1 font-mono text-slate-500">{new Date(a.ts * 1000).toLocaleString()}</td>
                  <td className="text-cyan-200">{a.action}</td>
                  <td className="text-slate-400">{names[a.user_id] || a.user_id || '-'}</td>
                  <td className="text-slate-400">{a.detail}</td>
                  <td className="font-mono text-slate-500">{a.ip}</td>
                </tr>))}
            </tbody>
          </table>
          {audit.length === 0 && <p className="text-xs text-slate-500">Nothing logged yet.</p>}
        </div>
      </Panel>
      <p className="flex items-center gap-1.5 text-[11px] text-slate-600"><Lock size={11} />Passwords are stored as argon2id hashes and cannot be viewed.</p>
    </div>
  )
}
