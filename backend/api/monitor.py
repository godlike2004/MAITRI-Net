"""Per-user monitoring endpoints. Every route is scoped to the authenticated user's own pipeline and rows."""
import socket
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from backend.auth.deps import active_user
from backend.config import PAPER_METRICS, settings
from backend.conversation import scripts_library
from backend.core import demo as demo_mod
from backend.services import bio_adaptive, reports

router = APIRouter(prefix="/api", tags=["monitor"])


def pipe_of(request: Request, user: dict):
    return request.app.state.manager.get(user["id"])


def label_of(user):
    return f'{user["name"]} <{user["email"]}>'


def _internet():
    """Informational only - MAITRI never requires it."""
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=0.4).close()
        return True
    except OSError:
        return False


def _sid(pipe, session):
    """Map the `session` query value to a session id: current | all | <id> (own sessions only)."""
    if session == "all":
        return None, False
    if session == "current":
        return pipe.session_id, pipe.session_id is None
    try:
        sid = int(session)
    except ValueError:
        raise HTTPException(400, "invalid session")
    if not pipe.db.session_owned(sid):
        raise HTTPException(404, "session not found")
    return sid, False


# ----------------------------------------------------------------- status
@router.get("/health")
def health(request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    return dict(status="ok", user=dict(name=user["name"], role=user["role"]), mode=p.mode, session_id=p.session_id,
                internet=_internet(), offline_capable=True, ollama=p.chat.ollama_available(),
                ollama_model=settings.ollama_model, models=p.model_status(), time=time.time(),
                disclaimer="Prototype for academic demonstration. Not a medical device.")


# ---------------------------------------------------------------- sessions
class SessionReq(BaseModel):
    mode: str = "live"


@router.post("/session/start")
def session_start(req: SessionReq, request: Request, user: dict = Depends(active_user)):
    if req.mode not in ("live", "demo"):
        raise HTTPException(400, "mode must be 'live' or 'demo'")
    return dict(session_id=pipe_of(request, user).start_session(req.mode), mode=req.mode)


@router.post("/session/stop")
def session_stop(request: Request, user: dict = Depends(active_user)):
    pipe_of(request, user).stop_session()
    return dict(ok=True)


@router.post("/monitor/camera/{action}")
def camera(action: str, request: Request, user: dict = Depends(active_user)):
    if action not in ("start", "stop"):
        raise HTTPException(400, "action must be start|stop")
    p = pipe_of(request, user)
    if p.mode == "demo":
        raise HTTPException(409, "Demo mode is running; stop it first to use the real camera.")
    p.set_camera(action == "start")
    return dict(camera_on=p.camera_on)


@router.post("/monitor/mic/{action}")
def mic(action: str, request: Request, user: dict = Depends(active_user)):
    if action not in ("start", "stop"):
        raise HTTPException(400, "action must be start|stop")
    p = pipe_of(request, user)
    if p.mode == "demo":
        raise HTTPException(409, "Demo mode is running; stop it first to use the real microphone.")
    p.set_mic(action == "start")
    return dict(mic_on=p.mic_on)


# -------------------------------------------------------------------- demo
class DemoReq(BaseModel):
    scenario: str = "calm_stress_recovery"


@router.get("/demo/scenarios")
def demo_scenarios(user: dict = Depends(active_user)):
    return demo_mod.SCENARIOS


@router.post("/demo/start")
def demo_start(req: DemoReq, request: Request, user: dict = Depends(active_user)):
    if req.scenario not in demo_mod.SCENARIOS:
        raise HTTPException(400, "unknown scenario")
    p = pipe_of(request, user)
    sid = p.start_session("demo")
    p.demo.set_scenario(req.scenario)
    return dict(session_id=sid, scenario=req.scenario, simulated=True)


@router.post("/demo/stop")
def demo_stop(request: Request, user: dict = Depends(active_user)):
    pipe_of(request, user).stop_session()
    return dict(ok=True)


@router.post("/demo/scenario")
def demo_scenario(req: DemoReq, request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    if p.mode != "demo" or not p.demo:
        raise HTTPException(409, "demo mode not running")
    if req.scenario not in demo_mod.SCENARIOS:
        raise HTTPException(400, "unknown scenario")
    p.demo.set_scenario(req.scenario)
    return dict(scenario=req.scenario)


# -------------------------------------------------------------------- chat
class ChatReq(BaseModel):
    text: str


def _chat(request, user, text, quick=None):
    p = pipe_of(request, user)
    ctx, sid, db = p.context(), p.session_id, p.db
    if quick:
        r = p.chat.quick(quick, ctx)
        r["latency_s"] = 0.0
        user_text = dict(breathing="Start breathing exercise", grounding="Grounding exercise",
                         status="How am I doing?", motivation="Mission motivation")[quick]
    else:
        r = p.chat.reply(text, ctx, db.chat(sid, 12) if sid else [])
        user_text = text
    db.add_chat(sid, "user", user_text)
    db.add_chat(sid, "assistant", r["text"], r["engine"])
    if r.get("crisis"):
        from backend.alerts import ground_control
        a = dict(ts=time.time(), level=2, title="Possible crisis language in conversation",
                 message="User message contained crisis language. Please check on the crew member.",
                 epi=ctx.get("epi"), report=None)
        a["id"] = db.add_alert(sid, a)
        ground_control.notify(db, a["id"], dict(type="chat_crisis", crew_user_id=user["id"]),
                              settings.ground_control_url, demo=p.mode == "demo")
    return dict(user=user_text, reply=r["text"], engine=r["engine"], action=r.get("action"),
                latency_s=round(r.get("latency_s", 0), 2),
                breathing=scripts_library.BREATHING if r.get("action") == "breathing" else None)


@router.post("/chat")
def chat(req: ChatReq, request: Request, user: dict = Depends(active_user)):
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "empty message")
    if len(text) > 2000:
        raise HTTPException(400, "message too long")
    return _chat(request, user, text)


@router.post("/quick/{kind}")
def quick(kind: str, request: Request, user: dict = Depends(active_user)):
    if kind not in ("breathing", "grounding", "status", "motivation"):
        raise HTTPException(404, "unknown quick action")
    return _chat(request, user, "", quick=kind)


@router.get("/chat/history")
def chat_history(request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    return p.db.chat(None, 60)


# ------------------------------------------------------------------ alerts
@router.get("/alerts")
def alerts(request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    return dict(alerts=p.db.alerts(100), ground_log=p.db.ground_log(30),
                active=dict(level=p.alerts.active_level, id=p.alerts.active_alert_id))


@router.post("/alerts/{alert_id}/ack")
def ack(alert_id: int, request: Request, user: dict = Depends(active_user)):
    if not pipe_of(request, user).alerts.acknowledge(alert_id, by=user["id"]):
        raise HTTPException(404, "alert not found")
    request.app.state.repo.audit("alert_ack", user["id"], detail=str(alert_id))
    return dict(ok=True)


@router.get("/recommendations")
def recommendations(request: Request, user: dict = Depends(active_user)):
    return pipe_of(request, user).db.recs(40)


# --------------------------------------------------------- history / reports
@router.get("/history")
def history(request: Request, session: str = Query("current"), limit: int = Query(600, le=5000),
            user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    sid, empty = _sid(p, session)
    return dict(history=[] if empty else reports.history(p.db, sid, limit))


@router.get("/summary")
def summary(request: Request, session: str = "current", user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    sid, empty = _sid(p, session)
    if empty:
        return dict(samples=0, alerts=0, critical_alerts=0)
    return reports.summary(p.db, sid, p.th)


@router.get("/reports/csv")
def report_csv(request: Request, session: str = "all", user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    sid, _ = _sid(p, session)
    request.app.state.repo.audit("report_csv", user["id"])
    return Response(reports.csv_bytes(p.db, sid), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=maitri_report.csv"})


@router.get("/reports/pdf")
def report_pdf(request: Request, session: str = "all", user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    sid, _ = _sid(p, session)
    request.app.state.repo.audit("report_pdf", user["id"])
    return Response(reports.pdf_bytes(p.db, sid, label_of(user)), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=maitri_report.pdf"})


# ----------------------------------------------------------------- metrics
@router.get("/metrics/paper")
def metrics_paper(user: dict = Depends(active_user)):
    return dict(title="Research Paper Reference Results",
                note="Reported by the MAITRI-Net paper. These are NOT results achieved by this implementation.",
                metrics=PAPER_METRICS)


@router.get("/metrics/prototype")
def metrics_prototype(user: dict = Depends(active_user)):
    m = reports.prototype_metrics()
    return dict(title="Prototype Evaluation Metrics", evaluated=bool(m), results=m,
                note=("Measured on datasets you provided via training/evaluate.py." if m else
                      "Not yet evaluated. Place datasets in datasets/ and run training/evaluate.py."))


# ------------------------------------------------------------ bio-adaptive
class BioReq(BaseModel):
    brightness: int | None = None
    audio_cue_on: bool | None = None


@router.get("/bio-adaptive")
def get_bio(request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    return bio_adaptive.suggestion(p.context().get("state"), p.bio_override or None)


@router.post("/bio-adaptive")
def set_bio(req: BioReq, request: Request, user: dict = Depends(active_user)):
    p = pipe_of(request, user)
    if req.brightness is not None:
        p.bio_override["brightness"] = max(0, min(100, req.brightness))
    if req.audio_cue_on is not None:
        p.bio_override["audio_cue_on"] = req.audio_cue_on
    return bio_adaptive.suggestion(p.context().get("state"), p.bio_override or None)
