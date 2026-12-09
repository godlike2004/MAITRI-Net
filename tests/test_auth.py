import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.auth import security as sec
from backend.config import Settings
from conftest import HDR, PW


def login(c, email, pw=PW):
    return c.post("/api/auth/login", json={"email": email, "password": pw})


def test_login_sets_httponly_strict_cookies(env):
    env.user("ok@mission.local")
    r = login(env.client(), "ok@mission.local")
    assert r.status_code == 200 and r.json()["user"]["role"] == "astronaut"
    assert "password_hash" not in r.text
    cookies = r.headers.get_list("set-cookie")
    assert len(cookies) == 2
    for c in cookies:
        assert "HttpOnly" in c and "SameSite=strict" in c
    assert any("maitri_refresh" in c and "Path=/api/auth" in c for c in cookies)


def test_wrong_password_and_unknown_user_look_identical(env):
    env.user("known@mission.local")
    a = login(env.client(), "known@mission.local", "WrongPassword999")
    b = login(env.client(), "nobody@mission.local", "WrongPassword999")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_account_lockout_after_repeated_failures(env):
    env.user("lock@mission.local")
    c = env.client()
    for _ in range(5):
        assert login(c, "lock@mission.local", "bad-password-xx").status_code == 401
    # even the right password is refused while locked
    r = login(c, "lock@mission.local")
    assert r.status_code == 423 and "locked" in r.json()["detail"].lower()


def test_login_rate_limit_per_ip(env):
    c = env.client()
    codes = [login(c, "nobody@mission.local", "x" * 12).status_code for _ in range(12)]
    assert 429 in codes and codes[0] == 401


def test_inactive_user_cannot_login(env):
    u = env.user("off@mission.local")
    env.repo.update_user(u["id"], is_active=False)
    assert login(env.client(), "off@mission.local").status_code == 401


def test_csrf_header_required_for_unsafe_methods(env):
    env.user("csrf@mission.local")
    c = env.client("csrf@mission.local")
    bare = TestClient(env.app)
    bare.cookies = c.cookies
    assert bare.post("/api/session/stop").status_code == 403           # no X-Requested-With
    assert c.post("/api/session/stop").status_code == 200


@pytest.mark.parametrize("method,path", [
    ("get", "/api/health"), ("get", "/api/history"), ("get", "/api/alerts"), ("post", "/api/chat"),
    ("post", "/api/session/start"), ("get", "/api/reports/pdf"), ("get", "/api/crew"),
    ("get", "/api/admin/users"), ("get", "/api/me/export"), ("get", "/api/metrics/paper")])
def test_every_endpoint_requires_login(env, method, path):
    assert getattr(env.client(), method)(path).status_code == 401


def test_me_and_logout_revoke_refresh(env):
    env.user("out@mission.local")
    c = env.client("out@mission.local")
    assert c.get("/api/auth/me").json()["user"]["email"] == "out@mission.local"
    old_refresh = c.cookies.get("maitri_refresh", path="/api/auth")
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/me").status_code == 401
    c.cookies.set("maitri_refresh", old_refresh, path="/api/auth")
    assert c.post("/api/auth/refresh").status_code == 401              # revoked on logout


def test_refresh_rotates_and_detects_reuse(env):
    env.user("rot@mission.local")
    c = env.client("rot@mission.local")
    first = c.cookies.get("maitri_refresh", path="/api/auth")
    assert c.post("/api/auth/refresh").status_code == 200
    second = c.cookies.get("maitri_refresh", path="/api/auth")
    assert first != second
    # replaying the already-rotated token is treated as theft: the whole family is revoked
    thief = env.client()
    thief.cookies.set("maitri_refresh", first, path="/api/auth")
    assert thief.post("/api/auth/refresh").status_code == 401
    c.cookies.set("maitri_refresh", second, path="/api/auth")
    assert c.post("/api/auth/refresh").status_code == 401


def test_expired_or_forged_access_token_rejected(env):
    c = env.client()
    c.cookies.set("maitri_access", "not.a.jwt")
    assert c.get("/api/auth/me").status_code == 401


def test_forced_password_change_flow(env):
    env.user("new@mission.local", must_change=True)
    c = env.client("new@mission.local")
    assert c.get("/api/auth/me").json()["user"]["must_change_password"] is True
    assert c.get("/api/health").status_code == 403                    # blocked until changed
    assert c.get("/api/health").json()["detail"] == "password_change_required"
    assert c.post("/api/auth/change-password", json={"current_password": "wrong", "new_password": "BrandNewPass456!"}).status_code == 400
    assert c.post("/api/auth/change-password", json={"current_password": PW, "new_password": "short"}).status_code == 400
    assert c.post("/api/auth/change-password", json={"current_password": PW, "new_password": PW}).status_code == 400
    ok = c.post("/api/auth/change-password", json={"current_password": PW, "new_password": "BrandNewPass456!"})
    assert ok.status_code == 200 and ok.json()["user"]["must_change_password"] is False
    assert c.get("/api/health").status_code == 200
    assert login(env.client(), "new@mission.local", PW).status_code == 401           # old password dead
    assert login(env.client(), "new@mission.local", "BrandNewPass456!").status_code == 200


def test_password_change_signs_out_other_sessions(env):
    env.user("two@mission.local")
    a, b = env.client("two@mission.local"), env.client("two@mission.local")
    stale = b.cookies.get("maitri_refresh", path="/api/auth")
    a.post("/api/auth/change-password", json={"current_password": PW, "new_password": "AnotherPass789!"})
    b.cookies.set("maitri_refresh", stale, path="/api/auth")
    assert b.post("/api/auth/refresh").status_code == 401


def test_password_policy():
    assert sec.password_problem("short") and sec.password_problem("aaaaaaaaaaaa")
    assert sec.password_problem("password123") is not None
    assert sec.password_problem(PW, "x@y.io") is None
    assert sec.verify_password("nope", None) is False                 # unknown user path is safe


def test_websockets_require_authentication(env):
    anon = TestClient(env.app)
    for path in ("/ws/telemetry", "/ws/stream", "/ws/crew"):
        with pytest.raises(WebSocketDisconnect):
            with anon.websocket_connect(path):
                pass


def test_websocket_rejects_foreign_origin(env):
    env.user("ws@mission.local")
    c = env.client("ws@mission.local")
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect("/ws/telemetry", headers={"origin": "https://evil.example"}):
            pass


def test_production_refuses_insecure_config():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings(env="production", cookie_secure=True).validate_for_runtime()
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        Settings(env="production", secret_key="x" * 40, cookie_secure=False).validate_for_runtime()
    Settings(env="production", secret_key="x" * 40, cookie_secure=True).validate_for_runtime()


def test_security_headers_present(env):
    r = env.client().get("/healthz")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_client_ip_ignores_forwarded_header_unless_proxy_trusted(monkeypatch):
    from types import SimpleNamespace
    from backend.auth import security as sec

    req = SimpleNamespace(client=SimpleNamespace(host="10.0.0.5"), headers={"x-forwarded-for": "6.6.6.6, 203.0.113.9"})
    monkeypatch.setattr(sec.settings, "trust_proxy", False)
    assert sec.client_ip(req) == "10.0.0.5"            # spoofable header ignored when exposed directly
    monkeypatch.setattr(sec.settings, "trust_proxy", True)
    assert sec.client_ip(req) == "203.0.113.9"         # rightmost = appended by our own proxy
