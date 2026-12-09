import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, CheckCheck, Download, FileText, Radio, ShieldAlert, Users, X } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Panel, Note } from '../components/ui'
import { api, crewReportUrl } from '../services/api'
import { useCrewFeed } from '../services/ws'

const STATE = {
  relaxed: 'border-emerald-400/40 text-emerald-300',
  moderate: 'border-amber-400/40 text-amber-300',
  stress: 'border-red-400/50 text-red-300',
}
const tip = { background: '#0a1428', border: '1px solid #1e3a5f', fontSize: 12 }
const time = (t) => new Date(t * 1000).toLocaleTimeString()
const ago = (ts) => {
  const s = Math.max(0, Date.now() / 1000 - ts)
  return s < 90 ? `${Math.round(s)} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : new Date(ts * 1000).toLocaleString()
}

function CrewCard({ c, live, selected, onSelect }) {
  const mode = live?.mode || c.mode
  const epi = live?.epi ?? c.last?.epi
  const state = live?.state
  const lvl = live?.alert_level ?? c.alert_level
  return (
    <button onClick={onSelect}
      className={`panel w-full p-3 text-left transition hover:border-cyan-400/40 ${selected ? 'border-cyan-400/60' : ''} ${lvl === 2 ? 'pulse-red' : ''}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-white">{c.name}</span>
        <span className={`tag border ${mode === 'idle' ? 'border-slate-500/40 text-slate-400' : mode === 'demo' ? 'border-amber-400/40 text-amber-300' : 'border-emerald-400/40 text-emerald-300'}`}>
          {mode === 'demo' ? 'DEMO' : mode === 'idle' ? 'NOT MONITORING' : 'LIVE'}</span>
      </div>
      <div className="mt-2 flex items-end justify-between">
        <div>
          <div className="text-[10px] uppercase text-slate-500">EPI</div>
          <div className="font-mono text-2xl text-white">{epi != null ? epi.toFixed(2) : '--'}</div>
        </div>
        <div className="text-right text-[11px] text-slate-400">
          {state && <span className={`tag border ${STATE[state] || ''}`}>{state}</span>}
          <div className="mt-1">HR {(live?.hr ?? c.last?.hr) != null ? `${Math.round(live?.hr ?? c.last.hr)} BPM` : 'n/a'}</div>
          {mode === 'idle' && c.last && <div className="text-slate-500">last data {ago(c.last.ts)}</div>}
          {!c.last && mode === 'idle' && <div className="text-slate-500">no data yet</div>}
        </div>
      </div>
      {c.pending_critical > 0 && (
        <div className="mt-2 flex items-center gap-1.5 rounded border border-red-400/40 bg-red-400/10 px-2 py-1 text-[11px] text-red-200">
          <ShieldAlert size={12} />{c.pending_critical} unacknowledged critical alert{c.pending_critical > 1 ? 's' : ''}
        </div>)}
    </button>
  )
}

function Detail({ crew, onChange }) {
  const [sum, setSum] = useState(null)
  const [hist, setHist] = useState([])
  const [alerts, setAlerts] = useState([])
  const load = useCallback(() => {
    api.crewSummary(crew.id).then(setSum).catch(() => {})
    api.crewHistory(crew.id).then((r) => setHist(r.history)).catch(() => {})
    api.crewAlerts(crew.id).then(setAlerts).catch(() => {})
  }, [crew.id])
  useEffect(() => { load(); const i = setInterval(load, 8000); return () => clearInterval(i) }, [load])
  const ack = async (id) => { await api.crewAck(crew.id, id); load(); onChange() }

  return (
    <Panel title={`${crew.name} - detail`} icon={Activity}
      right={<div className="flex gap-2">
        <a className="btn" href={crewReportUrl(crew.id, 'csv')} download><Download size={13} />CSV</a>
        <a className="btn" href={crewReportUrl(crew.id, 'pdf')} download><FileText size={13} />PDF</a></div>}>
      <div className="h-48">
        <ResponsiveContainer>
          <LineChart data={hist} margin={{ left: -15, right: 8, top: 5 }}>
            <CartesianGrid stroke="#12213d" />
            <XAxis dataKey="ts" tickFormatter={time} tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={50} />
            <YAxis domain={[0, 1]} tick={{ fill: '#64748b', fontSize: 10 }} />
            <Tooltip contentStyle={tip} labelFormatter={time} formatter={(v) => [v?.toFixed(3), 'EPI']} />
            <Line type="monotone" dataKey="epi" stroke="#22d3ee" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {hist.length === 0 && <Note>No stored readings for this crew member yet.</Note>}
      {sum?.samples > 0 && (
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">
          {[['Samples', sum.samples], ['EPI mean', sum.epi_mean], ['Mean HR', sum.hr_mean ? `${sum.hr_mean} BPM` : 'n/a'],
            ['Critical alerts', sum.critical_alerts]].map(([k, v]) => (
            <div key={k}><dt className="text-slate-500">{k}</dt><dd className="font-mono text-slate-200">{v}</dd></div>))}
        </dl>)}
      <div className="mt-3 max-h-56 space-y-1.5 overflow-y-auto pr-1">
        {alerts.length === 0 && <p className="text-xs text-slate-500">No alerts.</p>}
        {alerts.map((a) => (
          <div key={a.id} className={`rounded-md border px-2.5 py-1.5 text-xs ${a.level === 2 ? 'border-red-400/50 bg-red-400/10 text-red-200' : 'border-amber-400/40 bg-amber-400/10 text-amber-200'}`}>
            <div className="flex justify-between gap-2"><span className="font-semibold">{a.level === 2 ? 'CRITICAL' : 'SELF-ASSIST'} - {a.title}</span>
              <span className="font-mono text-[10px] opacity-80">{new Date(a.ts * 1000).toLocaleString()}</span></div>
            <div className="mt-0.5 flex items-center justify-between opacity-80">
              <span>EPI {a.epi != null ? a.epi.toFixed(2) : '--'}</span>
              {a.acknowledged ? <span>acknowledged</span> : a.level === 2 &&
                <button className="flex items-center gap-1 underline" onClick={() => ack(a.id)}><CheckCheck size={12} />acknowledge</button>}
            </div>
          </div>))}
      </div>
    </Panel>
  )
}

export default function GroundControlPage() {
  const [crew, setCrew] = useState([])
  const [live, setLive] = useState({})
  const [sel, setSel] = useState(null)
  const [notes, setNotes] = useState([])
  const [toasts, setToasts] = useState([])
  const toastId = useRef(0)

  const load = useCallback(() => {
    api.crew().then(setCrew).catch(() => {})
    api.notifications().then(setNotes).catch(() => {})
  }, [])
  useEffect(() => { load(); const i = setInterval(load, 10000); return () => clearInterval(i) }, [load])

  const connected = useCrewFeed(useCallback((m) => {
    if (m.type !== 'crew') return
    setLive((l) => ({ ...l, [m.id]: m }))
    if (m.new_critical?.length) {
      const id = ++toastId.current
      setToasts((t) => [...t, { id, text: `CRITICAL: ${m.name} - ${m.new_critical[0].title}${m.mode === 'demo' ? ' (DEMO, synthetic)' : ''}` }])
      setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 15000)
      load()
    }
  }, [load]))

  const selected = crew.find((c) => c.id === sel)
  return (
    <div className="space-y-4">
      <div className="fixed right-4 top-4 z-50 space-y-2">
        {toasts.map((t) => (
          <div key={t.id} role="alert" className="pulse-red flex max-w-sm items-start gap-2 rounded-lg border border-red-400/60 bg-red-950/90 px-3 py-2 text-xs text-red-100">
            <ShieldAlert size={14} className="mt-0.5 shrink-0" /><span className="flex-1">{t.text}</span>
            <button aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}><X size={12} /></button>
          </div>))}
      </div>

      <Panel title="Crew status" icon={Users} right={<span className={`tag border ${connected ? 'border-emerald-400/40 text-emerald-300' : 'border-red-400/40 text-red-300'}`}>
        {connected ? 'live feed connected' : 'feed reconnecting'}</span>}>
        {crew.length === 0 ? <p className="text-xs text-slate-500">No astronaut accounts yet. An administrator can create them.</p> : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {crew.map((c) => <CrewCard key={c.id} c={c} live={live[c.id]} selected={sel === c.id} onSelect={() => setSel(c.id)} />)}
          </div>)}
        <Note>Ground Control sees derived indicators, alerts and reports only. Raw video/audio is never stored or transmitted here, and chat content is not shared.</Note>
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {selected ? <Detail crew={selected} onChange={load} /> : (
            <Panel title="Crew detail" icon={Activity}><p className="text-xs text-slate-500">Select a crew member above.</p></Panel>)}
        </div>
        <Panel title="Notifications" icon={Radio}>
          <div className="max-h-96 space-y-1.5 overflow-y-auto pr-1">
            {notes.length === 0 && <p className="text-xs text-slate-500">No notifications.</p>}
            {notes.map((n) => (
              <div key={n.id} className="rounded-md border border-cyan-400/10 px-2.5 py-1.5 text-[11px]">
                <div className="flex justify-between gap-2"><span className="font-semibold text-slate-200">{n.crew_name}</span>
                  <span className="font-mono text-slate-500">{ago(n.ts)}</span></div>
                <div className="text-slate-400">{n.detail}</div>
              </div>))}
          </div>
        </Panel>
      </div>
    </div>
  )
}
