import { stateColor } from '../components/ui'

// Large circular gauge, scale 0..1, 270-degree sweep with three coloured bands
// (stress < moderate threshold <= moderate < relaxed threshold < relaxed).
export default function EPIGauge({ epi, state, thresholds }) {
  const th = thresholds || { relaxed: 0.7, moderate: 0.4 }
  const R = 78, C = 100, START = 135, SWEEP = 270
  const pt = (v, r = R) => {
    const a = ((START + SWEEP * v) * Math.PI) / 180
    return [C + r * Math.cos(a), C + r * Math.sin(a)]
  }
  const arc = (v0, v1, r = R) => {
    const [x0, y0] = pt(v0, r), [x1, y1] = pt(v1, r)
    return `M ${x0} ${y0} A ${r} ${r} 0 ${(v1 - v0) * SWEEP > 180 ? 1 : 0} 1 ${x1} ${y1}`
  }
  const v = epi == null ? 0 : Math.max(0, Math.min(1, epi))
  const [nx, ny] = pt(v, R - 14)
  const col = stateColor(state)
  const label = { relaxed: 'RELAXED', moderate: 'MODERATE CONCERN', stress: 'STRESS MITIGATION' }[state] || 'NO DATA'

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 200 175" className="w-full max-w-[300px]">
        <path d={arc(0, 1)} stroke="#12213d" strokeWidth="14" fill="none" strokeLinecap="round" />
        <path d={arc(0, th.moderate)} stroke="#f87171" strokeWidth="14" fill="none" opacity="0.35" />
        <path d={arc(th.moderate, th.relaxed)} stroke="#fbbf24" strokeWidth="14" fill="none" opacity="0.35" />
        <path d={arc(th.relaxed, 1)} stroke="#34d399" strokeWidth="14" fill="none" opacity="0.35" />
        {epi != null && v > 0.005 && (
          <path d={arc(0, v)} stroke={col} strokeWidth="14" fill="none" strokeLinecap="round"
            style={{ filter: `drop-shadow(0 0 6px ${col})`, transition: 'all 0.6s ease' }} />
        )}
        {epi != null && <circle cx={nx} cy={ny} r="5" fill="#fff" stroke={col} strokeWidth="2" style={{ transition: 'all 0.6s ease' }} />}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const [x, y] = pt(t, R + 14)
          return <text key={t} x={x} y={y} fontSize="8" fill="#64748b" textAnchor="middle" dominantBaseline="middle">{t}</text>
        })}
        <text x="100" y="95" textAnchor="middle" fontSize="38" fontWeight="700" fill="#fff" className="font-mono">
          {epi == null ? '--' : epi.toFixed(2)}
        </text>
        <text x="100" y="116" textAnchor="middle" fontSize="7.5" letterSpacing="1" fill={col}>{label}</text>
        <text x="100" y="140" textAnchor="middle" fontSize="6" fill="#64748b">EMOTIONAL-PHYSIOLOGICAL INDEX</text>
      </svg>
      <div className="mt-1 flex gap-3 text-[10px] text-slate-400">
        <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-emerald-400" />&gt; {th.relaxed} relaxed</span>
        <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400" />{th.moderate}-{th.relaxed} moderate</span>
        <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-red-400" />&lt; {th.moderate} stress</span>
      </div>
    </div>
  )
}
