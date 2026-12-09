import { useEffect, useState } from 'react'
import { Lightbulb } from 'lucide-react'
import { Panel } from '../components/ui'
import { api } from '../services/api'

const CAT = {
  'Stress reduction': 'text-cyan-300', Recovery: 'text-blue-300', Motivation: 'text-emerald-300',
  Grounding: 'text-violet-300', Support: 'text-pink-300', Physical: 'text-amber-300', Maintenance: 'text-slate-300',
}

export default function RecommendationFeed({ tel }) {
  const [recs, setRecs] = useState([])
  const load = () => api.recommendations().then(setRecs).catch(() => {})
  useEffect(() => { load() }, [tel?.new_recs?.length, tel?.state]) // eslint-disable-line
  return (
    <Panel title="Recommendation Feed" icon={Lightbulb}>
      <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
        {recs.length === 0 && <p className="text-xs text-slate-500">Suggestions appear here once EPI data is available.</p>}
        {recs.map((r) => (
          <div key={r.id} className="rounded-lg border border-cyan-400/10 bg-black/20 px-3 py-2 text-xs">
            <div className="mb-0.5 flex justify-between">
              <span className={`font-semibold uppercase tracking-wide ${CAT[r.category] || 'text-slate-300'}`}>{r.category}</span>
              <span className="font-mono text-[10px] text-slate-500">{new Date(r.ts * 1000).toLocaleTimeString()}</span>
            </div>
            <p className="text-slate-300">{r.text}</p>
          </div>
        ))}
      </div>
    </Panel>
  )
}
