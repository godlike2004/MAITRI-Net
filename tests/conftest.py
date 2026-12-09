import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.auth import security as sec  # noqa: E402
from backend.main import create_app  # noqa: E402

PW = "CorrectHorse123!"
HDR = {"X-Requested-With": "maitri"}     # CSRF header the frontend always sends


@pytest.fixture(autouse=True)
def _reset_limiter():
    sec.login_limiter.reset()
    yield


class Env:
    """A fresh app + SQLite database, with helpers to create users and log them in."""

    def __init__(self, app):
        self.app, self.repo, self.mgr = app, app.state.repo, app.state.manager

    def user(self, email, role="astronaut", name=None, password=PW, must_change=False):
        return self.repo.create_user(email, name or email.split("@")[0].title(), role,
                                     sec.hash_password(password), must_change_password=must_change)

    def client(self, email=None, password=PW, headers=HDR):
        c = TestClient(self.app, headers=headers)      # own cookie jar per client
        if email:
            r = c.post("/api/auth/login", json={"email": email, "password": password})
            assert r.status_code == 200, r.text
        return c


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "test.db"
    app = create_app(f"sqlite:///{db.as_posix()}")
    with TestClient(app):                              # runs lifespan: migrations, loops
        yield Env(app)
    app.state.manager.stop_all()
