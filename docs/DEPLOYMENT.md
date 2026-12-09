# Deployment (Docker Compose, one machine)

Stack: **PostgreSQL 16** (private network only) · **backend** (FastAPI + pretrained models, CPU) · **proxy** (Caddy: HTTPS, static React app, `/api` + `/ws` reverse proxy).
Everything runs offline once the images are built and the models are downloaded. Ollama (optional AI chat) runs on the host.

> **Verification status.** The Docker/Postgres path was written and statically reviewed but **not run** on the development machine
> (Docker and PostgreSQL were not installed there). The application code, migrations and all 89 automated tests run against SQLite through the
> same SQLAlchemy layer; a 39-step end-to-end check (`scripts/smoke_test.py`) passed against a locally running server. Run the smoke test against
> your deployment (step 6) to confirm Postgres and the proxy on your hardware.

## 1. Prerequisites
Docker Engine / Docker Desktop with Compose v2 · ~6 GB free disk (images ~3 GB, models ~1 GB) · 4+ GB RAM for the backend.

## 2. Configure
```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"      # use for MAITRI_SECRET_KEY, again for POSTGRES_PASSWORD
```
Edit `.env`: `MAITRI_HOST` (name or IP people type in the browser), `POSTGRES_PASSWORD`, `MAITRI_SECRET_KEY`, and for the first start
`MAITRI_ADMIN_EMAIL` + `MAITRI_ADMIN_PASSWORD` (≥10 characters). The backend **refuses to start** in production with the default secret,
a secret shorter than 32 characters, or insecure cookies.

## 3. Start
```bash
docker compose up -d --build
docker compose run --rm backend python scripts/download_models.py --audio    # one-time, needs internet (~1 GB, third-party weights)
docker compose restart backend
```
The first start runs the Alembic migrations and creates the admin (only if the database has no users). **Then delete `MAITRI_ADMIN_PASSWORD` from `.env`.**
Alternatively leave it empty and run `docker compose exec backend python scripts/create_admin.py`.
Without the model download the face/speech panels report *unavailable*; Demo mode still works.

## 4. HTTPS and the camera / microphone
Browsers allow `getUserMedia` only on `https://` or `localhost`. Caddy issues a certificate from its own private CA (`tls internal`), which works offline
but is **not trusted by browsers until you install its root certificate** on each client:
```bash
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt ./maitri-root.crt
```
Install it into the client's trust store (Windows: double-click → Local Machine → *Trusted Root Certification Authorities*; Firefox keeps its own store).
Keep the `caddy_data` volume - it holds that CA; deleting it means re-trusting. Use a name or IP in `MAITRI_HOST` that clients can actually reach.
For an internet-facing host with a real domain, replace `tls internal` in `Caddyfile` with nothing (Caddy then obtains a public Let's Encrypt certificate).

## 5. Users and roles
Sign in at `https://<MAITRI_HOST>` as the admin → **Administration** → create accounts. A temporary password is shown **once**; the user must replace it at first sign-in.
| Role | Can |
|---|---|
| Astronaut | monitor, demo mode, chat, own history/reports, own thresholds, export/delete own data |
| Ground Control | see every astronaut's derived indicators, alerts, reports; acknowledge critical alerts; notifications. No raw A/V, no chat content |
| Admin | everything above plus user management and the audit log |
Security behaviour: argon2id passwords; 15-min access + rotating 7-day refresh tokens in httpOnly SameSite=Strict cookies; refresh-token reuse revokes the session family;
5 failed sign-ins lock the account for 15 min (admin can unlock); per-IP login rate limit; CSRF header on all state-changing calls; audit log of sign-ins, user changes, acknowledgements, exports.

## 6. Verify
```bash
python scripts/smoke_test.py https://<MAITRI_HOST> --insecure --admin-email <admin> --admin-password '<pw>'
```
It creates throw-away accounts (then disables them), checks login / forced password change / role guards / data isolation, runs a demo session until a critical alert fires,
and confirms Ground Control sees and acknowledges it and that reports download. Also check `https://<MAITRI_HOST>/readyz` (database + models).

## 7. Operate
| Task | Command |
|---|---|
| Logs | `docker compose logs -f backend` (JSON lines with request IDs) |
| Backup | `powershell scripts\backup_db.ps1` (keeps the last 14; schedule with Task Scheduler) |
| Restore | `Get-Content backups\X.sql.gz -AsByteStream \| docker compose exec -T db sh -c "gunzip \| psql -U maitri maitri"` into an empty DB |
| Update | `git pull && docker compose up -d --build` (migrations run automatically) |
| Data retention | derived readings older than `MAITRI_RETENTION_DAYS` (90) are purged hourly; users can export/delete their own data in **Profile** |
| Stop | `docker compose down` (data stays in volumes; `down -v` deletes it) |

## 8. Known limits
Single machine, single backend process (the pipelines and model hub live in memory) - do not scale `backend` to several replicas.
CPU inference: roughly 2-4 simultaneous live users per modern 8-core machine; extra users slow everyone down (speech models are serialised). Demo sessions are cheap.
Ground Control "external endpoint" delivery is optional and reported as *not configured* when `MAITRI_GROUND_CONTROL_URL` is empty; in-app notification always works.
Not a medical device; no clinical validation.
