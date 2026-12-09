import { useEffect, useState } from 'react'
import { Bell, ShieldAlert, CheckCheck, Radio, TriangleAlert } from 'lucide-react'
import { Panel } from '../components/ui'
import { api } from '../services/api'

const LEVEL = {
  1: { label: 'SELF-ASSIST', cls: 'border-amber-400/40 bg-amber-400/10 text-amber-200' },
  2: { label: 'CRITICAL', cls: 'border-red-400/50 bg-red-400/15 text-red-200' },
}

export default function AlertPanel({ tel, refreshKey }) {
  const [data, setData] = useState({ alerts: [], ground_log: [], active: {} })
  const load = () => api.alerts().then(setData).catch(() => {})
  useEffect(() => { load() }, [refreshKey, tel?.alert?.level]) // eslint-disable-line
  useEffect(() => { const i = setInterval(load, 8000); return () => clearInterval(i) }, [])

  const level = tel?.alert?.level || 0
  const activeId = tel?.alert?.id
  const active = data.alerts.find((a) => a.id === activeId)
  const ack = async (id) => { await api.ack(id); load() }

  return (
    <Panel title="Alerts" icon={Bell}
      right={<span className={`tag border ${level === 2 ? 'border-red-400/50 text-red-300' : level === 1 ? 'border-amber-400/50 text-amber-300' : 'border-emerald-400/40 text-emerald-300'}`}>
        {level === 2 ? 'CRITICAL' : level === 1 ? 'SELF-ASSIST' : 'NOMINAL'}</span>}>
      {level === 2 && active ? (
        <div className="pulse-red mb-3 rounded-lg border border-red-400/60 bg-red-500/15 p-3">
          <div className="flex items-center gap-2 font-bold text-red-200"><ShieldAlert size={18} />{active.title}</div>
          <p className="mt-1 text-xs text-red-100/90">{active.message}</p>
          <button className="btn btn-danger mt-2" onClick={() => ack(active.id)}><CheckCheck size={14} />Acknowledge</button>
        </div>
      ) : level === 1 ? (
        <div className="mb-3 rounded-lg border border-amber-400/40 bg-amber-400/10 p-3 text-xs text-amber-100">
          <div className="flex items-center gap-2 font-semibold"><TriangleAlert size={15} />Self-assist suggested</div>
          <p className="mt-1">Your indicators suggest mild strain. Try the breathing exercise in the AI Companion panel.</p>
        </div>
      ) : (
        <div className="mb-3 rounded-lg border border-emerald-400/20 bg-emerald-400/5 p-3 text-xs text-emerald-200">No active alerts.</div>
      )}

      <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
        {data.alerts.length === 0 && <p className="text-xs text-slate-500">No alert history yet.</p>}
        {data.alerts.map((a) => (
          <div key={a.id} className={`rounded-md border px-2.5 py-1.5 text-xs ${LEVEL[a.level]?.cls}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold">{LEVEL[a.level]?.label} - {a.title}</span>
              <span className="font-mono text-[10px] opacity-80">{new Date(a.ts * 1000).toLocaleTimeString()}</span>
            </div>
            <div className="mt-0.5 flex items-center justify-between opacity-80">
              <span>EPI {a.epi != null ? a.epi.toFixed(2) : '--'}</span>
              {a.acknowledged ? <span>acknowledged</span> : a.level === 2 ?
                <button className="underline" onClick={() => ack(a.id)}>acknowledge</button> : null}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-3 border-t border-cyan-400/10 pt-2">
        <div className="panel-title mb-1"><Radio size={12} />Ground Control notifications</div>
        {data.ground_log.length === 0 ? <p className="text-xs text-slate-500">No notifications sent.</p> :
          data.ground_log.slice(0, 4).map((g) => (
            <div key={g.id} className="text-[11px] text-slate-400">
              <span className="font-mono text-slate-500">{new Date(g.ts * 1000).toLocaleTimeString()}</span>{' '}
              <span className="uppercase text-cyan-300">{g.channel === 'external' ? 'external' : 'in-app'} {g.status}</span> - {g.detail}
            </div>
          ))}
      </div>
    </Panel>
  )
}
