"""/api/me/* - personal settings and data rights (export, delete)."""
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from backend.auth import security as sec
from backend.auth.deps import active_user

router = APIRouter(prefix="/api/me", tags=["me"])


class ThresholdReq(BaseModel):
    relaxed: float
    moderate: float
    critical: float


class DeleteReq(BaseModel):
    password: str


def _th(th):
    return dict(relaxed=th.relaxed, moderate=th.moderate, critical=th.critical,
                self_assist_persist_s=th.self_assist_persist_s, critical_persist_s=th.critical_persist_s,
                note="Configurable prototype demonstration values, not medically validated boundaries.")


@router.get("/settings")
def get_settings(request: Request, user: dict = Depends(active_user)):
    return _th(request.app.state.manager.get(user["id"]).th)


@router.put("/settings")
def put_settings(req: ThresholdReq, request: Request, user: dict = Depends(active_user)):
    if not (0 < req.critical < req.moderate < req.relaxed < 1):
        raise HTTPException(400, "require 0 < critical < moderate < relaxed < 1")
    request.app.state.repo.set_thresholds(user["id"], req.relaxed, req.moderate, req.critical)
    p = request.app.state.manager.get(user["id"])
    p.set_thresholds(req.relaxed, req.moderate, req.critical)
    return _th(p.th)


@router.get("/export")
def export(request: Request, user: dict = Depends(active_user)):
    repo = request.app.state.repo
    repo.audit("data_export", user["id"], ip=sec.client_ip(request))
    body = json.dumps(repo.export_user_data(user["id"]), indent=2, default=str)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=maitri_my_data.json"})


@router.delete("/data")
def delete_data(req: DeleteReq, request: Request, user: dict = Depends(active_user)):
    if not sec.verify_password(req.password, user["password_hash"]):
        raise HTTPException(400, "Password is incorrect.")
    repo = request.app.state.repo
    request.app.state.manager.drop(user["id"])
    repo.delete_user_data(user["id"])
    repo.audit("data_deleted", user["id"], ip=sec.client_ip(request))
    return dict(ok=True)
