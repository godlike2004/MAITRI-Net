import { Gauge, Cpu } from 'lucide-react'
import EPIGauge from '../charts/EPIGauge'
import AlertPanel from '../components/AlertPanel'
import BioAdaptivePanel from '../components/BioAdaptivePanel'
import CompanionChat from '../components/CompanionChat'
import EmotionPanel from '../components/EmotionPanel'
import LiveMonitor from '../components/LiveMonitor'
import PhysioPanel from '../components/PhysioPanel'
import RecommendationFeed from '../components/RecommendationFeed'
import { Panel, Note } from '../components/ui'

function EPIMonitor({ tel }) {
  const f = tel?.fusion
  const names = { face: 'T1 face', audio: 'T2 voice', physio: 'T3 physio' }
  return (
    <Panel title="EPI Monitor" icon={Gauge}>
      <EPIGauge epi={tel?.epi} state={tel?.state} thresholds={tel?.thresholds} />
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[11px]">
        {['face', 'audio', 'physio'].map((k, i) => {
          const used = f?.used?.includes(k)
          return (
            <div key={k} className={`rounded-lg border px-1 py-1.5 ${used ? 'border-cyan-400/30 bg-cyan-400/5' : 'border-slate-600/30 opacity-60'}`}>
              <div className="text-slate-500">{names[k]}</div>
              <div className="font-mono text-white">{f?.t?.[i] != null ? f.t[i].toFixed(2) : 'n/a'}</div>
              <div className="text-[10px] text-cyan-300">{used ? `w ${(f.weights[k] * 100).toFixed(0)}%` : 'masked'}</div>
            </div>)
        })}
      </div>
      <Note>EPI = sigmoid(Wf[T1,T2,T3]); 1 = relaxed, 0 = high stress. {f?.method || ''}. Thresholds are demo values, not medically validated.</Note>
    </Panel>
  )
}

function ModelStatus({ tel }) {
  const m = tel?.models
  if (!m) return null
  const rows = [['Face detector', m.detector], ['Facial emotion', m.face], ['Speech emotion', m.speech], ['Physiology', m.physio], ['Fusion (GDM)', m.fusion]]
  return (
    <Panel title="Model status" icon={Cpu}>
      <ul className="space-y-1 text-[11px]">
        {rows.map(([k, v]) => (
          <li key={k} className="flex items-start justify-between gap-2">
            <span className="text-slate-400">{k}</span>
            <span className={`text-right ${v?.available ? 'text-emerald-300' : v?.available === false ? 'text-red-300' : 'text-amber-300'}`}>
              {v?.available ? 'ready' : v?.available === false ? (v.error || 'unavailable') : (v?.error || 'loading')}
            </span>
          </li>))}
      </ul>
      <Note>Encoders are third-party pretrained models, not trained by this project. No accuracy is claimed here.</Note>
    </Panel>
  )
}

export default function Dashboard({ tel, series }) {
  return (
    // Three independent stacked columns (no row-height coupling); collapses to one column on small screens.
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2 xl:grid-cols-3">
      <div className="flex flex-col gap-4">
        <LiveMonitor tel={tel} />
        <PhysioPanel tel={tel} series={series} />
        <RecommendationFeed tel={tel} />
      </div>
      <div className="flex flex-col gap-4">
        <EmotionPanel tel={tel} series={series} />
        <div className="h-[460px]"><CompanionChat tel={tel} /></div>
      </div>
      <div className="flex flex-col gap-4 lg:col-span-2 xl:col-span-1">
        <EPIMonitor tel={tel} />
        <AlertPanel tel={tel} refreshKey={tel?.new_alerts?.length} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <BioAdaptivePanel tel={tel} />
          <ModelStatus tel={tel} />
        </div>
      </div>
    </div>
  )
}
