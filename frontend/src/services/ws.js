import { useEffect, useRef, useState } from 'react'

const wsUrl = (path) => `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${path}`

/** Authenticated WebSocket (session cookie is sent on the handshake) with exponential-backoff reconnect. */
function useSocket(path, onMessage, enabled = true) {
  const [connected, setConnected] = useState(false)
  const handler = useRef(onMessage)
  handler.current = onMessage

  useEffect(() => {
    if (!enabled) return undefined
    let ws, timer, ping, tries = 0, alive = true
    const connect = () => {
      ws = new WebSocket(wsUrl(path))
      ws.onopen = () => {
        tries = 0
        setConnected(true)
        ping = setInterval(() => ws.readyState === 1 && ws.send('ping'), 15000)
      }
      ws.onmessage = (ev) => handler.current(JSON.parse(ev.data))
      ws.onclose = () => {
        setConnected(false)
        clearInterval(ping)
        if (alive) timer = setTimeout(connect, Math.min(1500 * 2 ** tries++, 15000))
      }
      ws.onerror = () => ws.close()
    }
    connect()
    return () => { alive = false; clearTimeout(timer); clearInterval(ping); ws && ws.close() }
  }, [path, enabled])

  return connected
}

/** 1 Hz fused telemetry for the signed-in user, plus a rolling history for charts. */
export function useTelemetry(enabled = true) {
  const [tel, setTel] = useState(null)
  const [series, setSeries] = useState([])
  const connected = useSocket('/ws/telemetry', (m) => {
    setTel(m)
    if (m.mode === 'idle') return
    setSeries((s) => [...s.slice(-299), {
      t: m.ts * 1000, epi: m.epi, hr: m.physio?.hr ?? null, stress: m.audio?.stress ?? null, emotion: m.face?.emotion ?? null,
    }])
  }, enabled)
  return { tel, connected, series, setSeries }
}

/** Ground Control feed: compact status of every active crew member. */
export function useCrewFeed(onUpdate, enabled = true) {
  return useSocket('/ws/crew', onUpdate, enabled)
}

export const streamUrl = () => wsUrl('/ws/stream')
