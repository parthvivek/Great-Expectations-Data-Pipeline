# ingest.py
# ─────────────────────────────────────────────
# Finds and loads a single CSV from input/.
# Returns (df_str, df_typed, filepath) or raises.
# ─────────────────────────────────────────────

import pandas as pd
from pathlib import Path
from logger_config import get_logger

logger = get_logger(__name__)

INPUT_DIR = Path("input")


def find_csv(filename: str | None = None) -> Path:
    """
    If filename is given → look for that exact file in input/.
    If None             → pick the single CSV in input/ (error if 0 or >1).
    """
    INPUT_DIR.mkdir(parents=True, exist_ok=True)

    if filename:
        path = INPUT_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path.resolve()}")
        return path

    csv_files = list(INPUT_DIR.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in '{INPUT_DIR.resolve()}'")
    if len(csv_files) > 1:
        names = [f.name for f in csv_files]
        raise ValueError(
            f"Multiple CSVs found in '{INPUT_DIR}': {names}\n"
            f"Pass a filename explicitly: ingest.load_csv('your_file.csv')"
        )
    return csv_files[0]


def load_csv(filename: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame, Path]:
    """
    Loads and returns:
      df_str   — all columns as strings  (for regex / null / set checks)
      df_typed — age as float64, joining_date as datetime64  (for range checks)
      filepath — Path of the loaded file
    """
    filepath = find_csv(filename)

    try:
        df_str = pd.read_csv(filepath, dtype=str)
    except Exception as exc:
        logger.critical(f"Failed to read '{filepath}': {exc}")
        raise

    if df_str.empty:
        raise ValueError(f"'{filepath.name}' loaded with 0 rows — nothing to process.")

    logger.info(f"✅ Loaded {len(df_str):,} rows from '{filepath.name}'")

    # Build typed copy
    df_typed = df_str.copy()
    df_typed["age"]          = pd.to_numeric(df_typed["age"], errors="coerce")
    df_typed["joining_date"] = pd.to_datetime(df_typed["joining_date"], errors="coerce")

    # Pre-check stats — only warn when issues are actually found
    valid_ages   = df_typed["age"].dropna()
    out_of_range = int(((valid_ages < 18) | (valid_ages > 100)).sum())
    if out_of_range > 0:
        logger.warning(f"Pre-check | Age out-of-range [18-100]  : {out_of_range:,} rows")

    valid_dates  = df_typed["joining_date"].dropna()
    future_dates = int((valid_dates > pd.Timestamp.today()).sum())
    if future_dates > 0:
        logger.warning(f"Pre-check | Future / invalid dates     : {future_dates:,} rows")

    unparseable = int(df_typed["joining_date"].isna().sum() - df_str["joining_date"].isna().sum())
    if unparseable > 0:
        logger.warning(f"Pre-check | Unparseable date strings   : {unparseable:,} rows → NaT")

    return df_str, df_typed, filepath