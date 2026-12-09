import { Info } from 'lucide-react'

export const STATE_COLOR = { relaxed: '#34d399', moderate: '#fbbf24', stress: '#f87171' }
export const stateColor = (s) => STATE_COLOR[s] || '#64748b'

const SRC_STYLE = {
  real: 'bg-emerald-400/15 text-emerald-300 border border-emerald-400/30',
  estimated: 'bg-cyan-400/15 text-cyan-300 border border-cyan-400/30',
  simulated: 'bg-amber-400/15 text-amber-300 border border-amber-400/30',
  unavailable: 'bg-slate-500/15 text-slate-400 border border-slate-500/30',
}

/** Distinguishes real / estimated / simulated / unavailable readings everywhere. */
export function SourceTag({ source }) {
  const s = source || 'unavailable'
  return <span className={`tag ${SRC_STYLE[s] || SRC_STYLE.unavailable}`}>{s}</span>
}

export function Panel({ title, icon: Icon, right, children, className = '' }) {
  return (
    <section className={`panel flex flex-col p-4 ${className}`}>
      <header className="mb-3 flex items-center justify-between">
        <h2 className="panel-title">{Icon && <Icon size={14} />}{title}</h2>
        {right}
      </header>
      <div className="min-h-0 flex-1">{children}</div>
    </section>
  )
}

export function Note({ children }) {
  return (
    <p className="mt-2 flex items-start gap-1.5 text-[11px] leading-snug text-slate-500">
      <Info size={12} className="mt-0.5 shrink-0" />{children}
    </p>
  )
}

export const pct = (v) => (v == null ? '--' : `${Math.round(v * 100)}%`)
export const fmt = (v, d = 0) => (v == null ? '--' : Number(v).toFixed(d))
