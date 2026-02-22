# logger_config.py
# ─────────────────────────────────────────────
# Shared logger for the entire pipeline.
# Call get_logger(__name__) in every module.
# ─────────────────────────────────────────────

import logging
import sys
from pathlib import Path
from datetime import datetime

_initialised = False   # guard: only set up handlers once


def get_logger(name: str, log_dir: str = "output/reports") -> logging.Logger:
    global _initialised

    Path(log_dir).mkdir(parents=True, exist_ok=True)

    if not _initialised:
        log_file = Path(log_dir) / f"pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

        fmt = logging.Formatter(
            fmt="%(asctime)s  [%(levelname)-8s]  %(module)-15s  %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.INFO)       # file: INFO and above only
        file_handler.setFormatter(fmt)

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)    # console: INFO and above only
        console_handler.setFormatter(fmt)

        root = logging.getLogger()
        root.setLevel(logging.INFO)               # global floor: silences any DEBUG not caught below
        root.addHandler(file_handler)
        root.addHandler(console_handler)

        # ── Suppress noisy third-party libraries ──────────────────────────────
        # Each entry is set to ERROR so only genuine failures surface.
        # Child loggers (e.g. great_expectations.datasource.fluent) must be listed
        # explicitly — they can override the parent level independently.
        _QUIET = [
            # GX: top-level catches most noise; children listed separately for
            # loggers that GX initialises with their own level before our code runs
            "great_expectations",                       # GX parent — suite I/O, context init
            "great_expectations.datasource.fluent",     # dynamic_pandas asset registration spam
            "great_expectations.execution_engine",      # TZ / timezone detection spam
            # Pydantic — model validation chatter triggered by GX internals
            "pydantic",
            # Infrastructure libraries pulled in by GX
            "sqlalchemy",           # GX uses SQLAlchemy under the hood
            "alembic",              # DB migration logs triggered by GX
            "urllib3",              # HTTP connection pool chatter
            "requests",             # outbound HTTP (telemetry fallback)
            "filelock",             # lock-file debug spam
            "py.warnings",          # Python DeprecationWarning bridge
        ]
        for lib in _QUIET:
            logging.getLogger(lib).setLevel(logging.ERROR)

        _initialised = True

        # store log path so main.py can reference it if needed
        logging.log_file_path = str(log_file)

    return logging.getLogger(name)