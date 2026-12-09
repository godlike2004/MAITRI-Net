from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from backend.config import ROOT
from backend.database.models import Base
from backend.database.repo import Repo


def _cfg(url):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migration_up_down_up_matches_models(tmp_path):
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    repo = Repo(url)
    repo.migrate()
    assert set(inspect(repo.engine).get_table_names()) >= set(Base.metadata.tables)   # every model has a table
    command.downgrade(_cfg(url), "base")
    assert set(inspect(repo.engine).get_table_names()) <= {"alembic_version"}
    command.upgrade(_cfg(url), "head")
    assert "users" in inspect(repo.engine).get_table_names()


def test_migration_is_idempotent(tmp_path):
    repo = Repo(f"sqlite:///{(tmp_path / 'i.db').as_posix()}")
    repo.migrate()
    repo.migrate()          # second run is a no-op
    repo.ping()
