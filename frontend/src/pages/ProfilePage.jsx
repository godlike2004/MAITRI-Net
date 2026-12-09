import { useEffect, useState } from 'react'
import { Download, KeyRound, Settings2, Trash2, UserRound } from 'lucide-react'
import { Panel, Note } from '../components/ui'
import { api, EXPORT_URL } from '../services/api'
import { useAuth } from '../services/auth'

const Msg = ({ m }) => m && <p role="status" className={`text-xs ${m.err ? 'text-red-300' : 'text-emerald-300'}`}>{m.text}</p>

export default function ProfilePage() {
  const { user, changePassword } = useAuth()
  const [pw, setPw] = useState({ cur: '', next: '', again: '' })
  const [pwMsg, setPwMsg] = useState(null)
  const [th, setTh] = useState(null)
  const [thMsg, setThMsg] = useState(null)
  const [delPw, setDelPw] = useState('')
  const [delMsg, setDelMsg] = useState(null)
  const astronaut = user.role !== 'ground_control'

  useEffect(() => { if (astronaut) api.settings().then(setTh).catch(() => {}) }, [astronaut])

  const savePw = async (e) => {
    e.preventDefault()
    if (pw.next !== pw.again) return setPwMsg({ err: true, text: 'The new passwords do not match.' })
    try { await changePassword(pw.cur, pw.next); setPw({ cur: '', next: '', again: '' }); setPwMsg({ text: 'Password changed.' }) }
    catch (e2) { setPwMsg({ err: true, text: e2.message }) }
  }
  const saveTh = async () => {
    try { setTh(await api.setSettings({ relaxed: +th.relaxed, moderate: +th.moderate, critical: +th.critical })); setThMsg({ text: 'Thresholds updated.' }) }
    catch (e) { setThMsg({ err: true, text: e.message }) }
  }
  const del = async (e) => {
    e.preventDefault()
    if (!window.confirm('Permanently delete all your readings, alerts, chat and recommendations? This cannot be undone.')) return
    try { await api.deleteMyData(delPw); setDelPw(''); setDelMsg({ text: 'Your monitoring data has been deleted.' }) }
    catch (e2) { setDelMsg({ err: true, text: e2.message }) }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Panel title="Account" icon={UserRound}>
        <dl className="space-y-1.5 text-xs">
          {[['Name', user.name], ['Email', user.email], ['Role', user.role.replace('_', ' ')],
            ['Last sign-in', user.last_login ? new Date(user.last_login * 1000).toLocaleString() : 'n/a']].map(([k, v]) => (
            <div key={k} className="flex justify-between border-b border-cyan-400/5 pb-1"><dt className="text-slate-500">{k}</dt><dd className="text-slate-200">{v}</dd></div>))}
        </dl>
      </Panel>

      <Panel title="Change password" icon={KeyRound}>
        <form onSubmit={savePw} className="space-y-3">
          <div><label className="label" htmlFor="pc">Current password</label><input id="pc" type="password" autoComplete="current-password" className="input" value={pw.cur} onChange={(e) => setPw({ ...pw, cur: e.target.value })} /></div>
          <div><label className="label" htmlFor="pn">New password (min. 10 characters)</label><input id="pn" type="password" autoComplete="new-password" className="input" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /></div>
          <div><label className="label" htmlFor="pa">Repeat new password</label><input id="pa" type="password" autoComplete="new-password" className="input" value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} /></div>
          <button className="btn" disabled={!pw.cur || !pw.next}>Change password</button>
          <Msg m={pwMsg} />
        </form>
      </Panel>

      {astronaut && th && (
        <Panel title="My alert thresholds" icon={Settings2}>
          <div className="space-y-2 text-xs">
            {[['relaxed', 'Relaxed above'], ['moderate', 'Stress below'], ['critical', 'Critical below']].map(([k, label]) => (
              <label key={k} className="flex items-center justify-between gap-2"><span className="text-slate-400">{label}</span>
                <input type="number" step="0.05" min="0.05" max="0.95" value={th[k]} onChange={(e) => setTh({ ...th, [k]: e.target.value })}
                  className="w-24 rounded border border-cyan-400/20 bg-space-900 px-2 py-1 text-right font-mono" /></label>))}
            <button className="btn w-full" onClick={saveTh}>Apply thresholds</button>
            <Msg m={thMsg} />
            <Note>{th.note} These apply to your account only.</Note>
          </div>
        </Panel>)}

      {astronaut && (
        <Panel title="My data" icon={Download}>
          <div className="space-y-3 text-xs">
            <p className="text-slate-400">Download everything stored about you (readings, alerts, chat, recommendations) as JSON. Raw video and audio are never stored.</p>
            <a className="btn" href={EXPORT_URL} download><Download size={13} />Export my data</a>
            <form onSubmit={del} className="space-y-2 border-t border-cyan-400/10 pt-3">
              <p className="text-slate-400">Delete all my monitoring data. Your account stays; you confirm with your password.</p>
              <input type="password" aria-label="Password to confirm deletion" placeholder="Password" autoComplete="current-password" className="input" value={delPw} onChange={(e) => setDelPw(e.target.value)} />
              <button className="btn btn-danger" disabled={!delPw}><Trash2 size={13} />Delete my data</button>
              <Msg m={delMsg} />
            </form>
          </div>
        </Panel>)}
    </div>
  )
}
