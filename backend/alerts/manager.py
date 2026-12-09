"""Layer 5 - two-level alert mechanism with persistence + cooldown to limit false alarms.

LEVEL 1 SELF-ASSIST : EPI below the moderate threshold persistently (mild deviation).
LEVEL 2 CRITICAL    : EPI below the critical threshold persistently (severe/persistent distress).
"""
import json
import time
from datetime import datetime

from backend.alerts import ground_control
from backend.config import Thresholds, settings


class AlertManager:
    def __init__(self, db, thresholds: Thresholds = None, crew_id=None):
        self.db = db                      # ScopedRepo bound to one user
        self.th = thresholds or settings.thresholds
        self.crew_id = crew_id
        self._below_mod_since = None
        self._below_crit_since = None
        self._last_fired = {1: 0.0, 2: 0.0}
        self.active_level = 0          # 0 none, 1 self-assist, 2 critical (unacknowledged)
        self.active_alert_id = None

    def reset(self):
        self._below_mod_since = self._below_crit_since = None
        self._last_fired = {1: 0.0, 2: 0.0}
        self.active_level, self.active_alert_id = 0, None

    def update(self, session_id, epi, context, now=None):
        """Feed one EPI sample. Returns list of newly fired alert dicts (possibly empty)."""
        now = now or time.time()
        fired = []
        if epi is None:
            return fired
        # persistence trackers
        self._below_mod_since = (self._below_mod_since or now) if epi < self.th.moderate else None
        self._below_crit_since = (self._below_crit_since or now) if epi < self.th.critical else None

        # clear the banner when EPI recovers
        if epi >= self.th.moderate and self.active_level == 1:
            self.active_level, self.active_alert_id = 0, None

        if (self._below_crit_since and now - self._below_crit_since >= self.th.critical_persist_s
                and now - self._last_fired[2] >= self.th.cooldown_s):
            fired.append(self._fire(session_id, 2, epi, context, now))
        elif (self._below_mod_since and now - self._below_mod_since >= self.th.self_assist_persist_s
              and now - self._last_fired[1] >= self.th.cooldown_s and self.active_level < 2):
            fired.append(self._fire(session_id, 1, epi, context, now))
        return fired

    def _fire(self, session_id, level, epi, ctx, now):
        self._last_fired[level] = now
        self.active_level = max(self.active_level, level)
        if level == 1:
            title = "Self-assist suggested"
            msg = ("Your indicators suggest mild strain. Try a short guided breathing exercise; "
                   "MAITRI is available for a supportive chat.")
        else:
            title = "CRITICAL ALERT - persistent distress indicators"
            msg = ("Persistent high-stress indicators detected. Please acknowledge. "
                   "Ground Control has been notified in the Ground Control console.")
        report = None
        if level == 2:
            report = json.dumps({
                "type": "incident_report",
                "generated": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
                "crew_user_id": self.crew_id,
                "data_mode": ctx.get("mode"),
                "session_id": session_id,
                "epi": round(epi, 3),
                "thresholds": {"critical": self.th.critical, "persist_s": self.th.critical_persist_s},
                "context": ctx,
                "disclaimer": "Prototype estimate; not a medical assessment.",
            }, indent=2)
        alert = dict(ts=now, level=level, title=title, message=msg, epi=epi, report=report)
        alert["id"] = self.db.add_alert(session_id, alert)
        self.active_alert_id = alert["id"]
        if level == 2:
            alert["ground_control"] = ground_control.notify(self.db, alert["id"], json.loads(report),
                                                            settings.ground_control_url,
                                                            demo=ctx.get("mode") == "demo")
        return alert

    def acknowledge(self, alert_id, by=None):
        """Acknowledge an alert that belongs to this user. Returns False if it is not theirs."""
        if not self.db.ack_alert(alert_id, by):
            return False
        if self.active_alert_id == alert_id:
            self.active_level, self.active_alert_id = 0, None
            self._below_crit_since = None
        return True
