# main.py
# ─────────────────────────────────────────────
# Pipeline orchestrator.
# Usage:
#   python main.py                        ← auto-picks the single CSV in input/
#   python main.py customer_data.csv      ← process a specific file
# ─────────────────────────────────────────────

import os

# ── Environment setup ─────────────────────────────────────────────────────────
# MUST be set before any GX / library imports — these are read at import time.
os.environ["GX_ANALYTICS_ENABLED"]        = "false"  # legacy key (GX < 0.17)
os.environ["GX_USAGE_STATISTICS_ENABLED"] = "False"  # current key (GX 0.17+) — stops telemetry connection attempts
os.environ["PYTHONWARNINGS"]              = "ignore"  # suppress DeprecationWarnings at the OS level
os.environ["TZ"]                          = "Asia/Kolkata"  # consistent timestamps across the pipeline

import sys
import warnings

# Scope the filter to great_expectations only — avoids masking warnings from
# our own application code or other libraries we actually want to hear from.
warnings.filterwarnings("ignore", category=UserWarning, module="great_expectations")

from datetime import datetime
from logger_config import get_logger
from ingest   import load_csv
from validate import validate_schema, run_gx_validation, tag_dirty_rows
from report   import save_outputs

logger = get_logger(__name__)


def run_pipeline(filename: str | None = None) -> None:

    logger.info(f"Pipeline started — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # ── STEP 1 : Ingest ───────────────────────────────────────────────────────
    try:
        df_str, df_typed, filepath = load_csv(filename)
    except (FileNotFoundError, ValueError) as exc:
        logger.critical(f"Ingest failed: {exc}")
        sys.exit(1)

    # ── STEP 2 : Schema validation ────────────────────────────────────────────
    if not validate_schema(df_str):
        logger.critical("Pipeline aborted due to schema errors.")
        sys.exit(1)

    # ── STEP 3 : GX validation + row tagging ─────────────────────────────────
    try:
        _gx_results, gx_summary = run_gx_validation(df_str, df_typed)
        df_tagged = tag_dirty_rows(df_str, df_typed)
    except Exception as exc:
        logger.critical(f"Validation step failed: {exc}", exc_info=True)
        sys.exit(1)

    # ── STEP 4 : Save outputs ─────────────────────────────────────────────────
    try:
        paths = save_outputs(df_tagged, filepath, gx_summary)
    except Exception as exc:
        logger.critical(f"Report step failed: {exc}", exc_info=True)
        sys.exit(1)

    # ── Final summary (single source of truth) ────────────────────────────────
    logger.info(
        f"✅ Done — {paths['n_clean']:,} clean / {paths['n_dirty']:,} dirty "
        f"out of {paths['n_total']:,} rows"
    )
    logger.info(f"   Clean CSV   → {paths['clean_csv']}")
    logger.info(f"   Dirty CSV   → {paths['dirty_csv']}")
    logger.info(f"   JSON Report → {paths['json_report']}")


if __name__ == "__main__":
    fname = sys.argv[1] if len(sys.argv) > 1 else None
    run_pipeline(fname)