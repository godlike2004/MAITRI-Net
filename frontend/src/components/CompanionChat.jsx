import { useEffect, useRef, useState } from 'react'
import { Bot, Send, Wind, Hand, Activity, Rocket, X } from 'lucide-react'
import { Panel, Note } from '../components/ui'
import { api } from '../services/api'

const QUICK = [
  { id: 'breathing', label: 'Start Breathing Exercise', icon: Wind },
  { id: 'grounding', label: 'Grounding Exercise', icon: Hand },
  { id: 'status', label: 'How Am I Doing?', icon: Activity },
  { id: 'motivation', label: 'Mission Motivation', icon: Rocket },
]

/** Guided breathing overlay: animated circle following the phases from the backend script. */
function BreathingGuide({ script, onClose }) {
  const [step, setStep] = useState(0)
  const [cycle, setCycle] = useState(1)
  const [left, setLeft] = useState(script.steps[0].seconds)

  useEffect(() => {
    const id = setInterval(() => {
      setLeft((l) => {
        if (l > 1) return l - 1
        setStep((s) => {
          const ns = (s + 1) % script.steps.length
          if (ns === 0) setCycle((c) => c + 1)
          setLeft(script.steps[ns].seconds)
          return ns
        })
        return 0
      })
    }, 1000)
    return () => clearInterval(id)
  }, [script])

  useEffect(() => { if (cycle > script.cycles) onClose() }, [cycle]) // eslint-disable-line
  const s = script.steps[step]
  const scale = s.phase === 'Inhale' ? 1 : s.phase === 'Hold' ? 1 : 0.6
  return (
    <div className="absolute inset-0 z-10 grid place-items-center rounded-xl bg-space-900/95 backdrop-blur">
      <button className="btn absolute right-3 top-3" onClick={onClose}><X size={13} />End</button>
      <div className="text-center">
        <div className="mx-auto grid h-36 w-36 place-items-center rounded-full border border-cyan-300/40 bg-cyan-400/10"
          style={{ transform: `scale(${scale})`, transition: `transform ${s.seconds}s ease-in-out`, boxShadow: '0 0 40px rgba(34,211,238,0.35)' }}>
          <span className="font-mono text-4xl text-white">{left}</span>
        </div>
        <div className="mt-5 text-xl font-semibold tracking-widest text-cyan-200">{s.phase.toUpperCase()}</div>
        <p className="mt-1 text-sm text-slate-400">{s.text}</p>
        <p className="mt-3 text-xs text-slate-500">Round {Math.min(cycle, script.cycles)} of {script.cycles}</p>
      </div>
    </div>
  )
}

export default function CompanionChat({ tel }) {
  const [msgs, setMsgs] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [breath, setBreath] = useState(null)
  const endRef = useRef(null)

  useEffect(() => {
    api.chatHistory().then((h) => setMsgs(h.map((m) => ({ role: m.role, text: m.text, engine: m.engine })))).catch(() => {})
  }, [])
  // scroll only the chat box (scrollIntoView would scroll the whole page)
  useEffect(() => { const el = endRef.current; if (el) el.scrollTop = el.scrollHeight }, [msgs, busy])

  const handle = (r) => {
    setMsgs((m) => [...m, { role: 'user', text: r.user }, { role: 'assistant', text: r.reply, engine: r.engine, latency: r.latency_s }])
    if (r.breathing) setBreath(r.breathing)
  }
  const send = async () => {
    const t = text.trim()
    if (!t || busy) return
    setText(''); setBusy(true)
    try { handle(await api.chat(t)) }
    catch (e) { setMsgs((m) => [...m, { role: 'system', text: `Error: ${e.message}` }]) }
    finally { setBusy(false) }
  }
  const quick = async (id) => {
    if (busy) return
    setBusy(true)
    try { handle(await api.quick(id)) }
    catch (e) { setMsgs((m) => [...m, { role: 'system', text: `Error: ${e.message}` }]) }
    finally { setBusy(false) }
  }

  return (
    <Panel title="AI Companion" icon={Bot} className="relative h-full"
      right={<span className="text-[10px] text-slate-500">{tel?.mode === 'idle' ? 'no session' : 'context-aware'}</span>}>
      {breath && <BreathingGuide script={breath} onClose={() => setBreath(null)} />}
      <div className="flex h-full flex-col">
        <div className="mb-2 grid grid-cols-2 gap-1.5">
          {QUICK.map(({ id, label, icon: Icon }) => (
            <button key={id} className="btn justify-start" onClick={() => quick(id)} disabled={busy}><Icon size={13} />{label}</button>
          ))}
        </div>
        <div ref={endRef} className="min-h-[180px] flex-1 space-y-2 overflow-y-auto rounded-lg bg-black/20 p-2 text-sm">
          {msgs.length === 0 && <p className="p-2 text-xs text-slate-500">Hello, I'm MAITRI. Tell me how you're feeling, or use a quick action above.</p>}
          {msgs.map((m, i) => (
            <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[88%] whitespace-pre-line rounded-lg px-3 py-2 ${
                m.role === 'user' ? 'bg-blue-500/20 text-blue-50' : m.role === 'system' ? 'bg-red-500/10 text-red-200' : 'bg-cyan-400/10 text-slate-100'}`}>
                {m.text}
                {m.engine && <div className="mt-1 text-[9px] uppercase tracking-wider text-slate-500">{m.engine}{m.latency != null ? ` - ${m.latency}s` : ''}</div>}
              </div>
            </div>
          ))}
          {busy && <div className="text-xs text-cyan-300/70">MAITRI is thinking...</div>}
        </div>
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); send() }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message..."
            className="flex-1 rounded-lg border border-cyan-400/20 bg-space-900 px-3 py-1.5 text-sm text-white outline-none placeholder:text-slate-600 focus:border-cyan-400/60" />
          <button className="btn" type="submit" disabled={busy || !text.trim()}><Send size={14} /></button>
        </form>
        <Note>Supportive, CBT-inspired guidance only - not clinical treatment.</Note>
      </div>
    </Panel>
  )
}
