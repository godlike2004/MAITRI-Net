"""Repository layer over SQLAlchemy.

`Repo` holds the engine and cross-user operations (auth, admin, Ground Control).
`Repo.for_user(user_id)` returns a `ScopedRepo` whose methods only ever touch that user's rows and
keep the method names of the old single-user DAO (add_reading, readings, add_alert, ...), so the
pipeline, alert manager and report code are scoped by construction.
"""
import json
import time
from copy import copy
from pathlib import Path

from sqlalchemy import create_engine, delete, event, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.config import ROOT, Thresholds, settings
from backend.database import models as m


def _d(obj):
    """ORM row -> plain dict (so callers never hold detached instances)."""
    if obj is None:
        return None
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def make_engine(url):
    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _):  # enforce ON DELETE CASCADE in SQLite
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
        return eng
    return create_engine(url, pool_size=10, max_overflow=10, pool_pre_ping=True, pool_recycle=1800)


class Repo:
    def __init__(self, url=None):
        self.url = url or settings.database_url
        if self.url.startswith("sqlite:///"):
            Path(self.url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
        self.engine = make_engine(self.url)
        self.Session = sessionmaker(self.engine, expire_on_commit=False)

    # ------------------------------------------------------------- schema
    def migrate(self):
        """Apply Alembic migrations (same path for SQLite dev and PostgreSQL production)."""
        from alembic import command
        from alembic.config import Config
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.attributes["configure_logger"] = False      # keep the app's JSON logging
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        cfg.set_main_option("sqlalchemy.url", self.url.replace("%", "%%"))
        command.upgrade(cfg, "head")

    def ping(self):
        with self.Session() as s:
            s.execute(select(1))
        return True

    def for_user(self, user_id):
        return ScopedRepo(self, user_id)

    # -------------------------------------------------------------- users
    def create_user(self, email, name, role, password_hash, must_change_password=False):
        with self.Session() as s:
            u = m.User(email=email.lower().strip(), name=name.strip(), role=role, password_hash=password_hash,
                       must_change_password=must_change_password)
            s.add(u)
            s.commit()
            return _d(u)

    def get_user(self, user_id):
        with self.Session() as s:
            return _d(s.get(m.User, user_id))

    def get_user_by_email(self, email):
        with self.Session() as s:
            return _d(s.scalar(select(m.User).where(m.User.email == email.lower().strip())))

    def list_users(self):
        with self.Session() as s:
            return [_d(u) for u in s.scalars(select(m.User).order_by(m.User.id))]

    def count_users(self):
        with self.Session() as s:
            return s.scalar(select(func.count()).select_from(m.User))

    def update_user(self, user_id, **fields):
        with self.Session() as s:
            s.execute(update(m.User).where(m.User.id == user_id).values(**fields))
            s.commit()
        return self.get_user(user_id)

    # ----------------------------------------------------- refresh tokens
    def add_refresh(self, user_id, token_hash, expires_at):
        with self.Session() as s:
            s.add(m.RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at))
            s.commit()

    def get_refresh(self, token_hash):
        with self.Session() as s:
            return _d(s.scalar(select(m.RefreshToken).where(m.RefreshToken.token_hash == token_hash)))

    def revoke_refresh(self, token_hash):
        with self.Session() as s:
            s.execute(update(m.RefreshToken).where(m.RefreshToken.token_hash == token_hash).values(revoked=True))
            s.commit()

    def revoke_all_refresh(self, user_id):
        with self.Session() as s:
            s.execute(update(m.RefreshToken).where(m.RefreshToken.user_id == user_id).values(revoked=True))
            s.commit()

    # ------------------------------------------------------ user settings
    def get_thresholds(self, user_id):
        th = copy(settings.thresholds)
        with self.Session() as s:
            row = s.get(m.UserSettings, user_id)
            if row:
                th.relaxed, th.moderate, th.critical = row.relaxed, row.moderate, row.critical
        return th

    def set_thresholds(self, user_id, relaxed, moderate, critical):
        with self.Session() as s:
            row = s.get(m.UserSettings, user_id)
            if row is None:
                row = m.UserSettings(user_id=user_id)
                s.add(row)
            row.relaxed, row.moderate, row.critical = relaxed, moderate, critical
            s.commit()

    # -------------------------------------------------------------- audit
    def audit(self, action, user_id=None, detail=None, ip=None):
        with self.Session() as s:
            s.add(m.AuditLog(action=action, user_id=user_id, detail=detail, ip=ip))
            s.commit()

    def audit_list(self, limit=200):
        with self.Session() as s:
            return [_d(a) for a in s.scalars(select(m.AuditLog).order_by(m.AuditLog.ts.desc()).limit(limit))]

    # -------------------------------------------------------- Ground Control
    def crew_overview(self):
        """Every astronaut with their latest reading and unacknowledged alert counts."""
        out = []
        with self.Session() as s:
            for u in s.scalars(select(m.User).where(m.User.role == "astronaut", m.User.is_active.is_(True))
                               .order_by(m.User.name)):
                last = s.scalar(select(m.Reading).where(m.Reading.user_id == u.id).order_by(m.Reading.ts.desc()).limit(1))
                # alerts raised in DEMO (synthetic) sessions are not counted as real pending incidents
                pending = s.scalar(select(func.count()).select_from(m.Alert)
                                   .join(m.MonitorSession, m.MonitorSession.id == m.Alert.session_id)
                                   .where(m.Alert.user_id == u.id, m.Alert.acknowledged.is_(False),
                                          m.Alert.level == 2, m.MonitorSession.mode != "demo"))
                out.append(dict(id=u.id, name=u.name, email=u.email, last_reading=_d(last), pending_critical=pending))
        return out

    def ground_notifications(self, limit=100):
        with self.Session() as s:
            q = (select(m.GroundNotification, m.User.name).join(m.User, m.User.id == m.GroundNotification.user_id)
                 .where(m.GroundNotification.channel == "in_app")
                 .order_by(m.GroundNotification.ts.desc()).limit(limit))
            return [dict(_d(n), crew_name=name) for n, name in s.execute(q)]

    def get_alert(self, alert_id):
        with self.Session() as s:
            return _d(s.get(m.Alert, alert_id))

    def ack_alert_by(self, alert_id, by_user_id):
        with self.Session() as s:
            s.execute(update(m.Alert).where(m.Alert.id == alert_id)
                      .values(acknowledged=True, ack_ts=time.time(), ack_by=by_user_id))
            s.commit()

    # --------------------------------------------------- privacy / retention
    def export_user_data(self, user_id):
        sc = self.for_user(user_id)
        return dict(user={k: v for k, v in (self.get_user(user_id) or {}).items() if k != "password_hash"},
                    readings=sc.readings(None, 100000), alerts=sc.alerts(100000), chat=sc.chat(None, 100000),
                    recommendations=sc.recs(100000))

    def delete_user_data(self, user_id):
        with self.Session() as s:
            for model in (m.GroundNotification, m.Alert, m.Reading, m.ChatMessage, m.Recommendation, m.MonitorSession):
                s.execute(delete(model).where(model.user_id == user_id))
            s.commit()

    def purge_old(self, days):
        cutoff = time.time() - days * 86400
        with self.Session() as s:
            n = s.execute(delete(m.Reading).where(m.Reading.ts < cutoff)).rowcount
            s.execute(delete(m.RefreshToken).where(m.RefreshToken.expires_at < time.time()))
            s.commit()
        return n


class ScopedRepo:
    """All queries are restricted to `user_id`."""

    def __init__(self, repo: Repo, user_id: int):
        self.repo, self.user_id = repo, user_id
        self.Session = repo.Session

    # sessions
    def start_session(self, mode):
        with self.Session() as s:
            row = m.MonitorSession(user_id=self.user_id, mode=mode, start_ts=time.time())
            s.add(row)
            s.commit()
            return row.id

    def end_session(self, sid):
        with self.Session() as s:
            s.execute(update(m.MonitorSession).where(m.MonitorSession.id == sid, m.MonitorSession.user_id == self.user_id)
                      .values(end_ts=time.time()))
            s.commit()

    def session_owned(self, sid):
        with self.Session() as s:
            return s.scalar(select(m.MonitorSession.id).where(m.MonitorSession.id == sid,
                                                              m.MonitorSession.user_id == self.user_id)) is not None

    # readings
    def add_reading(self, sid, r):
        with self.Session() as s:
            s.add(m.Reading(
                user_id=self.user_id, session_id=sid, ts=r["ts"], epi=r.get("epi"), emotion=r.get("emotion"),
                emotion_conf=r.get("emotion_conf"), stress=r.get("stress"), hr=r.get("hr"), hrv=r.get("hrv"),
                face_src=r.get("face_src"), audio_src=r.get("audio_src"), physio_src=r.get("physio_src"),
                payload=json.dumps(r.get("payload", {}))))
            s.commit()

    def readings(self, sid=None, limit=5000):
        with self.Session() as s:
            q = select(m.Reading).where(m.Reading.user_id == self.user_id)
            if sid:
                q = q.where(m.Reading.session_id == sid)
            rows = s.scalars(q.order_by(m.Reading.ts.desc()).limit(limit)).all()
            return [_d(r) for r in rows][::-1]

    def latest_reading(self):
        rows = self.readings(None, 1)
        return rows[-1] if rows else None

    # alerts
    def add_alert(self, sid, a):
        with self.Session() as s:
            row = m.Alert(user_id=self.user_id, session_id=sid, ts=a["ts"], level=a["level"], title=a["title"],
                          message=a["message"], epi=a.get("epi"), report=a.get("report"))
            s.add(row)
            s.commit()
            return row.id

    def alerts(self, limit=100):
        with self.Session() as s:
            rows = s.scalars(select(m.Alert).where(m.Alert.user_id == self.user_id)
                             .order_by(m.Alert.ts.desc()).limit(limit)).all()
            return [_d(r) for r in rows]

    def ack_alert(self, alert_id, by=None):
        with self.Session() as s:
            res = s.execute(update(m.Alert).where(m.Alert.id == alert_id, m.Alert.user_id == self.user_id)
                            .values(acknowledged=True, ack_ts=time.time(), ack_by=by or self.user_id))
            s.commit()
            return res.rowcount > 0

    # Ground Control notifications about this user's alerts
    def add_ground_log(self, alert_id, status, detail, channel="in_app"):
        with self.Session() as s:
            s.add(m.GroundNotification(ts=time.time(), user_id=self.user_id, alert_id=alert_id, channel=channel,
                                       status=status, detail=detail))
            s.commit()

    def ground_log(self, limit=50):
        with self.Session() as s:
            rows = s.scalars(select(m.GroundNotification).where(m.GroundNotification.user_id == self.user_id)
                             .order_by(m.GroundNotification.ts.desc()).limit(limit)).all()
            return [_d(r) for r in rows]

    # chat
    def add_chat(self, sid, role, text, engine=""):
        with self.Session() as s:
            s.add(m.ChatMessage(user_id=self.user_id, session_id=sid, ts=time.time(), role=role, text=text, engine=engine))
            s.commit()

    def chat(self, sid=None, limit=100):
        with self.Session() as s:
            q = select(m.ChatMessage).where(m.ChatMessage.user_id == self.user_id)
            if sid:
                q = q.where(m.ChatMessage.session_id == sid)
            return [_d(r) for r in s.scalars(q.order_by(m.ChatMessage.ts.desc()).limit(limit)).all()][::-1]

    # recommendations
    def add_rec(self, sid, category, text):
        with self.Session() as s:
            s.add(m.Recommendation(user_id=self.user_id, session_id=sid, ts=time.time(), category=category, text=text))
            s.commit()

    def recs(self, limit=30):
        with self.Session() as s:
            rows = s.scalars(select(m.Recommendation).where(m.Recommendation.user_id == self.user_id)
                             .order_by(m.Recommendation.ts.desc()).limit(limit)).all()
            return [_d(r) for r in rows]
