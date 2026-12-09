"""Authenticated WebSockets and the 1 Hz telemetry fan-out.

/ws/telemetry  user -> own fused telemetry only
/ws/crew       Ground Control/admin -> compact status of every active crew member
/ws/stream     user -> sensing input (JPEG frames 0x01, 16 kHz int16 PCM 0x02); one stream per user
"""
import asyncio
import json
import logging
import time
from collections import defaultdict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.auth.deps import ws_user
from backend.config import settings
from backend.services import bio_adaptive

log = logging.getLogger("maitri.realtime")
router = APIRouter()

WS_UNAUTHORIZED = 4401
WS_FORBIDDEN = 4403


class Sockets:
    def __init__(self):
        self.users = defaultdict(set)     # user_id -> telemetry sockets
        self.crew = set()                 # Ground Control sockets
        self.streams = {}                 # user_id -> sensing socket
        self.names = {}


async def _send(ws, text, group=None):
    try:
        await ws.send_text(text)
    except Exception:
        if group is not None:
            group.discard(ws)


async def telemetry_loop(app):
    """Tick every pipeline that is running or has a connected dashboard; push results to the right sockets."""
    st, mgr, repo = app.state.sockets, app.state.manager, app.state.repo
    last_mode = {}
    while True:
        t0 = time.time()
        try:
            uids = set(st.users) | {uid for uid, _ in mgr.active()}
            pipes = [(uid, mgr.get(uid)) for uid in uids]
            results = await asyncio.gather(*[asyncio.to_thread(p.tick) for _, p in pipes], return_exceptions=True)
            for (uid, p), tel in zip(pipes, results):
                if isinstance(tel, Exception):
                    log.error("tick failed for user %s: %s", uid, tel)
                    continue
                tel["bio"] = bio_adaptive.suggestion(tel.get("state"), p.bio_override or None)
                if st.users.get(uid):
                    msg = json.dumps(tel, default=float)
                    for ws in list(st.users[uid]):
                        await _send(ws, msg, st.users[uid])
                if st.crew and (p.mode != "idle" or last_mode.get(uid, "idle") != "idle"):
                    if uid not in st.names:
                        u = repo.get_user(uid)
                        st.names[uid] = u["name"] if u else str(uid)
                    compact = json.dumps(dict(
                        type="crew", id=uid, name=st.names[uid], ts=tel["ts"], mode=p.mode, epi=tel.get("epi"),
                        state=tel.get("state"), alert_level=tel["alert"]["level"],
                        emotion=tel["face"].get("emotion"), stress=tel["audio"].get("stress"),
                        hr=tel["physio"].get("hr"),
                        sources=[tel["face"].get("source"), tel["audio"].get("source"), tel["physio"].get("source")],
                        new_critical=[a for a in tel.get("new_alerts", []) if a["level"] == 2]), default=float)
                    for ws in list(st.crew):
                        await _send(ws, compact, st.crew)
                last_mode[uid] = p.mode
        except Exception:  # never kill the loop
            log.exception("telemetry loop error")
        await asyncio.sleep(max(0.05, 1.0 / settings.telemetry_hz - (time.time() - t0)))


async def maintenance_loop(app):
    """Hourly: evict idle pipelines, apply data retention."""
    while True:
        await asyncio.sleep(3600)
        try:
            app.state.manager.evict_idle()
            n = await asyncio.to_thread(app.state.repo.purge_old, settings.retention_days)
            if n:
                log.info("retention: removed %d old readings", n)
        except Exception:
            log.exception("maintenance error")


@router.websocket("/ws/telemetry")
async def ws_telemetry(ws: WebSocket):
    user = ws_user(ws)
    if not user:
        await ws.close(code=WS_UNAUTHORIZED)
        return
    await ws.accept()
    st = ws.app.state.sockets
    st.users[user["id"]].add(ws)
    try:
        await ws.send_text(json.dumps(ws.app.state.manager.get(user["id"]).latest, default=float))
        while True:
            await ws.receive_text()      # keep-alive pings
    except WebSocketDisconnect:
        pass
    finally:
        st.users[user["id"]].discard(ws)
        if not st.users[user["id"]]:
            st.users.pop(user["id"], None)


@router.websocket("/ws/crew")
async def ws_crew(ws: WebSocket):
    user = ws_user(ws)
    if not user:
        await ws.close(code=WS_UNAUTHORIZED)
        return
    if user["role"] not in ("ground_control", "admin"):
        await ws.close(code=WS_FORBIDDEN)
        return
    await ws.accept()
    st = ws.app.state.sockets
    st.crew.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        st.crew.discard(ws)


@router.websocket("/ws/stream")
async def ws_stream(ws: WebSocket):
    user = ws_user(ws)
    if not user:
        await ws.close(code=WS_UNAUTHORIZED)
        return
    await ws.accept()
    st, uid = ws.app.state.sockets, user["id"]
    old = st.streams.get(uid)
    if old is not None:                  # one live stream per user: newest wins
        try:
            await old.close(code=4409)
        except Exception:
            pass
    st.streams[uid] = ws
    pipe = ws.app.state.manager.get(uid)
    busy = False
    try:
        while True:
            data = await ws.receive_bytes()
            if len(data) > settings.max_ws_message_bytes:
                await ws.close(code=1009)
                return
            if not data:
                continue
            kind, payload = data[0], data[1:]
            if kind == 1:
                if busy:
                    continue             # drop the frame if the previous one is still processing
                busy = True
                try:
                    res = await asyncio.to_thread(pipe.process_frame, payload)
                finally:
                    busy = False
                if res is not None:
                    await ws.send_text(json.dumps(res))
            elif kind == 2:
                pipe.process_audio(payload)
    except WebSocketDisconnect:
        pass
    finally:
        if st.streams.get(uid) is ws:
            st.streams.pop(uid, None)
