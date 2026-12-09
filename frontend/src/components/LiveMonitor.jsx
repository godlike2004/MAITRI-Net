import { useEffect, useRef, useState } from 'react'
import { Camera, CameraOff, Mic, MicOff, ScanFace, AudioLines, TriangleAlert } from 'lucide-react'
import { Panel, SourceTag, pct, Note } from '../components/ui'
import { api } from '../services/api'
import { startCamera, stopCamera, startMic, stopMic, closeStreamIfIdle } from '../services/media'

export default function LiveMonitor({ tel }) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const boxRef = useRef(null)
  const [camOn, setCamOn] = useState(false)
  const [micOn, setMicOn] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const demo = tel?.mode === 'demo'

  // draw face box overlay returned by the backend (normalised coords)
  useEffect(() => {
    let raf
    const draw = () => {
      const c = canvasRef.current, v = videoRef.current
      if (c && v) {
        c.width = v.clientWidth; c.height = v.clientHeight
        const ctx = c.getContext('2d')
        ctx.clearRect(0, 0, c.width, c.height)
        const b = boxRef.current
        if (b) {
          // video is mirrored via CSS, so mirror x here as well
          const x = (1 - b[0] - b[2]) * c.width, y = b[1] * c.height, w = b[2] * c.width, h = b[3] * c.height
          ctx.strokeStyle = '#22d3ee'; ctx.lineWidth = 2
          const L = Math.min(w, h) * 0.2
          ctx.beginPath()
          ;[[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]].forEach(([px, py, dx, dy]) => {
            ctx.moveTo(px + dx * L, py); ctx.lineTo(px, py); ctx.lineTo(px, py + dy * L)
          })
          ctx.stroke()
        }
      }
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(raf)
  }, [])

  // backend stopped the live session (e.g. demo started) -> release devices
  useEffect(() => {
    if (tel && tel.mode !== 'live' && (camOn || micOn)) {
      stopCamera(videoRef.current); stopMic(); closeStreamIfIdle(); boxRef.current = null
      setCamOn(false); setMicOn(false)
    }
  }, [tel?.mode]) // eslint-disable-line

  const toggleCam = async () => {
    setErr(''); setBusy(true)
    try {
      if (!camOn) {
        await api.camera('start')
        try { await startCamera(videoRef.current, (r) => { boxRef.current = r.box }) }
        catch (e) { await api.camera('stop').catch(() => {}); throw e }
        setCamOn(true)
      } else {
        stopCamera(videoRef.current); boxRef.current = null
        await api.camera('stop'); closeStreamIfIdle(); setCamOn(false)
      }
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const toggleMic = async () => {
    setErr(''); setBusy(true)
    try {
      if (!micOn) {
        await api.mic('start')
        try { await startMic() } catch (e) { await api.mic('stop').catch(() => {}); throw e }
        setMicOn(true)
      } else {
        stopMic(); await api.mic('stop'); closeStreamIfIdle(); setMicOn(false)
      }
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const f = tel?.face, a = tel?.audio
  return (
    <Panel title="Live Monitoring" icon={ScanFace}
      right={<div className="flex gap-2">
        <button className={`btn ${camOn ? 'btn-on' : ''}`} onClick={toggleCam} disabled={busy || demo}>
          {camOn ? <CameraOff size={14} /> : <Camera size={14} />}{camOn ? 'Stop camera' : 'Start camera'}
        </button>
        <button className={`btn ${micOn ? 'btn-on' : ''}`} onClick={toggleMic} disabled={busy || demo}>
          {micOn ? <MicOff size={14} /> : <Mic size={14} />}{micOn ? 'Stop mic' : 'Start mic'}
        </button>
      </div>}>
      <div className="relative aspect-[4/3] w-full overflow-hidden rounded-lg border border-cyan-400/10 bg-black/60">
        <video ref={videoRef} muted playsInline className="h-full w-full -scale-x-100 object-cover" />
        <canvas ref={canvasRef} className="pointer-events-none absolute inset-0 h-full w-full" />
        {!camOn && (
          <div className="absolute inset-0 grid place-items-center text-center text-sm text-slate-500">
            <div>
              <CameraOff className="mx-auto mb-2" />
              {demo ? 'Demo mode - synthetic inputs, no camera used' : 'Camera off'}
            </div>
          </div>
        )}
        {demo && <span className="tag absolute left-2 top-2 border border-amber-400/40 bg-amber-400/20 text-amber-200">SIMULATED</span>}
      </div>
      {err && <p className="mt-2 flex items-center gap-1.5 text-xs text-red-300"><TriangleAlert size={13} />{err}</p>}

      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
        <div><dt className="text-slate-500">Face detection</dt>
          <dd className={f?.detected ? 'text-emerald-300' : 'text-slate-400'}>{f?.detected ? 'Face detected' : (f?.note || 'No face')}</dd></div>
        <div><dt className="text-slate-500">Detected emotion <SourceTag source={f?.source} /></dt>
          <dd className="text-base font-semibold text-white">{f?.emotion || '--'}</dd></div>
        <div><dt className="text-slate-500">Confidence</dt><dd className="font-mono text-cyan-200">{pct(f?.confidence)}</dd></div>
        <div><dt className="text-slate-500 flex items-center gap-1"><AudioLines size={12} />Audio monitoring</dt>
          <dd className={a?.status === 'speech' ? 'text-emerald-300' : a?.status === 'listening' ? 'text-cyan-300' : 'text-slate-400'}>
            {a?.status === 'off' ? 'Microphone off' : a?.status === 'speech' ? 'Speech analysed' : a?.vad ? 'Voice detected' : 'Listening (silence)'}
          </dd></div>
      </dl>
      {(f?.note && f?.source === 'unavailable' && camOn) && <Note>{f.note}</Note>}
      {(a?.note && a?.source === 'unavailable' && micOn) && <Note>{a.note}</Note>}
    </Panel>
  )
}
