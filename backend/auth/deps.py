"""FastAPI dependencies: authenticated user, role guards, WebSocket auth and CSRF/origin checks."""
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, WebSocket

from backend.auth.security import ACCESS_COOKIE, decode_access_token
from backend.config import settings

CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "maitri"


def _user_from_token(repo, token):
    data = decode_access_token(token) if token else None
    if not data:
        return None
    user = repo.get_user(int(data["sub"]))
    return user if user and user["is_active"] else None


def current_user(request: Request) -> dict:
    """Authenticated user (even if a password change is still pending)."""
    user = _user_from_token(request.app.state.repo, request.cookies.get(ACCESS_COOKIE))
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user


def active_user(user: dict = Depends(current_user)) -> dict:
    """Authenticated user who has completed any forced password change."""
    if user["must_change_password"]:
        raise HTTPException(403, "password_change_required")
    return user


def require_role(*roles):
    def dep(user: dict = Depends(active_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "Insufficient permissions")
        return user
    return dep


def public_user(u: dict) -> dict:
    return {k: u[k] for k in ("id", "email", "name", "role", "must_change_password", "is_active", "last_login", "created_at")
            if k in u}


# ---------------------------------------------------------------- websockets
def origin_ok(ws: WebSocket) -> bool:
    """Reject cross-site WebSocket hijacking: Origin must match the Host or an allowed origin."""
    origin = ws.headers.get("origin")
    if not origin:
        return True       # non-browser clients (tests, smoke scripts) send no Origin; cookies still required
    host = urlparse(origin).netloc
    return host == ws.headers.get("host") or origin in settings.allowed_origins


def ws_user(ws: WebSocket):
    if not origin_ok(ws):
        return None
    user = _user_from_token(ws.app.state.repo, ws.cookies.get(ACCESS_COOKIE))
    if user and user["must_change_password"]:
        return None
    return user
