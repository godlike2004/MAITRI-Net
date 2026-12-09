"""Initial administrator creation (first run only)."""
import logging

from backend.auth import security as sec
from backend.config import settings

log = logging.getLogger("maitri.auth")


def create_admin(repo, email, password, name="Administrator", must_change=False):
    email = email.lower().strip()
    if not sec.valid_email(email):
        raise ValueError("Invalid admin email address.")
    problem = sec.password_problem(password, email)
    if problem:
        raise ValueError(problem)
    if repo.get_user_by_email(email):
        raise ValueError("A user with this email already exists.")
    return repo.create_user(email, name, "admin", sec.hash_password(password), must_change_password=must_change)


def bootstrap_admin(repo):
    """Create the admin from MAITRI_ADMIN_EMAIL / MAITRI_ADMIN_PASSWORD if the database has no users."""
    if repo.count_users() > 0:
        return None
    if not (settings.admin_email and settings.admin_password):
        log.warning("No users exist. Create the first admin with: python scripts/create_admin.py")
        return None
    user = create_admin(repo, settings.admin_email, settings.admin_password, settings.admin_name)
    repo.audit("bootstrap_admin", user["id"])
    log.warning("Bootstrap admin %s created. Remove MAITRI_ADMIN_PASSWORD from the environment now.", user["email"])
    return user
