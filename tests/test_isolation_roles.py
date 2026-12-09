"""Data isolation between astronauts, Ground Control access, admin management and privacy controls."""
import json

import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import PW


def tick_demo(env, client, uid, n=6, scenario="calm"):
    assert client.post("/api/demo/start", json={"scenario": scenario}).status_code == 200
    p = env.mgr.get(uid)
    for _ in range(n):
        p.tick()
    return p


def live_critical(env, uid, base=1000):
    """Fire a real (non-demo) critical alert using synthetic clock time so no test has to wait."""
    p = env.mgr.get(uid)
    p.start_session("live")
    out = []
    for i in range(15):
        out += p.alerts.update(p.session_id, 0.1, {"epi": 0.1, "mode": "live"}, now=base + i)
    return [a for a in out if a["level"] == 2][0]


@pytest.fixture(scope="module")
def crew(env):
    a, b = env.user("alice@crew.io", name="Alice"), env.user("bob@crew.io", name="Bob")
    gc, admin = env.user("gc@ground.io", "ground_control", "Ground"), env.user("root@ground.io", "admin", "Root")
    return dict(a=a, b=b, gc=gc, admin=admin,
                ca=env.client("alice@crew.io"), cb=env.client("bob@crew.io"),
                cgc=env.client("gc@ground.io"), cadmin=env.client("root@ground.io"))


def test_history_and_chat_are_isolated(env, crew):
    ca, cb = crew["ca"], crew["cb"]
    tick_demo(env, ca, crew["a"]["id"], n=5)
    tick_demo(env, cb, crew["b"]["id"], n=8)
    ca.post("/api/chat", json={"text": "alice-private-thought: I feel lonely"})
    # the background telemetry loop also ticks active sessions, so compare with each user's own rows
    ha = [r["ts"] for r in ca.get("/api/history?session=all").json()["history"]]
    hb = [r["ts"] for r in cb.get("/api/history?session=all").json()["history"]]
    assert ha == [r["ts"] for r in env.repo.for_user(crew["a"]["id"]).readings(None, 5000)] and len(ha) >= 5
    assert hb == [r["ts"] for r in env.repo.for_user(crew["b"]["id"]).readings(None, 5000)] and len(hb) >= 8
    assert not set(ha) & set(hb)
    assert "alice-private-thought" not in json.dumps(cb.get("/api/chat/history").json())
    assert "alice-private-thought" in json.dumps(ca.get("/api/chat/history").json())
    assert ca.get("/api/summary?session=all").json()["samples"] >= len(ha)


def test_cannot_read_another_users_session_or_alert(env, crew):
    ca, cb = crew["ca"], crew["cb"]
    a_sid = ca.get("/api/health").json()["session_id"]
    assert cb.get(f"/api/history?session={a_sid}").status_code == 404
    assert cb.get(f"/api/summary?session={a_sid}").status_code == 404
    assert cb.get(f"/api/reports/csv?session={a_sid}").status_code == 404
    alert = live_critical(env, crew["a"]["id"])
    assert all(x["id"] != alert["id"] for x in cb.get("/api/alerts").json()["alerts"])
    assert cb.post(f"/api/alerts/{alert['id']}/ack").status_code == 404        # not Bob's alert
    assert any(x["id"] == alert["id"] for x in ca.get("/api/alerts").json()["alerts"])


def test_reports_and_export_contain_only_own_data(env, crew):
    ca, cb = crew["ca"], crew["cb"]
    csv_b = cb.get("/api/reports/csv?session=all").text
    assert csv_b.count("\n") < ca.get("/api/reports/csv?session=all").text.count("\n") + 20
    exp = ca.get("/api/me/export").json()
    assert exp["user"]["email"] == "alice@crew.io" and "password_hash" not in json.dumps(exp)
    assert all(r["user_id"] == crew["a"]["id"] for r in exp["readings"])
    assert all(m["user_id"] == crew["a"]["id"] for m in exp["chat"])


def test_thresholds_are_per_user(env, crew):
    ca, cb = crew["ca"], crew["cb"]
    assert ca.put("/api/me/settings", json={"relaxed": 0.8, "moderate": 0.5, "critical": 0.3}).status_code == 200
    assert ca.get("/api/me/settings").json()["relaxed"] == 0.8
    assert cb.get("/api/me/settings").json()["relaxed"] == 0.7
    assert env.mgr.get(crew["b"]["id"]).th.relaxed == 0.7
    assert env.repo.get_thresholds(crew["a"]["id"]).moderate == 0.5               # persisted
    assert ca.put("/api/me/settings", json={"relaxed": 0.3, "moderate": 0.5, "critical": 0.2}).status_code == 400


def test_each_user_gets_only_their_own_telemetry_socket(env, crew):
    with crew["ca"].websocket_connect("/ws/telemetry") as wa, crew["cb"].websocket_connect("/ws/telemetry") as wb:
        ma, mb = wa.receive_json(), wb.receive_json()
        sa, sb = env.repo.for_user(crew["a"]["id"]), env.repo.for_user(crew["b"]["id"])
        assert sa.session_owned(ma["session_id"]) and not sb.session_owned(ma["session_id"])
        assert sb.session_owned(mb["session_id"]) and not sa.session_owned(mb["session_id"])


# ------------------------------------------------------------------ roles
def test_astronaut_cannot_use_ground_control_or_admin(env, crew):
    ca = crew["ca"]
    for path in ("/api/crew", "/api/ground/notifications", f"/api/crew/{crew['b']['id']}/summary",
                 f"/api/crew/{crew['b']['id']}/report/pdf", "/api/admin/users", "/api/admin/audit"):
        assert ca.get(path).status_code == 403, path
    assert ca.post(f"/api/crew/{crew['b']['id']}/alerts/1/ack").status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with ca.websocket_connect("/ws/crew"):
            pass


def test_ground_control_sees_crew_and_acknowledges(env, crew):
    cgc = crew["cgc"]
    overview = {c["id"]: c for c in cgc.get("/api/crew").json()}
    assert set(overview) == {crew["a"]["id"], crew["b"]["id"]}              # astronauts only
    a = overview[crew["a"]["id"]]
    assert a["pending_critical"] == 1 and a["last"]["epi"] is not None
    assert "chat" not in json.dumps(a)
    aid = cgc.get(f"/api/crew/{crew['a']['id']}/alerts").json()
    critical = [x for x in aid if x["level"] == 2][0]
    n_a = len(env.repo.for_user(crew["a"]["id"]).readings(None, 5000))
    assert cgc.get(f"/api/crew/{crew['a']['id']}/summary").json()["samples"] == n_a
    assert len(cgc.get(f"/api/crew/{crew['a']['id']}/history").json()["history"]) == min(n_a, 600)
    notes = cgc.get("/api/ground/notifications").json()
    assert any(n["crew_name"] == "Alice" and n["alert_id"] == critical["id"] for n in notes)
    # wrong crew/alert pairing and non-astronaut targets are refused
    assert cgc.post(f"/api/crew/{crew['b']['id']}/alerts/{critical['id']}/ack").status_code == 404
    assert cgc.get(f"/api/crew/{crew['admin']['id']}/summary").status_code == 404
    assert cgc.post(f"/api/crew/{crew['a']['id']}/alerts/{critical['id']}/ack").status_code == 200
    ack = [x for x in cgc.get(f"/api/crew/{crew['a']['id']}/alerts").json() if x["id"] == critical["id"]][0]
    assert ack["acknowledged"] and ack["ack_by"] == crew["gc"]["id"]
    assert [c for c in cgc.get("/api/crew").json() if c["id"] == crew["a"]["id"]][0]["pending_critical"] == 0
    assert crew["ca"].get("/api/alerts").json()["active"]["level"] == 0       # astronaut's banner cleared


def test_demo_alerts_are_labelled_and_not_counted_as_incidents(env, crew):
    a = env.mgr.get(crew["a"]["id"])
    a.start_session("demo")
    fired = []
    for i in range(15):
        fired += a.alerts.update(a.session_id, 0.1, {"epi": 0.1, "mode": "demo"}, now=5000 + i)
    assert any(x["ground_control"]["demo"] for x in fired if x["level"] == 2)
    notes = crew["cgc"].get("/api/ground/notifications").json()
    assert any(n["detail"].startswith("DEMO") for n in notes)
    pending = [c for c in crew["cgc"].get("/api/crew").json() if c["id"] == crew["a"]["id"]][0]["pending_critical"]
    assert pending == 0


def test_ground_control_report_download_is_audited(env, crew):
    r = crew["cgc"].get(f"/api/crew/{crew['a']['id']}/report/pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert crew["cgc"].get(f"/api/crew/{crew['a']['id']}/report/csv").status_code == 200
    assert crew["cgc"].get(f"/api/crew/{crew['a']['id']}/report/xls").status_code == 404
    actions = [x["action"] for x in env.repo.audit_list(100)]
    assert "gc_report_pdf" in actions and "gc_report_csv" in actions


def test_ground_control_cannot_manage_users_and_ws_crew_works(env, crew):
    assert crew["cgc"].get("/api/admin/users").status_code == 403
    with crew["cgc"].websocket_connect("/ws/crew"):
        pass


# ------------------------------------------------------------------- admin
def test_admin_creates_user_with_temporary_password(env, crew):
    ad = crew["cadmin"]
    r = ad.post("/api/admin/users", json={"email": "Carol@Crew.io", "name": "Carol", "role": "astronaut"})
    assert r.status_code == 201
    temp = r.json()["temporary_password"]
    assert r.json()["user"]["must_change_password"] is True and "password_hash" not in r.text
    assert ad.post("/api/admin/users", json={"email": "carol@crew.io", "name": "x"}).status_code == 409
    assert ad.post("/api/admin/users", json={"email": "nope", "name": "x"}).status_code == 400
    assert ad.post("/api/admin/users", json={"email": "d@crew.io", "name": "D", "role": "root"}).status_code == 400
    assert ad.post("/api/admin/users", json={"email": "e@crew.io", "name": "E", "password": "short"}).status_code == 400
    c = env.client("carol@crew.io", temp)
    assert c.get("/api/health").status_code == 403                             # must change first


def test_admin_update_deactivate_reset_unlock(env, crew):
    ad = crew["cadmin"]
    u = env.user("dave@crew.io")
    c = env.client("dave@crew.io")
    assert ad.patch(f"/api/admin/users/{u['id']}", json={"role": "ground_control"}).json()["user"]["role"] == "ground_control"
    assert ad.patch(f"/api/admin/users/{u['id']}", json={"is_active": False}).status_code == 200
    assert c.post("/api/auth/refresh").status_code == 401                      # sessions revoked
    assert env.client().post("/api/auth/login", json={"email": "dave@crew.io", "password": PW}).status_code == 401
    ad.patch(f"/api/admin/users/{u['id']}", json={"is_active": True})
    temp = ad.post(f"/api/admin/users/{u['id']}/reset-password").json()["temporary_password"]
    assert env.repo.get_user(u["id"])["must_change_password"] is True
    assert env.client("dave@crew.io", temp).get("/api/auth/me").json()["user"]["must_change_password"] is True
    env.repo.update_user(u["id"], failed_attempts=3, locked_until=9e12)
    assert ad.post(f"/api/admin/users/{u['id']}/unlock").status_code == 200
    assert env.repo.get_user(u["id"])["locked_until"] is None
    assert ad.patch("/api/admin/users/99999", json={"name": "x"}).status_code == 404


def test_admin_cannot_demote_or_deactivate_self(env, crew):
    ad, me = crew["cadmin"], crew["admin"]["id"]
    assert ad.patch(f"/api/admin/users/{me}", json={"role": "astronaut"}).status_code == 400
    assert ad.patch(f"/api/admin/users/{me}", json={"is_active": False}).status_code == 400


def test_admin_audit_log_records_events(env, crew):
    actions = {x["action"] for x in crew["cadmin"].get("/api/admin/audit").json()}
    assert {"login", "user_created", "password_reset", "user_updated"} <= actions


# ----------------------------------------------------------------- privacy
def test_delete_my_data_requires_password_and_only_affects_self(env, crew):
    cb = crew["cb"]
    assert cb.request("DELETE", "/api/me/data", json={"password": "wrong-password"}).status_code == 400
    assert len(cb.get("/api/history?session=all").json()["history"]) >= 8
    n_a = len(env.repo.for_user(crew["a"]["id"]).readings(None, 5000))
    assert cb.request("DELETE", "/api/me/data", json={"password": PW}).status_code == 200
    assert cb.get("/api/history?session=all").json()["history"] == []
    assert len(env.repo.for_user(crew["a"]["id"]).readings(None, 5000)) >= n_a > 0      # Alice untouched
    assert "data_deleted" in [x["action"] for x in env.repo.audit_list(100)]
    assert cb.get("/api/auth/me").status_code == 200                                    # account itself remains


def test_retention_purges_old_readings(env, crew):
    uid = crew["a"]["id"]
    sc = env.repo.for_user(uid)
    sid = sc.start_session("live")
    sc.add_reading(sid, dict(ts=1.0, epi=0.5))                      # 1970 - far past retention
    before = len(sc.readings(None, 100000))
    assert env.repo.purge_old(90) >= 1
    assert len(sc.readings(None, 100000)) == before - 1
