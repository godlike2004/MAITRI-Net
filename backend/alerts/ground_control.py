"""Ground Control notification.

* in-app: always recorded; visible to Ground Control users in this application's console (real delivery
  within the app). Alerts raised from DEMO (synthetic) sessions are labelled as such.
* external: optional HTTP endpoint (MAITRI_GROUND_CONTROL_URL). If not configured nothing leaves the
  machine and this channel is reported as not configured (no pretending a message was sent).
"""
import time


def notify(db, alert_id, report, url="", demo=False):
    """db is a ScopedRepo for the crew member. Returns a summary dict for the telemetry/UI."""
    prefix = "DEMO (synthetic data) - " if demo else ""
    db.add_ground_log(alert_id, "delivered", prefix + "Posted to the Ground Control console.", channel="in_app")
    external = "not configured"
    if url and not demo:
        try:
            import httpx
            r = httpx.post(url, json=report, timeout=3.0)
            external = f"sent (HTTP {r.status_code})"
            db.add_ground_log(alert_id, "sent", f"External endpoint answered HTTP {r.status_code}.", channel="external")
        except Exception as e:
            external = "failed"
            db.add_ground_log(alert_id, "failed", f"External endpoint unreachable ({e}).", channel="external")
    return dict(ts=time.time(), channel="in_app", status="delivered", external=external, simulated=False,
                demo=demo,
                detail=prefix + "Posted to the Ground Control console. External endpoint: " + external + ".")
