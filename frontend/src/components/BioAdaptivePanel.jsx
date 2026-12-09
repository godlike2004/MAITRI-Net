import { useEffect, useRef, useState } from 'react'
import { Lamp, Volume2, VolumeX } from 'lucide-react'
import { Panel } from '../components/ui'
import { api } from '../services/api'

/** SIMULATED bio-adaptive control: previews lighting + a slow breathing-paced tone (WebAudio).
 *  No physical hardware is controlled. */
export default function BioAdaptivePanel({ tel }) {
  const bio = tel?.bio
  const [brightness, setBrightness] = useState(60)
  const [sound, setSound] = useState(false)
  const ctxRef = useRef(null)
  const nodes = useRef(null)

  useEffect(() => { if (bio?.brightness != null) setBrightness(bio.brightness) }, [bio?.brightness])

  const stopTone = () => {
    if (nodes.current) { try { nodes.current.osc.stop() } catch { /* already stopped */ } nodes.current = null }
    ctxRef.current && ctxRef.current.close(); ctxRef.current = null
  }
  const toggleSound = async () => {
    if (sound) { stopTone(); setSound(false); await api.setBio({ audio_cue_on: false }); return }
    const ctx = new AudioContext(); ctxRef.current = ctx
    const osc = ctx.createOscillator(), gain = ctx.createGain(), lfo = ctx.createOscillator(), lfoGain = ctx.createGain()
    osc.type = 'sine'; osc.frequency.value = 174            // soft low tone
    lfo.frequency.value = 0.1                                // ~6 breaths/min swell
    lfoGain.gain.value = 0.04; gain.gain.value = 0.05
    lfo.connect(lfoGain); lfoGain.connect(gain.gain)
    osc.connect(gain); gain.connect(ctx.destination)
    osc.start(); lfo.start(); nodes.current = { osc }
    setSound(true); await api.setBio({ audio_cue_on: true })
  }
  useEffect(() => stopTone, [])

  const hex = bio?.light_hex || '#6b7a90'
  return (
    <Panel title="Bio-Adaptive Control" icon={Lamp} right={<span className="tag border border-amber-400/40 text-amber-300">SIMULATED</span>}>
      <div className="flex items-center gap-3">
        <div className="h-16 w-16 shrink-0 rounded-xl border border-white/10 transition-all duration-700"
          style={{ background: hex, opacity: 0.25 + brightness / 140, boxShadow: `0 0 ${brightness / 2}px ${hex}` }} />
        <div className="text-xs">
          <div className="font-semibold text-white">{bio?.color_temp_k ? `${bio.color_temp_k} K` : '--'} ambient light</div>
          <div className="text-slate-400">{bio?.note}</div>
          <div className="mt-1 text-cyan-300">Cue: {bio?.audio_cue || '--'}</div>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2 text-xs">
        <span className="text-slate-500">Brightness</span>
        <input type="range" min="0" max="100" value={brightness} className="flex-1 accent-cyan-400"
          onChange={(e) => setBrightness(+e.target.value)} onMouseUp={() => api.setBio({ brightness })} onTouchEnd={() => api.setBio({ brightness })} />
        <span className="w-8 text-right font-mono">{brightness}%</span>
      </div>
      <button className={`btn mt-3 w-full ${sound ? 'btn-on' : ''}`} onClick={toggleSound}>
        {sound ? <VolumeX size={14} /> : <Volume2 size={14} />}{sound ? 'Stop relaxing tone' : 'Play relaxing tone'}
      </button>
      <p className="mt-2 text-[11px] text-slate-500">{bio?.disclaimer}</p>
    </Panel>
  )
}
