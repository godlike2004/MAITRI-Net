"""End-to-end smoke test against a RUNNING MAITRI server (local or the Docker stack).

    python scripts/smoke_test.py https://localhost --admin-email admin@x.org --admin-password '...'
    python scripts/smoke_test.py http://127.0.0.1:8000 --admin-email ... --admin-password ...

Flow: admin login -> create astronaut + ground-control accounts -> forced password change -> astronaut demo session
until a critical alert fires -> Ground Control sees and acknowledges it -> report downloads -> isolation checks -> cleanup.
Creates and disables throw-away accounts (names start with 'smoke-'). Exit code 0 = all checks passed."""
import argparse
import secrets
import sys
import time

import httpx

ok_count = 0


def check(cond, label):
    global ok_count
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        sys.exit(f"smoke test failed at: {label}")
    ok_count += 1


def client(base, verify):
    return httpx.Client(base_url=base, verify=verify, timeout=30, headers={"X-Requested-With": "maitri"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:8000")
    ap.add_argument("--admin-email", required=True)
    ap.add_argument("--admin-password", required=True)
    ap.add_argument("--insecure", action="store_true", help="accept the self-signed certificate of the Caddy proxy")
    a = ap.parse_args()
    verify = not a.insecure and not a.base.startswith("http://")
    if a.base.startswith("https://localhost") or "127.0.0.1" in a.base:
        verify = False if a.base.startswith("https") else verify

    print("health")
    with client(a.base, verify) as c:
        check(c.get("/healthz").status_code == 200, "/healthz")
        r = c.get("/readyz")
        check(r.status_code == 200, f"/readyz {r.json().get('database', '')}")

    print("authentication")
    adm = client(a.base, verify)
    r = adm.post("/api/auth/login", json={"email": a.admin_email, "password": a.admin_password})
    check(r.status_code == 200 and r.json()["user"]["role"] == "admin", "admin login")
    check(client(a.base, verify).get("/api/auth/me").status_code == 401, "anonymous /me rejected")
    check(client(a.base, verify).post("/api/auth/login", json={"email": a.admin_email, "password": "wrong-password-1"}).status_code in (401, 423, 429),
          "wrong password rejected")

    tag = secrets.token_hex(3)
    accounts = {}
    for role in ("astronaut", "astronaut", "ground_control"):
        email = f"smoke-{role}-{secrets.token_hex(2)}-{tag}@example.org"
        r = adm.post("/api/admin/users", json={"email": email, "name": f"smoke {role}", "role": role})
        check(r.status_code == 201, f"admin creates {role}")
        accounts[email] = dict(role=role, id=r.json()["user"]["id"], temp=r.json()["temporary_password"])

    sessions = {}
    final_pw = "Smoke-Test-" + secrets.token_urlsafe(10)
    for email, info in accounts.items():
        s = client(a.base, verify)
        r = s.post("/api/auth/login", json={"email": email, "password": info["temp"]})
        check(r.status_code == 200 and r.json()["user"]["must_change_password"], f"{info['role']} first login requires password change")
        check(s.get("/api/health").status_code == 403, "API gated until password changed")
        r = s.post("/api/auth/change-password", json={"current_password": info["temp"], "new_password": final_pw})
        check(r.status_code == 200, "password changed")
        sessions[email] = s

    (ea, eb, eg) = list(accounts)
    astro_a, astro_b, gc = sessions[ea], sessions[eb], sessions[eg]

    print("authorization")
    check(astro_a.get("/api/crew").status_code == 403, "astronaut cannot open Ground Control API")
    check(astro_a.get("/api/admin/users").status_code == 403, "astronaut cannot open admin API")
    check(gc.get("/api/admin/users").status_code == 403, "ground control cannot open admin API")
    check(adm.post("/api/session/stop", headers={"X-Requested-With": ""}).status_code in (400, 403), "CSRF header required")

    print("monitoring (demo mode: synthetic data, labelled as such)")
    r = astro_a.post("/api/demo/start", json={"scenario": "calm_stress_recovery"})
    check(r.status_code == 200, "astronaut A starts demo")
    deadline, crit = time.time() + 150, []
    while time.time() < deadline and not crit:
        time.sleep(3)
        crit = [x for x in astro_a.get("/api/alerts").json()["alerts"] if x["level"] == 2]
    check(bool(crit), "demo scenario raised a critical alert")
    check(len(astro_b.get("/api/alerts").json()["alerts"]) == 0, "astronaut B sees none of A's alerts")
    check(astro_b.get("/api/history").json()["history"] == [], "astronaut B sees none of A's readings")

    print("ground control")
    crew = {c["id"]: c for c in gc.get("/api/crew").json()}
    check(accounts[ea]["id"] in crew and crew[accounts[ea]["id"]]["last"] is not None, "Ground Control sees astronaut A's latest reading")
    check(crew[accounts[ea]["id"]]["pending_critical"] == 0, "demo alerts are not counted as real pending incidents")
    notes = gc.get("/api/ground/notifications").json()
    check(any("DEMO" in n["detail"] for n in notes if n["user_id"] == accounts[ea]["id"]), "in-app notification delivered and labelled DEMO")
    aid = crit[0]["id"]
    check(gc.post(f"/api/crew/{accounts[ea]['id']}/alerts/{aid}/ack").status_code == 200, "Ground Control acknowledges alert")
    check(gc.post(f"/api/crew/{accounts[eb]['id']}/alerts/{aid}/ack").status_code == 404, "alert cannot be acknowledged under another crew member")

    print("reports and privacy")
    r = astro_a.get("/api/reports/csv?session=all")
    check(r.status_code == 200 and r.text.startswith("ts") or "epi" in r.text[:200], "CSV report downloads")
    r = astro_a.get("/api/reports/pdf?session=all")
    check(r.status_code == 200 and r.content[:4] == b"%PDF", "PDF report downloads")
    r = gc.get(f"/api/crew/{accounts[ea]['id']}/report/pdf")
    check(r.status_code == 200 and r.content[:4] == b"%PDF", "Ground Control downloads crew PDF")
    check(astro_b.get("/api/history?session=999999").status_code == 404, "other users' sessions are not addressable")
    check(astro_a.get("/api/me/export").status_code == 200, "data export")
    astro_a.post("/api/demo/stop")

    print("cleanup")
    for email, info in accounts.items():
        check(adm.patch(f"/api/admin/users/{info['id']}", json={"is_active": False}).status_code == 200, f"disabled {info['role']} account")
    audit = adm.get("/api/admin/audit").json()
    check(any(x["action"] == "user_created" for x in audit), "actions recorded in the audit log")
    print(f"\nall {ok_count} checks passed")


if __name__ == "__main__":
    main()
