"""/api/auth/* - login, refresh (rotating), logout, me, change-password."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from backend.auth import security as sec
from backend.auth.deps import current_user, public_user
from backend.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])
GENERIC_FAIL = "Invalid email or password."


class LoginReq(BaseModel):
    email: str
    password: str


class ChangePwReq(BaseModel):
    current_password: str
    new_password: str


def _issue(repo, response, user):
    access = sec.create_access_token(user)
    raw, h, exp = sec.new_refresh_token()
    repo.add_refresh(user["id"], h, exp)
    sec.set_auth_cookies(response, access, raw)


@router.post("/login")
def login(req: LoginReq, request: Request, response: Response):
    repo, ip = request.app.state.repo, sec.client_ip(request)
    if not sec.login_limiter.allow(ip, settings.login_rate_per_min):
        raise HTTPException(429, "Too many login attempts. Please wait a minute.")
    user = repo.get_user_by_email(req.email) if sec.valid_email(req.email) else None
    now = time.time()
    if user and user["locked_until"] and user["locked_until"] > now:
        mins = int((user["locked_until"] - now) // 60) + 1
        repo.audit("login_blocked_locked", user["id"], ip=ip)
        raise HTTPException(423, f"Account temporarily locked. Try again in about {mins} minute(s).")
    ok = sec.verify_password(req.password, user["password_hash"] if user else None)
    if not user or not ok or not user["is_active"]:
        if user:
            attempts = user["failed_attempts"] + 1
            fields = dict(failed_attempts=attempts)
            if attempts >= settings.max_failed_logins:
                fields.update(locked_until=now + settings.lockout_minutes * 60, failed_attempts=0)
                repo.audit("account_locked", user["id"], ip=ip)
            repo.update_user(user["id"], **fields)
        repo.audit("login_failed", user["id"] if user else None, detail=(req.email or "")[:120], ip=ip)
        raise HTTPException(401, GENERIC_FAIL)
    user = repo.update_user(user["id"], failed_attempts=0, locked_until=None, last_login=now)
    _issue(repo, response, user)
    repo.audit("login", user["id"], ip=ip)
    return dict(user=public_user(user))


@router.post("/refresh")
def refresh(request: Request, response: Response):
    repo = request.app.state.repo
    raw = request.cookies.get(sec.REFRESH_COOKIE)
    row = repo.get_refresh(sec.hash_token(raw)) if raw else None
    if not row:
        raise HTTPException(401, "Not authenticated")
    if row["revoked"]:
        # A rotated/revoked token was presented again: treat as theft and revoke the whole family.
        repo.revoke_all_refresh(row["user_id"])
        repo.audit("refresh_reuse_detected", row["user_id"], ip=sec.client_ip(request))
        sec.clear_auth_cookies(response)
        raise HTTPException(401, "Not authenticated")
    user = repo.get_user(row["user_id"])
    if row["expires_at"] < time.time() or not user or not user["is_active"]:
        raise HTTPException(401, "Not authenticated")
    repo.revoke_refresh(row["token_hash"])
    _issue(repo, response, user)
    return dict(user=public_user(user))


@router.post("/logout")
def logout(request: Request, response: Response):
    repo = request.app.state.repo
    raw = request.cookies.get(sec.REFRESH_COOKIE)
    if raw:
        row = repo.get_refresh(sec.hash_token(raw))
        repo.revoke_refresh(sec.hash_token(raw))
        if row:
            repo.audit("logout", row["user_id"], ip=sec.client_ip(request))
    sec.clear_auth_cookies(response)
    return dict(ok=True)


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return dict(user=public_user(user))


@router.post("/change-password")
def change_password(req: ChangePwReq, request: Request, response: Response, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    if not sec.verify_password(req.current_password, user["password_hash"]):
        repo.audit("change_password_failed", user["id"], ip=sec.client_ip(request))
        raise HTTPException(400, "Current password is incorrect.")
    problem = sec.password_problem(req.new_password, user["email"])
    if problem:
        raise HTTPException(400, problem)
    if req.new_password == req.current_password:
        raise HTTPException(400, "New password must differ from the current one.")
    user = repo.update_user(user["id"], password_hash=sec.hash_password(req.new_password), must_change_password=False)
    repo.revoke_all_refresh(user["id"])     # sign out every other device
    _issue(repo, response, user)
    repo.audit("password_changed", user["id"], ip=sec.client_ip(request))
    return dict(user=public_user(user))
