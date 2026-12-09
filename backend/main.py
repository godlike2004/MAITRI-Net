"""MAITRI FastAPI application factory (production web app).

Run:  python -m uvicorn backend.main:app --port 8000      (Docker: see docker-compose.yml)
"""
import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api import admin, crew, me, monitor, realtime
from backend.auth import routes as auth_routes
from backend.auth.bootstrap import bootstrap_admin
from backend.config import ROOT, settings
from backend.core.hub import ModelHub
from backend.core.manager import PipelineManager
from backend.database.repo import Repo

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        out = dict(ts=round(record.created, 3), level=record.levelname, logger=record.name, msg=record.getMessage())
        for k in ("request_id", "method", "path", "status", "ms"):
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out)


def setup_logging():
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(logging.INFO)
    for noisy in ("alembic", "httpx", "httpcore", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True     # replaced by request logging below


access_log = logging.getLogger("maitri.access")


def create_app(database_url=None) -> FastAPI:
    setup_logging()
    repo = Repo(database_url)
    hub = ModelHub()
    manager = PipelineManager(repo, hub)

    @asynccontextmanager
    async def lifespan(app):
        settings.validate_for_runtime()
        await asyncio.to_thread(repo.migrate)
        await asyncio.to_thread(bootstrap_admin, repo)
        asyncio.get_running_loop().run_in_executor(None, hub.chat.ollama_available, True)   # LLM warm-up
        tasks = [asyncio.create_task(realtime.telemetry_loop(app)), asyncio.create_task(realtime.maintenance_loop(app))]
        yield
        for t in tasks:
            t.cancel()
        manager.stop_all()

    app = FastAPI(title="MAITRI-Net API", version="2.0", lifespan=lifespan,
                  docs_url=None if settings.is_production else "/docs",
                  redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json")
    app.state.repo, app.state.hub, app.state.manager = repo, hub, manager
    app.state.sockets = realtime.Sockets()

    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-Requested-With"])

    @app.middleware("http")
    async def guard(request: Request, call_next):
        rid, t0, path = uuid.uuid4().hex[:12], time.time(), request.url.path
        if path.startswith("/api/") and request.method in UNSAFE:
            if request.headers.get("x-requested-with") != "maitri":      # CSRF defence (with SameSite=Strict)
                return JSONResponse({"detail": "CSRF check failed"}, status_code=403)
            cl = request.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) > settings.max_request_bytes:
                return JSONResponse({"detail": "Request too large"}, status_code=413)
        try:
            response = await call_next(request)
        except Exception:
            access_log.exception("unhandled error", extra=dict(request_id=rid, method=request.method, path=path))
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        h = response.headers
        h["X-Request-ID"] = rid
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
        h["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                        "script-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; "
                                        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        if settings.cookie_secure:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if path not in ("/healthz",):
            access_log.info("request", extra=dict(request_id=rid, method=request.method, path=path,
                                                   status=response.status_code, ms=int((time.time() - t0) * 1000)))
        return response

    app.include_router(auth_routes.router)
    app.include_router(monitor.router)
    app.include_router(me.router)
    app.include_router(crew.router)
    app.include_router(admin.router)
    app.include_router(realtime.router)

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz():
        try:
            repo.ping()
        except Exception:
            return JSONResponse({"status": "database unavailable"}, status_code=503)
        return {"status": "ready", "face_model": hub.face_model.available}

    # Serve the built dashboard when present (local runs). In Docker the Caddy proxy serves it instead.
    dist = ROOT / "frontend" / "dist"
    if dist.exists() and os.getenv("MAITRI_SERVE_FRONTEND", "1") != "0":
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith(("api/", "ws/")):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            f = dist / path
            resp = FileResponse(f if path and f.is_file() else dist / "index.html")
            resp.headers["Cache-Control"] = "no-store" if not path.startswith("assets/") else "public, max-age=31536000"
            return resp

    return app


app = create_app()
