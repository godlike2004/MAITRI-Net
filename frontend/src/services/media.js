// Sensing layer (browser side): webcam frames (~25 FPS JPEG) and 16 kHz mono PCM audio are
// streamed to the local backend over one WebSocket. Nothing leaves localhost.
import { streamUrl } from './ws'

const FPS = 25
let ws = null
let camStream = null, micStream = null
let frameTimer = null
let audioCtx = null, procNode = null
let onFace = null

function ensureSocket() {
  if (ws && ws.readyState <= 1) return Promise.resolve()
  return new Promise((resolve, reject) => {
    ws = new WebSocket(streamUrl())
    ws.binaryType = 'arraybuffer'
    ws.onopen = () => resolve()
    ws.onerror = () => reject(new Error('Could not open stream to backend'))
    ws.onmessage = (ev) => { try { onFace && onFace(JSON.parse(ev.data)) } catch { /* ignore */ } }
    ws.onclose = () => { ws = null }
  })
}

function send(kind, buf) {
  if (!ws || ws.readyState !== 1 || ws.bufferedAmount > 2_000_000) return
  const out = new Uint8Array(buf.byteLength + 1)
  out[0] = kind
  out.set(new Uint8Array(buf), 1)
  ws.send(out)
}

export async function startCamera(videoEl, faceCallback) {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera API not available in this browser')
  onFace = faceCallback
  try {
    camStream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, frameRate: FPS }, audio: false })
  } catch (e) {
    throw new Error(e.name === 'NotAllowedError' ? 'Camera permission denied' :
      e.name === 'NotFoundError' ? 'No camera found' : `Camera error: ${e.message}`)
  }
  videoEl.srcObject = camStream
  await videoEl.play()
  await ensureSocket()
  const canvas = document.createElement('canvas')
  canvas.width = 480; canvas.height = 360
  const ctx = canvas.getContext('2d')
  frameTimer = setInterval(() => {
    if (videoEl.readyState < 2) return
    ctx.drawImage(videoEl, 0, 0, canvas.width, canvas.height)
    canvas.toBlob((b) => b && b.arrayBuffer().then((buf) => send(1, buf)), 'image/jpeg', 0.7)
  }, 1000 / FPS)
}

export function stopCamera(videoEl) {
  clearInterval(frameTimer); frameTimer = null
  camStream && camStream.getTracks().forEach((t) => t.stop())
  camStream = null
  if (videoEl) videoEl.srcObject = null
  onFace = null
}

export async function startMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('Microphone API not available in this browser')
  try {
    micStream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: true },
    })
  } catch (e) {
    throw new Error(e.name === 'NotAllowedError' ? 'Microphone permission denied' :
      e.name === 'NotFoundError' ? 'No microphone found' : `Microphone error: ${e.message}`)
  }
  await ensureSocket()
  audioCtx = new AudioContext({ sampleRate: 16000 })   // browser resamples to 16 kHz
  const src = audioCtx.createMediaStreamSource(micStream)
  procNode = audioCtx.createScriptProcessor(4096, 1, 1)
  procNode.onaudioprocess = (e) => {
    const f = e.inputBuffer.getChannelData(0)
    const pcm = new Int16Array(f.length)
    for (let i = 0; i < f.length; i++) pcm[i] = Math.max(-1, Math.min(1, f[i])) * 32767
    send(2, pcm.buffer)
  }
  src.connect(procNode)
  procNode.connect(audioCtx.destination)
}

export function stopMic() {
  procNode && procNode.disconnect(); procNode = null
  audioCtx && audioCtx.close(); audioCtx = null
  micStream && micStream.getTracks().forEach((t) => t.stop())
  micStream = null
}

export function closeStreamIfIdle() {
  if (!camStream && !micStream && ws) { ws.close(); ws = null }
}
