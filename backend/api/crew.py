"""/api/crew/* - Ground Control console (roles: ground_control, admin).
Ground Control sees derived readings, alerts and reports for astronauts - never raw video/audio (not stored)
and never chat content. Report downloads are written to the audit log."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.auth.deps import require_role
from backend.services import reports

router = APIRouter(prefix="/api", tags=["ground-control"])
gc_only = require_role("ground_control", "admin")


def _crew(request: Request, crew_id: int):
    u = request.app.state.repo.get_user(crew_id)
    if not u or u["role"] != "astronaut":
        raise HTTPException(404, "Crew member not found.")
    return u


def _live(request, uid):
    p = request.app.state.manager.peek(uid)
    return dict(mode=p.mode, alert_level=p.alerts.active_level) if p else dict(mode="idle", alert_level=0)


@router.get("/crew")
def crew(request: Request, gc: dict = Depends(gc_only)):
    out = []
    for c in request.app.state.repo.crew_overview():
        lr = c["last_reading"]
        out.append(dict(
            id=c["id"], name=c["name"], pending_critical=c["pending_critical"], **_live(request, c["id"]),
            last=dict(ts=lr["ts"], epi=lr["epi"], emotion=lr["emotion"], stress=lr["stress"], hr=lr["hr"],
                      sources=[lr["face_src"], lr["audio_src"], lr["physio_src"]]) if lr else None))
    return out


@router.get("/crew/{crew_id}/summary")
def crew_summary(crew_id: int, request: Request, gc: dict = Depends(gc_only)):
    _crew(request, crew_id)
    repo = request.app.state.repo
    return reports.summary(repo.for_user(crew_id), None, repo.get_thresholds(crew_id))


@router.get("/crew/{crew_id}/history")
def crew_history(crew_id: int, request: Request, gc: dict = Depends(gc_only)):
    _crew(request, crew_id)
    return dict(history=reports.history(request.app.state.repo.for_user(crew_id), None, 600))


@router.get("/crew/{crew_id}/alerts")
def crew_alerts(crew_id: int, request: Request, gc: dict = Depends(gc_only)):
    _crew(request, crew_id)
    return request.app.state.repo.for_user(crew_id).alerts(100)


@router.post("/crew/{crew_id}/alerts/{alert_id}/ack")
def crew_ack(crew_id: int, alert_id: int, request: Request, gc: dict = Depends(gc_only)):
    _crew(request, crew_id)
    if not request.app.state.manager.get(crew_id).alerts.acknowledge(alert_id, by=gc["id"]):
        raise HTTPException(404, "Alert not found for this crew member.")
    request.app.state.repo.audit("gc_alert_ack", gc["id"], detail=f"crew {crew_id}, alert {alert_id}")
    return dict(ok=True)


@router.get("/crew/{crew_id}/report/{fmt}")
def crew_report(crew_id: int, fmt: str, request: Request, gc: dict = Depends(gc_only)):
    c = _crew(request, crew_id)
    if fmt not in ("csv", "pdf"):
        raise HTTPException(404, "format must be csv or pdf")
    repo = request.app.state.repo
    repo.audit(f"gc_report_{fmt}", gc["id"], detail=f"crew {crew_id}")
    db = repo.for_user(crew_id)
    if fmt == "csv":
        return Response(reports.csv_bytes(db, None), media_type="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=maitri_crew_{crew_id}.csv"})
    return Response(reports.pdf_bytes(db, None, f'{c["name"]} <{c["email"]}>'), media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=maitri_crew_{crew_id}.pdf"})


@router.get("/ground/notifications")
def notifications(request: Request, gc: dict = Depends(gc_only)):
    return request.app.state.repo.ground_notifications(100)
