import { Smile } from 'lucide-react'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Panel, SourceTag, pct, Note } from '../components/ui'

const EMO = ['Happy', 'Sad', 'Angry', 'Fear', 'Surprise', 'Disgust', 'Neutral']
const EMO_COLOR = { Happy: '#34d399', Sad: '#60a5fa', Angry: '#f87171', Fear: '#c084fc', Surprise: '#fbbf24', Disgust: '#a3e635', Neutral: '#94a3b8' }

export default function EmotionPanel({ tel, series }) {
  const f = tel?.face, a = tel?.audio
  const data = EMO.map((e) => ({ name: e, p: f?.probs?.[e] ?? 0 }))
  const stress = a?.stress
  const sColor = stress == null ? '#475569' : stress > 0.66 ? '#f87171' : stress > 0.4 ? '#fbbf24' : '#34d399'
  // emotion history strip: last 60 samples
  const hist = series.filter((s) => s.emotion).slice(-60)

  return (
    <Panel title="Emotion Indicators" icon={Smile} right={<SourceTag source={f?.source} />}>
      <div className="mb-2 flex items-baseline justify-between">
        <span className="text-[11px] text-slate-500">Dominant facial emotion</span>
        <span className="text-xl font-bold text-white">{f?.emotion || '--'}
          <span className="ml-2 font-mono text-xs text-cyan-300">{pct(f?.confidence)}</span></span>
      </div>
      <div className="h-36">
        <ResponsiveContainer>
          <BarChart data={data} layout="vertical" margin={{ left: 0, right: 8, top: 0, bottom: 0 }}>
            <XAxis type="number" domain={[0, 1]} hide />
            <YAxis type="category" dataKey="name" width={58} interval={0} tick={{ fill: '#94a3b8', fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: 'rgba(34,211,238,0.06)' }} contentStyle={{ background: '#0a1428', border: '1px solid #1e3a5f', fontSize: 12 }}
              formatter={(v) => [pct(v), 'probability']} />
            <Bar dataKey="p" radius={3} isAnimationActive={false}>
              {data.map((d) => <Cell key={d.name} fill={EMO_COLOR[d.name]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3">
        <div className="mb-1 flex items-center justify-between text-xs">
          <span className="text-slate-500">Vocal stress level <SourceTag source={a?.source} /></span>
          <span className="font-mono" style={{ color: sColor }}>{stress == null ? '--' : stress.toFixed(2)}</span>
        </div>
        <div className="h-2 overflow-hidden rounded bg-space-600">
          <div className="h-full rounded transition-all" style={{ width: `${(stress ?? 0) * 100}%`, background: sColor }} />
        </div>
      </div>

      <div className="mt-3">
        <div className="mb-1 text-[11px] text-slate-500">Emotion history (last {hist.length}s)</div>
        <div className="flex h-4 gap-px overflow-hidden rounded">
          {hist.length === 0 && <div className="h-full w-full bg-space-600" />}
          {hist.map((h, i) => <div key={i} className="h-full flex-1" title={`${new Date(h.t).toLocaleTimeString()} ${h.emotion}`}
            style={{ background: EMO_COLOR[h.emotion] }} />)}
        </div>
      </div>
      <Note>Expression and voice are only estimates of emotion. Facial: HSEmotion (AffectNet, pretrained). Vocal stress: heuristic mapping of a pretrained wav2vec2 model.</Note>
    </Panel>
  )
}
