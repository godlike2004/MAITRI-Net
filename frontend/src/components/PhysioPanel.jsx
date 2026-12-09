import { HeartPulse } from 'lucide-react'
import { Line, LineChart, ResponsiveContainer, YAxis, Tooltip, XAxis } from 'recharts'
import { Panel, SourceTag, fmt, Note } from '../components/ui'

export default function PhysioPanel({ tel, series }) {
  const p = tel?.physio
  const q = p?.quality ?? 0
  const qLabel = q >= 0.6 ? 'Good' : q >= 0.35 ? 'Fair' : q > 0 ? 'Poor' : 'No signal'
  const qColor = q >= 0.6 ? '#34d399' : q >= 0.35 ? '#fbbf24' : '#f87171'
  const data = series.slice(-90).map((s) => ({ t: s.t, hr: s.hr }))

  return (
    <Panel title="Physiological (rPPG)" icon={HeartPulse} right={<SourceTag source={p?.source} />}>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <div className="text-[11px] text-slate-500">Heart rate</div>
          <div className="font-mono text-3xl font-bold text-white">{fmt(p?.hr)}<span className="ml-1 text-xs text-slate-500">BPM</span></div>
        </div>
        <div>
          <div className="text-[11px] text-slate-500">HRV (RMSSD)</div>
          <div className="font-mono text-3xl font-bold text-white">{fmt(p?.hrv)}<span className="ml-1 text-xs text-slate-500">ms</span></div>
        </div>
        <div>
          <div className="text-[11px] text-slate-500">Resp. rate</div>
          <div className="font-mono text-3xl font-bold text-white">{fmt(p?.resp)}<span className="ml-1 text-xs text-slate-500">/min</span></div>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2 text-xs">
        <span className="text-slate-500">Signal quality</span>
        <div className="h-1.5 flex-1 overflow-hidden rounded bg-space-600">
          <div className="h-full rounded transition-all" style={{ width: `${Math.round(q * 100)}%`, background: qColor }} />
        </div>
        <span style={{ color: qColor }}>{qLabel}</span>
      </div>

      <div className="mt-2 h-24">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 4, right: 4, left: -22, bottom: 0 }}>
            <XAxis dataKey="t" hide />
            <YAxis domain={[40, 140]} tick={{ fill: '#64748b', fontSize: 10 }} />
            <Tooltip contentStyle={{ background: '#0a1428', border: '1px solid #1e3a5f', fontSize: 12 }}
              labelFormatter={(t) => new Date(t).toLocaleTimeString()} formatter={(v) => [`${Math.round(v)} BPM`, 'HR']} />
            <Line type="monotone" dataKey="hr" stroke="#f472b6" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {p?.reason && <Note>{p.reason}</Note>}
      <Note>Camera-based estimates only (POS rPPG, training-free). HRV is shown only when signal quality allows. Not a medical measurement.</Note>
    </Panel>
  )
}
