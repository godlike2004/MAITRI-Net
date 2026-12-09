"""Create an administrator account (first run, or recovery if every admin is locked out).

    python scripts/create_admin.py                      # prompts for email / name / password
    docker compose exec backend python scripts/create_admin.py

Uses MAITRI_DATABASE_URL, so it targets the same database as the server. Runs migrations first."""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.auth.bootstrap import create_admin  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.database.repo import Repo  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--name", default="Administrator")
    a = ap.parse_args()
    email = a.email or input("Admin email: ").strip()
    pw = getpass.getpass("Password (min. %d characters): " % settings.min_password_length)
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    repo = Repo(settings.database_url)
    repo.migrate()
    try:
        user = create_admin(repo, email, pw, a.name)
    except ValueError as e:
        sys.exit(f"Not created: {e}")
    repo.audit("admin_created_cli", user["id"])
    print(f"Administrator {user['email']} created. Sign in and create the astronaut / Ground Control accounts.")


if __name__ == "__main__":
    main()
