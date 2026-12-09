# API reference

Base URL `http://localhost:8000` (or `https://<MAITRI_HOST>` behind Caddy). Interactive docs: `/docs` (disabled when `MAITRI_ENV=production`).

## Authentication model
- Sign in with `POST /api/auth/login`; the server sets **httpOnly** cookies `maitri_access` (15 min) and `maitri_refresh` (7 days, path `/api/auth`). JavaScript never sees tokens.
- Every `POST/PUT/PATCH/DELETE` under `/api/` must send the header `X-Requested-With: maitri` (CSRF defence, together with SameSite=Strict); otherwise `403`.
- `401` = not signed in / expired (call `POST /api/auth/refresh` once, then sign in). `403` = signed in but not allowed (wrong role, or `password_change_required`).
  `423` = account locked (5 failures → 15 min). `429` = too many login attempts from this IP.
- Roles: `astronaut`, `ground_control`, `admin`. Astronaut endpoints only ever return the caller's own data.

## Auth
| Method & path | Purpose |
|---|---|
| `POST /api/auth/login` `{email, password}` | sign in → `{user}` + cookies |
| `POST /api/auth/refresh` | rotate refresh token, new access cookie (reuse of an old refresh token revokes the whole session family) |
| `POST /api/auth/logout` | revoke refresh token, clear cookies |
| `GET /api/auth/me` | current user |
| `POST /api/auth/change-password` `{current_password, new_password}` | required first when `must_change_password` is true (min. 10 characters) |

## Monitoring (astronaut, admin) - all scoped to the caller
| Method & path | Purpose |
|---|---|
| `GET /api/health` | status, mode, internet reachability (informational), Ollama readiness, per-model status |
| `POST /api/session/start` `{mode: live\|demo}` · `POST /api/session/stop` | session lifecycle |
| `POST /api/monitor/camera/{start\|stop}` · `POST /api/monitor/mic/{start\|stop}` | enable/disable the real sensors (409 while demo runs) |
| `GET /api/demo/scenarios` · `POST /api/demo/start` `{scenario}` · `POST /api/demo/scenario` · `POST /api/demo/stop` | synthetic demonstration mode |
| `POST /api/chat` `{text}` · `POST /api/quick/{breathing\|grounding\|status\|motivation}` · `GET /api/chat/history` | conversation |
| `GET /api/alerts` · `POST /api/alerts/{id}/ack` | own alert history, Ground Control notification log, acknowledgement |
| `GET /api/recommendations` | recommendation feed |
| `GET /api/history?session=current\|all\|<id>` · `GET /api/summary?session=...` | chart data / summary (`404` for a session that is not yours) |
| `GET /api/reports/csv?session=...` · `GET /api/reports/pdf?session=...` | exports |
| `GET /api/metrics/paper` | **Research Paper Reference Results** (not this prototype's results) |
| `GET /api/metrics/prototype` | measured results from `training/evaluate.py`, or `evaluated: false` |
| `GET\|POST /api/bio-adaptive` | simulated lighting/audio settings |

## Personal settings and data rights (any signed-in user)
| Method & path | Purpose |
|---|---|
| `GET\|PUT /api/me/settings` `{relaxed, moderate, critical}` | this user's alert thresholds (0 < critical < moderate < relaxed < 1) |
| `GET /api/me/export` | JSON download of everything stored about the user (audited) |
| `DELETE /api/me/data` `{password}` | delete the user's readings, alerts, chat, recommendations, sessions |

## Ground Control (`ground_control`, `admin`)
| Method & path | Purpose |
|---|---|
| `GET /api/crew` | every active astronaut: live mode, alert level, latest reading, `pending_critical` (demo alerts excluded) |
| `GET /api/crew/{id}/summary\|history\|alerts` | derived data for one astronaut (never raw A/V or chat) |
| `POST /api/crew/{id}/alerts/{alert_id}/ack` | acknowledge (`404` if the alert is not that astronaut's) |
| `GET /api/crew/{id}/report/{csv\|pdf}` | incident/summary report (audited) |
| `GET /api/ground/notifications` | in-app notifications (demo ones are labelled `DEMO (synthetic data)`) |

## Administration (`admin`)
| Method & path | Purpose |
|---|---|
| `GET /api/admin/users` · `POST /api/admin/users` `{email, name, role, password?}` | list / create (`201`; response carries a one-time `temporary_password`) |
| `PATCH /api/admin/users/{id}` `{name?, role?, is_active?}` | change role / disable (an admin cannot demote or disable themselves) |
| `POST /api/admin/users/{id}/reset-password` · `POST /api/admin/users/{id}/unlock` | new temporary password / clear lockout |
| `GET /api/admin/audit?limit=200` | audit log |

## Operations
`GET /healthz` (liveness) · `GET /readyz` (database + model status).

## WebSockets (cookie-authenticated; `Origin` must match the host)
Close codes: `4401` not signed in · `4403` role not allowed · `4409` this stream was replaced by a newer one from the same user (one live stream per user) · `1009` message too large.
- `/ws/telemetry` - server → client, 1 Hz JSON for the **caller only**: `ts, mode, epi, state, face{emotion,confidence,probs,source,note}, audio{status,stress,source,note}, physio{hr,hrv,resp,quality,source,reason}, fusion{weights,used,missing,t,agreement}, alert{level,id}, new_alerts[], new_recs[], models, thresholds, bio`.
- `/ws/crew` - Ground Control/admin: compact status of each active astronaut `{type:"crew", id, name, mode, epi, state, alert_level, hr, sources, new_critical[]}`.
- `/ws/stream` - client → server binary: first byte `0x01` + JPEG frame, or `0x02` + little-endian int16 PCM @ 16 kHz mono. Server replies to frames with `{"box":[x,y,w,h]}` (normalised) or `{"box":null}`.
