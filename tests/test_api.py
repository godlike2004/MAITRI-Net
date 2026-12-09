"""Functional API tests for a signed-in astronaut (the original prototype behaviours, now authenticated)."""
import time

import cv2
import numpy as np
import pytest

from backend.config import EMOTIONS
from backend.models.facial_emotion.model import MODEL_PATH, FacialEmotionModel


@pytest.fixture(scope="module")
def me(env):
    u = env.user("api@crew.io", name="Api User")
    return dict(u=u, c=env.client("api@crew.io"), p=env.mgr.get(u["id"]))


def test_probes_are_public_and_health_needs_login(env, me):
    anon = env.client()
    assert anon.get("/healthz").json() == {"status": "ok"}
    assert anon.get("/readyz").json()["status"] == "ready"
    h = me["c"].get("/api/health").json()
    assert h["offline_capable"] is True and h["user"]["role"] == "astronaut" and "models" in h


def test_demo_pipeline_end_to_end(env, me):
    c, p = me["c"], me["p"]
    assert c.post("/api/demo/start", json={"scenario": "sustained_stress"}).status_code == 200
    tel = None
    for _ in range(30):
        tel = p.tick()
    assert tel["mode"] == "demo" and 0.0 <= tel["epi"] <= 1.0
    assert tel["face"]["source"] == "simulated" and tel["physio"]["source"] == "simulated"
    s = c.get("/api/summary").json()
    assert s["samples"] >= 30 and set(s["sources"]["face_src"]) == {"simulated"}
    assert len(c.get("/api/history").json()["history"]) >= 30
    assert c.get("/api/recommendations").json()


def test_demo_blocks_real_devices(me):
    assert me["c"].post("/api/monitor/camera/start").status_code == 409
    assert me["c"].post("/api/monitor/mic/start").status_code == 409


def test_missing_modality_scenario(me):
    me["c"].post("/api/demo/start", json={"scenario": "missing_modality"})
    me["p"].demo.t0 = time.time() - 25            # inside the 20-40 s dropout window
    tel = me["p"].tick()
    assert {"audio", "physio"} <= set(tel["fusion"]["missing"])
    assert tel["epi"] is not None and tel["fusion"]["used"] == ["face"] and tel["audio"]["source"] == "unavailable"


def test_chat_and_quick_actions_persist(me):
    c = me["c"]
    r = c.post("/api/chat", json={"text": "I feel stressed"}).json()
    assert r["reply"] and r["engine"]
    assert c.post("/api/quick/breathing").json()["breathing"]["cycles"] == 5
    assert c.post("/api/quick/nope").status_code == 404
    assert c.post("/api/chat", json={"text": "  "}).status_code == 400
    assert c.post("/api/chat", json={"text": "x" * 2001}).status_code == 400
    assert any(m["role"] == "assistant" for m in c.get("/api/chat/history").json())


def test_crisis_chat_raises_alert_for_ground_control(env, me):
    r = me["c"].post("/api/chat", json={"text": "I want to end my life"}).json()
    assert "flight surgeon" in r["reply"]
    assert any(a["title"].startswith("Possible crisis") for a in me["c"].get("/api/alerts").json()["alerts"])
    assert any("Ground Control" in n["detail"] for n in me["p"].db.ground_log(10))


def test_recommendations_and_alert_ack(me):
    c = me["c"]
    aid = me["p"].db.add_alert(me["p"].session_id, dict(ts=1.0, level=2, title="t", message="m", epi=0.1))
    assert c.post(f"/api/alerts/{aid}/ack").json()["ok"]
    assert [a for a in c.get("/api/alerts").json()["alerts"] if a["id"] == aid][0]["acknowledged"]
    assert c.post("/api/alerts/999999/ack").status_code == 404


def test_reports_csv_pdf(me):
    c = me["c"]
    r = c.get("/api/reports/csv?session=all")
    assert r.status_code == 200 and b"timestamp,epi" in r.content
    p = c.get("/api/reports/pdf?session=all")
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert c.get("/api/reports/csv?session=abc").status_code == 400


def test_metrics_are_not_fabricated(me):
    paper = me["c"].get("/api/metrics/paper").json()
    assert paper["title"] == "Research Paper Reference Results" and len(paper["metrics"]) == 8
    proto = me["c"].get("/api/metrics/prototype").json()
    assert proto["evaluated"] is False and proto["results"] == []


def test_bio_adaptive_is_simulated_and_per_user(env, me):
    b = me["c"].post("/api/bio-adaptive", json={"brightness": 33}).json()
    assert b["simulated"] is True and b["hardware_connected"] is False and b["brightness"] == 33
    other = env.user("api2@crew.io")
    assert env.client("api2@crew.io").get("/api/bio-adaptive").json()["brightness"] != 33


def test_telemetry_websocket(me):
    with me["c"].websocket_connect("/ws/telemetry") as ws:
        msg = ws.receive_json()
        assert "mode" in msg and "models" in msg


def test_stop_session_returns_idle(me):
    me["c"].post("/api/demo/stop")
    assert me["p"].tick()["mode"] == "idle"


def test_live_without_camera_input_is_unavailable(me):
    me["c"].post("/api/session/start", json={"mode": "live"})
    tel = me["p"].tick()
    assert tel["epi"] is None and tel["face"]["source"] == "unavailable"
    me["c"].post("/api/session/stop")


def test_authenticated_sensing_stream(env):
    env.user("stream@crew.io")
    c = env.client("stream@crew.io")
    c.post("/api/monitor/camera/start")
    c.post("/api/monitor/mic/start")
    blank = cv2.imencode(".jpg", np.full((360, 480, 3), 120, np.uint8))[1].tobytes()
    pcm = (0.3 * np.sin(2 * np.pi * 180 * np.arange(16000) / 16000) * 32767).astype("<i2").tobytes()
    with c.websocket_connect("/ws/stream") as ws:
        ws.send_bytes(b"\x01" + blank)
        assert ws.receive_json() == {"box": None}                      # no face in a blank frame
        ws.send_bytes(b"\x02" + pcm)
        # a second stream for the same user replaces the first
        with c.websocket_connect("/ws/stream") as ws2:
            ws2.send_bytes(b"\x01" + blank)
            assert ws2.receive_json() == {"box": None}


def test_unknown_api_path_is_404_json(env):
    assert env.client().get("/api/does-not-exist").status_code in (401, 404)


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="pretrained face model not downloaded")
def test_pretrained_face_model_outputs_distribution():
    m = FacialEmotionModel()
    img = np.random.default_rng(0).integers(0, 255, (224, 224, 3), dtype=np.uint8)
    probs, conf = m.predict(img)
    assert set(probs) == set(EMOTIONS) and abs(sum(probs.values()) - 1) < 1e-6 and 0 < conf <= 1
