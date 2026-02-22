# report.py
# ─────────────────────────────────────────────
# Splits tagged dataframe into clean / dirty CSVs.
# Saves JSON summary report.
# ─────────────────────────────────────────────

import json
import pandas as pd
from pathlib import Path
from datetime import datetime
from logger_config import get_logger

logger = get_logger(__name__)

OUTPUT_CLEAN   = Path("output/clean")
OUTPUT_DIRTY   = Path("output/dirty")
OUTPUT_REPORTS = Path("output/reports")


def save_outputs(
    df_tagged : pd.DataFrame,
    source_file: Path,
    gx_summary : dict,
) -> dict:
    """
    Splits df_tagged into clean / dirty CSVs.
    Writes a JSON summary report.
    Returns a dict with output file paths.
    """
    # ── Create output directories ─────────────────────────────────────────────
    for d in [OUTPUT_CLEAN, OUTPUT_DIRTY, OUTPUT_REPORTS]:
        d.mkdir(parents=True, exist_ok=True)

    stem      = source_file.stem
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ── Split clean / dirty ───────────────────────────────────────────────────
    mask_dirty = df_tagged["failure_reason"] != ""
    df_clean   = df_tagged[~mask_dirty].drop(columns=["failure_reason"])
    df_dirty   = df_tagged[mask_dirty]                            # keep failure_reason

    n_total = len(df_tagged)
    n_clean = len(df_clean)
    n_dirty = len(df_dirty)

    # ── Save clean CSV ────────────────────────────────────────────────────────
    clean_path = OUTPUT_CLEAN / f"{stem}_clean_{timestamp}.csv"
    df_clean.to_csv(clean_path, index=False)

    # ── Save dirty CSV ────────────────────────────────────────────────────────
    dirty_path = OUTPUT_DIRTY / f"{stem}_dirty_{timestamp}.csv"
    df_dirty.to_csv(dirty_path, index=False)

    # ── Top failure reasons — only log if dirty rows exist ────────────────────
    if n_dirty > 0:
        all_reasons = (
            df_dirty["failure_reason"]
            .str.split(" | ")
            .explode()
            .str.strip()
            .value_counts()
            .head(10)
            .to_dict()
        )
        logger.warning(f"🔴 {n_dirty:,} dirty rows ({round(n_dirty/n_total*100,1)}%) — top failure reasons:")
        for reason, count in all_reasons.items():
            logger.warning(f"    {reason:<45} : {count:,} rows")
    else:
        all_reasons = {}
        logger.info("🎉 No dirty rows found!")

    # ── JSON summary ──────────────────────────────────────────────────────────
    json_path = OUTPUT_REPORTS / f"{stem}_report_{timestamp}.json"
    report = {
        "run_time"            : datetime.now().isoformat(),
        "source_file"         : str(source_file),
        "total_rows"          : n_total,
        "clean_rows"          : n_clean,
        "dirty_rows"          : n_dirty,
        "clean_pct"           : round(n_clean / n_total * 100, 1),
        "dirty_pct"           : round(n_dirty / n_total * 100, 1),
        "clean_csv"           : str(clean_path),
        "dirty_csv"           : str(dirty_path),
        "top_failure_reasons" : all_reasons,
        "gx_summary"          : gx_summary,
    }

    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, default=str)

    return {
        "clean_csv"  : str(clean_path),
        "dirty_csv"  : str(dirty_path),
        "json_report": str(json_path),
        "n_clean"    : n_clean,
        "n_dirty"    : n_dirty,
        "n_total"    : n_total,
    }