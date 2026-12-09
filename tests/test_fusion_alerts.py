import json

import pytest

from backend.alerts import policy
from backend.alerts.manager import AlertManager
from backend.config import Thresholds
from backend.database.repo import Repo
from backend.auth import security as sec
from backend.models.multimodal.gdm import GuidedDistillationModule, t1_face


def mk(score, conf=0.9):
    return dict(score=score, conf=conf)


def test_epi_in_unit_interval():
    g = GuidedDistillationModule()
    for s in (0.0, 0.3, 0.5, 0.8, 1.0):
        out = g.fuse(mk(s), mk(s), mk(s))
        assert 0.0 <= out["epi"] <= 1.0


def test_epi_orders_calm_above_stress():
    calm = GuidedDistillationModule().fuse(mk(0.9), mk(0.9), mk(0.85))["epi"]
    stress = GuidedDistillationModule().fuse(mk(0.1), mk(0.15), mk(0.2))["epi"]
    assert calm > 0.7 > 0.4 > stress


def test_missing_modality_renormalises():
    g = GuidedDistillationModule()
    out = g.fuse(mk(0.8), None, mk(0.7, conf=0.1))   # audio missing, physio below confidence floor
    assert out["used"] == ["face"] and set(out["missing"]) == {"audio", "physio"}
    assert abs(sum(out["weights"].values()) - 1.0) < 1e-9


def test_all_missing_gives_none():
    assert GuidedDistillationModule().fuse(None, None, None)["epi"] is None


def test_low_confidence_modality_has_less_weight():
    g = GuidedDistillationModule()
    out = g.fuse(mk(0.2, 0.95), mk(0.9, 0.35), None)
    assert out["weights"]["face"] > out["weights"]["audio"]


def test_t1_face_maps_emotions():
    happy = {"Happy": 0.9, "Neutral": 0.1}
    fear = {"Fear": 0.9, "Neutral": 0.1}
    assert t1_face(happy) > 0.8 > 0.2 > t1_face(fear)


def test_policy_thresholds():
    th = Thresholds()
    assert policy.classify(0.9, th) == policy.RELAXED
    assert policy.classify(0.55, th) == policy.MODERATE
    assert policy.classify(0.2, th) == policy.STRESS
    assert policy.classify(None, th) is None


@pytest.fixture()
def mgr(tmp_path):
    repo = Repo(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    repo.migrate()
    u = repo.create_user("a@x.io", "A", "astronaut", sec.hash_password("CorrectHorse123!"))
    db = repo.for_user(u["id"])
    m = AlertManager(db, Thresholds(self_assist_persist_s=5, critical_persist_s=10, cooldown_s=60), crew_id=u["id"])
    m.sid = db.start_session("live")
    return m


def run(mgr, epi, start, seconds):
    fired = []
    for s in range(seconds):
        fired += mgr.update(mgr.sid, epi, {"epi": epi}, now=start + s)
    return fired


def test_no_alert_for_brief_dip(mgr):
    assert run(mgr, 0.3, 1000, 3) == []
    assert run(mgr, 0.9, 1003, 10) == []


def test_self_assist_after_persistence(mgr):
    fired = run(mgr, 0.35, 1000, 8)
    assert [a["level"] for a in fired] == [1]


def test_critical_after_persistence_with_report(mgr):
    fired = run(mgr, 0.1, 1000, 15)
    levels = [a["level"] for a in fired]
    assert 2 in levels
    crit = [a for a in fired if a["level"] == 2][0]
    rep = json.loads(crit["report"])
    assert rep["type"] == "incident_report" and crit["ground_control"]["channel"] == "in_app" and crit["ground_control"]["simulated"] is False
    assert mgr.active_level == 2


def test_cooldown_prevents_repeat(mgr):
    run(mgr, 0.1, 1000, 15)
    assert [a for a in run(mgr, 0.1, 1015, 20) if a["level"] == 2] == []


def test_acknowledge_clears_active(mgr):
    fired = run(mgr, 0.1, 1000, 15)
    crit = [a for a in fired if a["level"] == 2][0]
    mgr.acknowledge(crit["id"])
    assert mgr.active_level == 0
    assert any(a["acknowledged"] for a in mgr.db.alerts())
    assert mgr.acknowledge(99999) is False          # not this user's alert


def test_self_assist_clears_on_recovery(mgr):
    run(mgr, 0.35, 1000, 8)
    assert mgr.active_level == 1
    run(mgr, 0.9, 1010, 2)
    assert mgr.active_level == 0
