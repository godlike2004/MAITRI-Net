"""/api/admin/* - user management (admin only). Accounts are admin-created; there is no public signup."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.auth import security as sec
from backend.auth.deps import public_user, require_role
from backend.database.models import ROLES

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_role("admin")


class NewUser(BaseModel):
    email: str
    name: str
    role: str = "astronaut"
    password: str | None = None      # optional; a temporary one is generated if omitted


class UserPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    is_active: bool | None = None


def _view(u):
    d = public_user(u)
    d["locked"] = bool(u["locked_until"] and u["locked_until"] > time.time())
    return d


@router.get("/users")
def list_users(request: Request, admin: dict = Depends(admin_only)):
    return [_view(u) for u in request.app.state.repo.list_users()]


@router.post("/users", status_code=201)
def create_user(req: NewUser, request: Request, admin: dict = Depends(admin_only)):
    repo = request.app.state.repo
    email = req.email.lower().strip()
    if not sec.valid_email(email):
        raise HTTPException(400, "Invalid email address.")
    if req.role not in ROLES:
        raise HTTPException(400, f"role must be one of {', '.join(ROLES)}")
    if not req.name.strip():
        raise HTTPException(400, "Name is required.")
    if repo.get_user_by_email(email):
        raise HTTPException(409, "A user with this email already exists.")
    temp = req.password or sec.generate_temp_password()
    problem = sec.password_problem(temp, email)
    if problem:
        raise HTTPException(400, problem)
    user = repo.create_user(email, req.name, req.role, sec.hash_password(temp), must_change_password=True)
    repo.audit("user_created", admin["id"], detail=f"{email} ({req.role})", ip=sec.client_ip(request))
    return dict(user=_view(user), temporary_password=temp,
                note="Share this password securely. It is shown only once and must be changed at first login.")


@router.patch("/users/{user_id}")
def patch_user(user_id: int, req: UserPatch, request: Request, admin: dict = Depends(admin_only)):
    repo = request.app.state.repo
    target = repo.get_user(user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    fields = {}
    if req.name is not None:
        fields["name"] = req.name.strip()
    if req.role is not None:
        if req.role not in ROLES:
            raise HTTPException(400, f"role must be one of {', '.join(ROLES)}")
        fields["role"] = req.role
    if req.is_active is not None:
        fields["is_active"] = req.is_active
    if user_id == admin["id"] and (fields.get("is_active") is False or fields.get("role", "admin") != "admin"):
        raise HTTPException(400, "You cannot deactivate or demote your own admin account.")
    user = repo.update_user(user_id, **fields)
    if fields.get("is_active") is False:
        repo.revoke_all_refresh(user_id)
        request.app.state.manager.drop(user_id)
    repo.audit("user_updated", admin["id"], detail=f"user {user_id}: {fields}", ip=sec.client_ip(request))
    return dict(user=_view(user))


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, request: Request, admin: dict = Depends(admin_only)):
    repo = request.app.state.repo
    target = repo.get_user(user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    temp = sec.generate_temp_password()
    repo.update_user(user_id, password_hash=sec.hash_password(temp), must_change_password=True,
                     failed_attempts=0, locked_until=None)
    repo.revoke_all_refresh(user_id)
    repo.audit("password_reset", admin["id"], detail=f"user {user_id}", ip=sec.client_ip(request))
    return dict(temporary_password=temp, note="Shown only once. The user must change it at next login.")


@router.post("/users/{user_id}/unlock")
def unlock(user_id: int, request: Request, admin: dict = Depends(admin_only)):
    repo = request.app.state.repo
    if not repo.get_user(user_id):
        raise HTTPException(404, "User not found.")
    repo.update_user(user_id, failed_attempts=0, locked_until=None)
    repo.audit("user_unlocked", admin["id"], detail=f"user {user_id}")
    return dict(ok=True)


@router.get("/audit")
def audit(request: Request, limit: int = 200, admin: dict = Depends(admin_only)):
    return request.app.state.repo.audit_list(min(limit, 1000))
