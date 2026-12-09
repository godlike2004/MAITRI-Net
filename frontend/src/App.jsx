import { useEffect, useState } from 'react'
import { Navigate, NavLink, Outlet, Route, Routes, useLocation, useOutletContext } from 'react-router-dom'
import { FlaskConical, LayoutDashboard, FileBarChart, Play, Square, Radio, UserCog } from 'lucide-react'
import TopNav from './components/TopNav'
import Dashboard from './dashboard/Dashboard'
import ReportsPage from './pages/ReportsPage'
import LoginPage from './pages/LoginPage'
import ChangePasswordPage from './pages/ChangePasswordPage'
import GroundControlPage from './pages/GroundControlPage'
import AdminPage from './pages/AdminPage'
import ProfilePage from './pages/ProfilePage'
import { api } from './services/api'
import { homeFor, useAuth } from './services/auth'
import { useTelemetry } from './services/ws'

/** Gate: must be signed in (and have replaced a temporary password); optional role list. */
function Protected({ roles }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <div className="grid h-full place-items-center text-sm text-slate-500">Loading...</div>
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  if (user.must_change_password) return <Navigate to="/change-password" replace />
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user)} replace />
  return <Layout />
}

function Layout() {
  const { user } = useAuth()
  const monitors = user.role !== 'ground_control'            // astronauts (and admins testing) have their own telemetry
  const { tel, connected, series, setSeries } = useTelemetry(monitors)
  const [health, setHealth] = useState(null)
  useEffect(() => {
    const load = () => api.health().then(setHealth).catch(() => setHealth(null))
    load(); const i = setInterval(load, 15000); return () => clearInterval(i)
  }, [])

  const links = [
    monitors && ['/monitor', 'Mission Monitor', LayoutDashboard],
    monitors && ['/reports', 'Data & Reports', FileBarChart],
    user.role !== 'astronaut' && ['/ground-control', 'Ground Control', Radio],
    user.role === 'admin' && ['/admin', 'Administration', UserCog],
  ].filter(Boolean)

  return (
    <div className="mx-auto flex min-h-full max-w-[1700px] flex-col gap-4 p-4">
      <TopNav tel={monitors ? tel : null} health={health} connected={monitors ? connected : true} />
      <nav className="flex flex-wrap gap-2">
        {links.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} className={({ isActive }) => `btn ${isActive ? 'btn-on' : ''}`}><Icon size={14} />{label}</NavLink>))}
      </nav>
      <Outlet context={{ tel, series, setSeries, connected }} />
      <footer className="pb-2 text-center text-[11px] text-slate-600">
        MAITRI-Net academic prototype - estimates only; not a medical device or clinical service.
      </footer>
    </div>
  )
}

function MonitorPage() {
  const { tel, series, setSeries, connected } = useOutletContext()
  const [scenarios, setScenarios] = useState({})
  const [scenario, setScenario] = useState('calm_stress_recovery')
  const [err, setErr] = useState('')
  useEffect(() => { api.demoScenarios().then(setScenarios).catch(() => {}) }, [])

  const demo = tel?.mode === 'demo'
  const startDemo = async () => { setErr(''); try { setSeries([]); await api.demoStart(scenario) } catch (e) { setErr(e.message) } }
  const stopDemo = async () => { setErr(''); try { await api.demoStop() } catch (e) { setErr(e.message) } }
  const changeScenario = async (s) => {
    setScenario(s)
    if (demo) { try { await api.demoScenario(s) } catch (e) { setErr(e.message) } }
  }
  return (
    <>
      <div className="flex flex-wrap items-center justify-end gap-2 text-xs">
        <FlaskConical size={14} className="text-amber-300" />
        <span className="text-slate-400">Demonstration mode (synthetic data):</span>
        <select value={scenario} onChange={(e) => changeScenario(e.target.value)}
          className="max-w-[260px] rounded border border-cyan-400/30 bg-space-900 px-2 py-1.5">
          {Object.entries(scenarios).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {demo ? <button className="btn btn-danger" onClick={stopDemo}><Square size={13} />Stop demo</button>
          : <button className="btn" onClick={startDemo} disabled={!connected}><Play size={13} />Start demo</button>}
      </div>
      {err && <div className="rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-xs text-red-200">{err}</div>}
      {!connected && <div className="rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-xs text-red-200">
        Live connection to the MAITRI server lost - reconnecting...</div>}
      <Dashboard tel={tel} series={series} />
    </>
  )
}

function ReportsRoute() { return <ReportsPage tel={useOutletContext().tel} /> }

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/change-password" element={<ChangePasswordPage />} />
      <Route element={<Protected />}>
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route element={<Protected roles={['astronaut', 'admin']} />}>
        <Route path="/monitor" element={<MonitorPage />} />
        <Route path="/reports" element={<ReportsRoute />} />
      </Route>
      <Route element={<Protected roles={['ground_control', 'admin']} />}>
        <Route path="/ground-control" element={<GroundControlPage />} />
      </Route>
      <Route element={<Protected roles={['admin']} />}>
        <Route path="/admin" element={<AdminPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/monitor" replace />} />
    </Routes>
  )
}
