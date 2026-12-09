import { useEffect, useState } from 'react'
import { Download, FileText, FlaskConical, BarChart3 } from 'lucide-react'
import { CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from 'recharts'
import { Panel, Note } from '../components/ui'
import { api, reportUrl } from '../services/api'

const EMO_COLOR = { Happy: '#34d399', Sad: '#60a5fa', Angry: '#f87171', Fear: '#c084fc', Surprise: '#fbbf24', Disgust: '#a3e635', Neutral: '#94a3b8' }
const tip = { background: '#0a1428', border: '1px solid #1e3a5f', fontSize: 12 }
const time = (t) => new Date(t * 1000).toLocaleTimeString()

export default function ReportsPage({ tel }) {
  const [scope, setScope] = useState('all')           // all | current
  const [hist, setHist] = useState([])
  const [sum, setSum] = useState(null)
  const [paper, setPaper] = useState(null)
  const [proto, setProto] = useState(null)
  const [th, setTh] = useState(null)

  const load = () => {
    api.history(scope).then((r) => setHist(r.history)).catch(() => {})
    api.summary(scope).then(setSum).catch(() => {})
  }
  useEffect(() => { load() }, [scope]) // eslint-disable-line
  useEffect(() => { const i = setInterval(load, 5000); return () => clearInterval(i) }, [scope]) // eslint-disable-line
  useEffect(() => {
    api.paperMetrics().then(setPaper); api.prototypeMetrics().then(setProto); api.settings().then(setTh)
  }, [])

  const emo = sum?.emotion_distribution ? Object.entries(sum.emotion_distribution).map(([name, value]) => ({ name, value })) : []

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2">
        <Panel title="Historical EPI" icon={BarChart3}
          right={<div className="flex gap-2">
            <select value={scope} onChange={(e) => setScope(e.target.value)} className="rounded border border-cyan-400/30 bg-space-900 px-2 py-1 text-xs">
              <option value="all">All sessions</option><option value="current">Current session</option>
            </select>
            <a className="btn" href={reportUrl('csv', scope)} download><Download size={13} />CSV</a>
            <a className="btn" href={reportUrl('pdf', scope)} download><FileText size={13} />PDF</a>
          </div>}>
          <div className="h-56">
            <ResponsiveContainer>
              <LineChart data={hist} margin={{ left: -15, right: 8, top: 5 }}>
                <CartesianGrid stroke="#12213d" />
                <XAxis dataKey="ts" tickFormatter={time} tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={50} />
                <YAxis domain={[0, 1]} tick={{ fill: '#64748b', fontSize: 10 }} />
                <Tooltip contentStyle={tip} labelFormatter={time} formatter={(v) => [v?.toFixed(3), 'EPI']} />
                {th && <ReferenceLine y={th.relaxed} stroke="#34d399" strokeDasharray="4 4" />}
                {th && <ReferenceLine y={th.moderate} stroke="#f87171" strokeDasharray="4 4" />}
                <Line type="monotone" dataKey="epi" stroke="#22d3ee" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {hist.length === 0 && <Note>No stored readings yet. Start monitoring or demo mode.</Note>}
        </Panel>

        <Panel title="Heart-rate trend (estimated)" icon={BarChart3}>
          <div className="h-44">
            <ResponsiveContainer>
              <LineChart data={hist} margin={{ left: -15, right: 8, top: 5 }}>
                <CartesianGrid stroke="#12213d" />
                <XAxis dataKey="ts" tickFormatter={time} tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={50} />
                <YAxis domain={[40, 140]} tick={{ fill: '#64748b', fontSize: 10 }} />
                <Tooltip contentStyle={tip} labelFormatter={time} formatter={(v) => [`${Math.round(v)} BPM`, 'HR']} />
                <Line type="monotone" dataKey="hr" stroke="#f472b6" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Research Paper Reference Results" icon={FlaskConical}>
          <p className="mb-2 text-xs text-amber-300/90">{paper?.note}</p>
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500"><th className="py-1">Metric</th><th>Paper (reference)</th><th>This prototype (measured)</th></tr></thead>
            <tbody>
              {paper?.metrics.map((m) => (
                <tr key={m.name} className="border-t border-cyan-400/10">
                  <td className="py-1.5 text-slate-300">{m.name}</td>
                  <td className="font-mono text-cyan-200">{m.value}</td>
                  <td className="text-slate-500">{proto?.evaluated ? 'see below' : 'Not yet evaluated'}</td>
                </tr>))}
            </tbody>
          </table>
          <div className="mt-3 rounded-lg border border-cyan-400/10 bg-black/20 p-2 text-xs">
            <div className="mb-1 font-semibold text-cyan-300">Prototype Evaluation Metrics</div>
            {proto?.evaluated ? proto.results.map((r, i) => (
              <pre key={i} className="overflow-x-auto text-[11px] text-slate-300">{JSON.stringify(r, null, 2)}</pre>
            )) : <p className="text-slate-500">{proto?.note}</p>}
          </div>
        </Panel>
      </div>

      <div className="space-y-4">
        <Panel title="Session Summary" icon={FileText}>
          {!sum || !sum.samples ? <p className="text-xs text-slate-500">No data recorded for this scope yet.</p> : (
            <dl className="space-y-1.5 text-xs">
              {[['Samples', sum.samples], ['Duration', `${Math.round(sum.duration_s)} s`], ['EPI mean', sum.epi_mean],
                ['EPI min / max', `${sum.epi_min} / ${sum.epi_max}`], ['Mean HR', sum.hr_mean ? `${sum.hr_mean} BPM` : 'n/a'],
                ['Mean HRV', sum.hrv_mean ? `${sum.hrv_mean} ms` : 'n/a'], ['Alerts (critical)', `${sum.alerts} (${sum.critical_alerts})`],
                ['Relaxed', `${Math.round(sum.time_in_state.relaxed * 100)}%`], ['Moderate', `${Math.round(sum.time_in_state.moderate * 100)}%`],
                ['Stress', `${Math.round(sum.time_in_state.stress * 100)}%`],
                ['Data sources', Object.values(sum.sources).flat().filter((v, i, a) => a.indexOf(v) === i).join(', ')]].map(([k, v]) => (
                <div key={k} className="flex justify-between border-b border-cyan-400/5 pb-1"><dt className="text-slate-500">{k}</dt><dd className="font-mono text-slate-200">{v}</dd></div>))}
            </dl>)}
        </Panel>

        <Panel title="Emotion distribution" icon={BarChart3}>
          <div className="h-52">
            {emo.length === 0 ? <p className="text-xs text-slate-500">No emotion data yet.</p> : (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={emo} dataKey="value" nameKey="name" innerRadius={40} outerRadius={70} paddingAngle={2} isAnimationActive={false}>
                    {emo.map((e) => <Cell key={e.name} fill={EMO_COLOR[e.name]} />)}
                  </Pie>
                  <Tooltip contentStyle={tip} formatter={(v) => `${Math.round(v * 100)}%`} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                </PieChart>
              </ResponsiveContainer>)}
          </div>
        </Panel>

      </div>
    </div>
  )
}
