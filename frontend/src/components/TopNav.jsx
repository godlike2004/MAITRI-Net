import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Orbit, Wifi, WifiOff, User, Clock, ShieldCheck, LogOut } from 'lucide-react'
import { useAuth } from '../services/auth'

const ROLE = { astronaut: 'Astronaut', ground_control: 'Ground Control', admin: 'Admin' }

export default function TopNav({ tel, health, connected }) {
  const { user, logout } = useAuth()
  const [now, setNow] = useState(new Date())
  useEffect(() => { const i = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(i) }, [])

  const mode = tel?.mode || 'idle'
  const mission = !connected ? 'SERVER LINK DOWN'
    : mode === 'demo' ? 'DEMO MODE - SIMULATED'
    : mode === 'live' ? 'MONITORING ACTIVE' : 'STANDBY'
  const color = !connected ? '#f87171' : mode === 'demo' ? '#fbbf24' : mode === 'live' ? '#34d399' : '#94a3b8'
  const online = health?.internet
  const alertLevel = tel?.alert?.level || 0

  return (
    <header className="panel flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
      <div className="flex items-center gap-3">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-gradient-to-br from-cyan-400/30 to-blue-500/30 ring-1 ring-cyan-300/40">
          <Orbit size={20} className="text-cyan-200" />
        </div>
        <div>
          <div className="text-lg font-bold tracking-[0.3em] text-white">MAITRI</div>
          <div className="-mt-1 text-[10px] uppercase tracking-[0.2em] text-cyan-300/70">AURA Dashboard</div>
        </div>
      </div>

      <div className="flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold tracking-wider"
        style={{ borderColor: color + '55', color, background: color + '15' }}>
        <span className={`h-2 w-2 rounded-full ${alertLevel === 2 ? 'pulse-red' : ''}`} style={{ background: color }} />
        MISSION STATUS: {mission}
      </div>

      <div className="flex flex-wrap items-center gap-4 text-xs">
        <span className="flex items-center gap-1.5 text-emerald-300" title="All processing is local. Internet is never required.">
          <ShieldCheck size={14} /> LOCAL PROCESSING
        </span>
        <span className={`flex items-center gap-1.5 ${online ? 'text-sky-300' : 'text-amber-300'}`} title="Informational: MAITRI works fully offline">
          {online ? <Wifi size={14} /> : <WifiOff size={14} />}{online ? 'ONLINE (not required)' : 'OFFLINE MODE'}
        </span>
        <Link to="/profile" className="flex items-center gap-1.5 text-slate-200 hover:text-white" title="Profile & settings">
          <User size={14} />{user?.name} <span className="tag border border-cyan-400/30 text-cyan-300">{ROLE[user?.role] || user?.role}</span>
        </Link>
        <span className="flex items-center gap-1.5 font-mono text-slate-300">
          <Clock size={14} />{now.toLocaleDateString()} {now.toLocaleTimeString()}
        </span>
        <button className="btn" onClick={logout}><LogOut size={13} />Sign out</button>
      </div>
    </header>
  )
}
