from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from app.core.db import session_factory

logger = logging.getLogger("geoagent.migrate")
BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def upgrade_database() -> None:
    settings = get_settings()
    if settings.is_sqlite:
        Path(settings.database_url.split("///", 1)[1]).parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(), "head")


def bootstrap_admin() -> None:
    """Crée le premier administrateur depuis BOOTSTRAP_ADMIN_EMAIL / _PASSWORD (si définis)."""
    from app.core.security import hash_password
    from app.models import User

    s = get_settings()
    if not (s.bootstrap_admin_email and s.bootstrap_admin_password):
        return
    db = session_factory()()
    try:
        email = s.bootstrap_admin_email.lower()
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            db.add(User(email=email, full_name="Administrateur", role="admin",
                        password_hash=hash_password(s.bootstrap_admin_password)))
            logger.info("Administrateur initial créé.")
        elif user.role != "admin":
            user.role = "admin"
        db.commit()
    finally:
        db.close()
