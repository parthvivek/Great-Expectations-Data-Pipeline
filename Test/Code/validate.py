# validate.py
# ─────────────────────────────────────────────
# 1. Schema validation (before GX)
# 2. GX expectation checks
# 3. Row-level dirty detection with failure_reason
# ─────────────────────────────────────────────

import re
import pandas as pd
import great_expectations as gx
from great_expectations.checkpoint import SimpleCheckpoint
from logger_config import get_logger

logger = get_logger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────
SUITE_STR   = "customer_string_suite"
SUITE_TYPED = "customer_typed_suite"

EXPECTED_COLUMNS_ORDERED = [
    "customer_id", "email", "phone", "address",
    "zip", "age", "gender", "acquisition_channel", "joining_date"
]

VALID_CHANNELS = [
    "Organic", "Paid Search", "Social Media", "Email Campaign",
    "Referral", "Direct", "Affiliate", "TV Ad",
    "Influencer", "App Store", "WhatsApp", "Cold Call"
]

TODAY = pd.Timestamp.today().normalize()


# ══════════════════════════════════════════════════════════════════════════════
# 1. SCHEMA VALIDATION
# ══════════════════════════════════════════════════════════════════════════════

def validate_schema(df: pd.DataFrame) -> bool:
    """
    Checks column names, order, casing, and nullability.
    Returns True if safe to continue, False on fatal issues.
    """
    actual_cols  = list(df.columns)
    expected_set = set(EXPECTED_COLUMNS_ORDERED)
    actual_set   = set(actual_cols)
    fatal        = False

    # Missing columns — always fatal, always log
    missing = expected_set - actual_set
    if missing:
        fatal = True
        logger.error(f"MISSING COLUMNS ({len(missing)}): {sorted(missing)}")

    # Extra columns — only log if present
    extra = actual_set - expected_set
    if extra:
        logger.warning(f"EXTRA COLUMNS ({len(extra)}): {sorted(extra)}")

    # Column order — only log if wrong
    present_expected = [c for c in EXPECTED_COLUMNS_ORDERED if c in actual_set]
    present_actual   = [c for c in actual_cols if c in expected_set]
    if present_expected != present_actual:
        fatal = True
        logger.error(
            f"COLUMN ORDER MISMATCH:\n"
            f"         Expected : {present_expected}\n"
            f"         Actual   : {present_actual}"
        )

    # Case mismatches — only log if found
    lower_map = {c.lower(): c for c in actual_cols}
    for exp in EXPECTED_COLUMNS_ORDERED:
        if exp not in actual_set and exp.lower() in lower_map:
            fatal = True
            logger.error(
                f"CASE MISMATCH: expected '{exp}' but found '{lower_map[exp.lower()]}'"
            )

    # Fully null columns — only log if found
    fully_null = [c for c in actual_cols if df[c].isna().all()]
    if fully_null:
        logger.warning(f"FULLY NULL COLUMNS: {fully_null}")

    if fatal:
        logger.error("SCHEMA VALIDATION FAILED ❌ — Fix the input file and re-run.")
    else:
        logger.info("✅ Schema validation passed.")

    return not fatal


# ══════════════════════════════════════════════════════════════════════════════
# 2. GX VALIDATION
# ══════════════════════════════════════════════════════════════════════════════

def run_gx_validation(
    df_str: pd.DataFrame,
    df_typed: pd.DataFrame,
) -> tuple[list, dict]:
    """
    Runs all GX expectations.
    Returns (all_results, summary_dict).
    """
    context = gx.get_context()

    # Datasources
    ds_str   = context.sources.add_or_update_pandas("ds_string")
    ds_typed = context.sources.add_or_update_pandas("ds_typed")

    asset_str   = ds_str.add_dataframe_asset(name="customer_str")
    asset_typed = ds_typed.add_dataframe_asset(name="customer_typed")

    batch_str   = asset_str.build_batch_request(dataframe=df_str)
    batch_typed = asset_typed.build_batch_request(dataframe=df_typed)

    # Suites
    context.add_or_update_expectation_suite(expectation_suite_name=SUITE_STR)
    context.add_or_update_expectation_suite(expectation_suite_name=SUITE_TYPED)

    v = context.get_validator(batch_request=batch_str,   expectation_suite_name=SUITE_STR)
    t = context.get_validator(batch_request=batch_typed, expectation_suite_name=SUITE_TYPED)

    # Table-level
    v.expect_table_row_count_to_equal(value=10_000)
    v.expect_table_columns_to_match_ordered_list(column_list=EXPECTED_COLUMNS_ORDERED)

    # customer_id
    v.expect_column_to_exist("customer_id")
    v.expect_column_values_to_be_unique("customer_id")
    v.expect_column_values_to_not_be_null("customer_id")
    v.expect_column_values_to_match_regex("customer_id", regex=r"^CUST\d{6}$")

    # email
    v.expect_column_to_exist("email")
    v.expect_column_values_to_not_be_null("email", mostly=0.95)
    v.expect_column_values_to_match_regex(
        "email", regex=r"^[\w.+\-]+@[\w\-]+\.[a-zA-Z]{2,}$", mostly=0.90)

    # phone
    v.expect_column_to_exist("phone")
    v.expect_column_values_to_not_be_null("phone", mostly=0.95)
    v.expect_column_values_to_match_regex(
        "phone", regex=r"^\+91\s[6-9]\d{9}$", mostly=0.90)

    # address
    v.expect_column_to_exist("address")
    v.expect_column_values_to_not_be_null("address", mostly=0.90)
    v.expect_column_value_lengths_to_be_between("address", min_value=5, max_value=300, mostly=0.90)
    v.expect_column_values_to_not_match_regex(
        "address",
        regex=r"^(NULL|N/A|n/a|null|TBD|---|#REF!|Address Unknown|Not Provided|123)$",
        mostly=0.90)

    # zip
    v.expect_column_to_exist("zip")
    v.expect_column_values_to_not_be_null("zip", mostly=0.95)
    v.expect_column_values_to_match_regex("zip", regex=r"^[1-9]\d{5}$", mostly=0.90)

    # age
    v.expect_column_to_exist("age")
    v.expect_column_values_to_not_be_null("age", mostly=0.95)
    v.expect_column_values_to_match_regex("age", regex=r"^\d+$", mostly=0.90)
    t.expect_column_values_to_be_between("age", min_value=18, max_value=100, mostly=0.90)

    # gender
    v.expect_column_to_exist("gender")
    v.expect_column_values_to_not_be_null("gender", mostly=0.95)
    v.expect_column_values_to_be_in_set(
        "gender", value_set=["Male", "Female", "Other"], mostly=0.90)

    # acquisition_channel
    v.expect_column_to_exist("acquisition_channel")
    v.expect_column_values_to_not_be_null("acquisition_channel", mostly=0.95)
    v.expect_column_values_to_be_in_set(
        "acquisition_channel", value_set=VALID_CHANNELS, mostly=0.90)

    # joining_date
    v.expect_column_to_exist("joining_date")
    v.expect_column_values_to_not_be_null("joining_date", mostly=0.95)
    v.expect_column_values_to_match_regex(
        "joining_date",
        regex=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$",
        mostly=0.90)
    v.expect_column_values_to_not_match_regex(
        "joining_date", regex=r"^0000-|^9999-|^99/")
    t.expect_column_values_to_be_between(
        "joining_date",
        min_value=pd.Timestamp("2000-01-01"),
        max_value=TODAY,
        mostly=0.90)

    # Save suites
    v.save_expectation_suite(discard_failed_expectations=False)
    t.save_expectation_suite(discard_failed_expectations=False)

    # Run checkpoints
    def _run(name, validator):
        cp = SimpleCheckpoint(name=name, data_context=context, validator=validator)
        return cp.run()

    res_str   = _run("checkpoint_str",   v)
    res_typed = _run("checkpoint_typed", t)

    def _extract(cp_result):
        return list(cp_result.run_results.values())[0]["validation_result"].results

    all_results = _extract(res_str) + _extract(res_typed)

    total       = len(all_results)
    passed      = sum(1 for r in all_results if r.success)
    failed      = total - passed
    quality_pct = round((passed / total) * 100, 1)

    # Log GX summary
    logger.info(f"✅ GX validation complete — {passed}/{total} passed  |  Quality: {quality_pct}%")

    # Only log failed expectations — skip if all passed
    if failed > 0:
        logger.warning(f"❌ {failed} expectation(s) failed:")
        for r in all_results:
            if not r.success:
                col     = r.expectation_config.kwargs.get("column", "TABLE")
                etype   = r.expectation_config.expectation_type
                count   = r.result.get("unexpected_count", "N/A")
                pct     = r.result.get("unexpected_percent")
                pct_s   = f"({round(pct,1)}%)" if pct is not None else ""
                samples = r.result.get("partial_unexpected_list", [])[:5]
                logger.warning(
                    f"  [{col}] {etype} — {count} rows {pct_s}  samples: {samples}"
                )

    # Build HTML docs silently
    context.build_data_docs()

    summary = {
        "total_expectations": total,
        "passed"            : passed,
        "failed"            : failed,
        "quality_score_pct" : quality_pct,
        "failed_details"    : [
            {
                "column"          : r.expectation_config.kwargs.get("column", "TABLE"),
                "expectation_type": r.expectation_config.expectation_type,
                "unexpected_count": r.result.get("unexpected_count"),
                "unexpected_pct"  : r.result.get("unexpected_percent"),
                "sample_values"   : r.result.get("partial_unexpected_list", [])[:5],
            }
            for r in all_results if not r.success
        ]
    }

    return all_results, summary


# ══════════════════════════════════════════════════════════════════════════════
# 3. ROW-LEVEL DIRTY DETECTION  (adds failure_reason column)
# ══════════════════════════════════════════════════════════════════════════════

def _check(condition: pd.Series, label: str) -> pd.Series:
    """Returns label where condition is True (i.e. row is BAD), else empty string."""
    return condition.map(lambda x: label if x else "")


def tag_dirty_rows(df_str: pd.DataFrame, df_typed: pd.DataFrame) -> pd.DataFrame:
    """
    Applies every validation rule row-by-row.
    Adds a 'failure_reason' column listing all failed rules per row.
    Returns the full dataframe with 'failure_reason' appended.
    """
    reasons: list[pd.Series] = []

    # ── customer_id ───────────────────────────────────────────────────────────
    reasons.append(_check(df_str["customer_id"].isna(),
                          "customer_id:null"))
    reasons.append(_check(df_str["customer_id"].duplicated(keep=False),
                          "customer_id:duplicate"))
    reasons.append(_check(
        ~df_str["customer_id"].str.match(r"^CUST\d{6}$", na=False),
        "customer_id:bad_format"))

    # ── email ─────────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["email"].isna(),
                          "email:null"))
    reasons.append(_check(
        df_str["email"].notna() &
        ~df_str["email"].str.match(r"^[\w.+\-]+@[\w\-]+\.[a-zA-Z]{2,}$", na=False),
        "email:bad_format"))

    # ── phone ─────────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["phone"].isna(),
                          "phone:null"))
    reasons.append(_check(
        df_str["phone"].notna() &
        ~df_str["phone"].str.match(r"^\+91\s[6-9]\d{9}$", na=False),
        "phone:bad_format"))

    # ── address ───────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["address"].isna(),
                          "address:null"))
    addr_len = df_str["address"].str.len()
    reasons.append(_check(
        df_str["address"].notna() & ((addr_len < 5) | (addr_len > 300)),
        "address:bad_length"))
    junk = r"^(NULL|N/A|n/a|null|TBD|---|#REF!|Address Unknown|Not Provided|123)$"
    reasons.append(_check(
        df_str["address"].notna() & df_str["address"].str.match(junk, na=False),
        "address:junk_value"))

    # ── zip ───────────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["zip"].isna(),
                          "zip:null"))
    reasons.append(_check(
        df_str["zip"].notna() &
        ~df_str["zip"].str.match(r"^[1-9]\d{5}$", na=False),
        "zip:bad_format"))

    # ── age ───────────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["age"].isna(),
                          "age:null"))
    reasons.append(_check(
        df_str["age"].notna() &
        ~df_str["age"].str.match(r"^\d+$", na=False),
        "age:not_numeric"))
    reasons.append(_check(
        df_typed["age"].notna() &
        ((df_typed["age"] < 18) | (df_typed["age"] > 100)),
        "age:out_of_range[18-100]"))

    # ── gender ────────────────────────────────────────────────────────────────
    reasons.append(_check(df_str["gender"].isna(),
                          "gender:null"))
    reasons.append(_check(
        df_str["gender"].notna() &
        ~df_str["gender"].isin(["Male", "Female", "Other"]),
        "gender:invalid_value"))

    # ── acquisition_channel ───────────────────────────────────────────────────
    reasons.append(_check(df_str["acquisition_channel"].isna(),
                          "acquisition_channel:null"))
    reasons.append(_check(
        df_str["acquisition_channel"].notna() &
        ~df_str["acquisition_channel"].isin(VALID_CHANNELS),
        "acquisition_channel:invalid_value"))

    # ── joining_date ──────────────────────────────────────────────────────────
    reasons.append(_check(df_str["joining_date"].isna(),
                          "joining_date:null"))
    reasons.append(_check(
        df_str["joining_date"].notna() &
        ~df_str["joining_date"].str.match(
            r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", na=False),
        "joining_date:bad_format"))
    garbage = r"^0000-|^9999-|^99/"
    reasons.append(_check(
        df_str["joining_date"].notna() &
        df_str["joining_date"].str.match(garbage, na=False),
        "joining_date:garbage_value"))
    reasons.append(_check(
        df_typed["joining_date"].notna() &
        ((df_typed["joining_date"] < pd.Timestamp("2000-01-01")) |
         (df_typed["joining_date"] > TODAY)),
        "joining_date:out_of_range"))

    # ── Combine all reasons into one column ───────────────────────────────────
    df_out = df_str.copy()
    df_out["failure_reason"] = (
        pd.concat(reasons, axis=1)
        .apply(lambda row: " | ".join(r for r in row if r), axis=1)
    )

    return df_out