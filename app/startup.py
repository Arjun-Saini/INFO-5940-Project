"""Container entry point: get the database ready, then become the Streamlit server."""

from __future__ import annotations

import os
import sys

from pydantic import ValidationError

from app.config import get_settings
from app.db import migrate
from app.db.connection import DatabaseUnavailableError, wait_until_ready
from app.tracing import get_logger

DATABASE_WAIT_S = 30.0


def load_courses() -> None:
    """Load the ingested catalog. U1 replaces this body with the seed.

    Missing data is only a warning, so the rest of the app can still be used. Data that is there
    but invalid must raise, which stops startup.
    """
    get_logger("startup").warning("No course data is loaded. Ingestion is not built yet.")


def prepare() -> int:
    """Returns an exit code. Anything unexpected is raised, which also stops startup."""
    log = get_logger("startup")
    try:
        get_settings()
    except ValidationError as exc:
        # Names and messages only: the values can be secret.
        for error in exc.errors():
            log.error("setting %s: %s", ".".join(map(str, error["loc"])) or "-", error["msg"])
        return 1
    try:
        wait_until_ready(DATABASE_WAIT_S)
    except DatabaseUnavailableError as exc:
        log.error("%s", exc)
        return 1
    log.info("migrations applied: %s", ", ".join(migrate.run()) or "none needed")
    load_courses()
    return 0


def main() -> int:
    if code := prepare():
        return code
    command = [sys.executable, "-m", "streamlit", "run", "app/ui/chat.py"]
    os.execv(command[0], command)  # replaces this process, so stop signals reach Streamlit


if __name__ == "__main__":
    sys.exit(main())
