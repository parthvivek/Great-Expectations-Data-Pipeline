# """
# Great Expectations - Customer Data Validation
# =============================================
# Dataset : customer_data_10000.csv
# GX Version: 0.18.x  (pip install great-expectations==0.18.15)
# Run     : python gx_customer_validation.py
# """

import great_expectations as gx
from great_expectations.checkpoint import SimpleCheckpoint
import pandas as pd
import json
from datetime import datetime

# ── Suite names defined here (no circular import) ─────────────────────────────
SUITE_STR   = "customer_string_suite"
SUITE_TYPED = "customer_typed_suite"

# ── 0. Load CSV ────────────────────────────────────────────────────────────────
CSV_PATH = "customer_data_10000.csv"

# Load everything as str first for string-based checks
df_str = pd.read_csv(CSV_PATH, dtype=str)

# Also load a properly typed version for numeric/date range checks
df_typed = pd.read_csv(CSV_PATH, dtype=str)
df_typed["age"]          = pd.to_numeric(df_typed["age"], errors="coerce")          # non-numeric → NaN
df_typed["joining_date"] = pd.to_datetime(df_typed["joining_date"], errors="coerce") # bad dates  → NaT

print(f"✅ Loaded {len(df_str):,} rows from {CSV_PATH}\n")

# Quick manual checks (outside GX) that need numeric types
valid_ages   = df_typed["age"].dropna()
out_of_range = ((valid_ages < 18) | (valid_ages > 100)).sum()
print(f"  ⚠️  Age out-of-range [18-100]  : {out_of_range:,} rows")

valid_dates  = df_typed["joining_date"].dropna()
future_dates = (valid_dates > pd.Timestamp.today()).sum()
print(f"  ⚠️  Future / invalid dates     : {future_dates:,} rows\n")

# ── 1. Initialise GX Data Context ─────────────────────────────────────────────
context = gx.get_context()

# ── 2. Two datasources:
#        ds_str   → string dataframe  (regex / null / set checks)
#        ds_typed → typed dataframe   (numeric range check for age & date range)
# ──────────────────────────────────────────────────────────────────────────────
ds_str   = context.sources.add_or_update_pandas("ds_string")   # ← single assignment (duplicate removed)
ds_typed = context.sources.add_or_update_pandas("ds_typed")

# FIX: use add_dataframe_asset (not add_or_update_dataframe_asset)
asset_str   = ds_str.add_dataframe_asset(name="customer_str")
asset_typed = ds_typed.add_dataframe_asset(name="customer_typed")

batch_str   = asset_str.build_batch_request(dataframe=df_str)
batch_typed = asset_typed.build_batch_request(dataframe=df_typed)

# ── 3. Expectation Suites ──────────────────────────────────────────────────────
context.add_or_update_expectation_suite(expectation_suite_name=SUITE_STR)
context.add_or_update_expectation_suite(expectation_suite_name=SUITE_TYPED)

v = context.get_validator(batch_request=batch_str,   expectation_suite_name=SUITE_STR)
t = context.get_validator(batch_request=batch_typed, expectation_suite_name=SUITE_TYPED)

print("📋 Defining expectations...\n")

# ══════════════════════════════════════════════════════════════════════════════
# TABLE-LEVEL  (string validator)
# ══════════════════════════════════════════════════════════════════════════════

v.expect_table_row_count_to_equal(value=10_000)

v.expect_table_columns_to_match_ordered_list(column_list=[
    "customer_id", "email", "phone", "address",
    "zip", "age", "gender", "acquisition_channel", "joining_date"
])

# ══════════════════════════════════════════════════════════════════════════════
# CUSTOMER_ID
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("customer_id")
v.expect_column_values_to_be_unique("customer_id")
v.expect_column_values_to_not_be_null("customer_id")
v.expect_column_values_to_match_regex(
    column="customer_id",
    regex=r"^CUST\d{6}$",
    meta={"note": "Pattern: CUSTxxxxxx"}
)

# ══════════════════════════════════════════════════════════════════════════════
# EMAIL
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("email")
v.expect_column_values_to_not_be_null("email", mostly=0.95)
v.expect_column_values_to_match_regex(
    column="email",
    regex=r"^[\w.+\-]+@[\w\-]+\.[a-zA-Z]{2,}$",
    mostly=0.90,
    meta={"note": "Standard email format"}
)

# ══════════════════════════════════════════════════════════════════════════════
# PHONE
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("phone")
v.expect_column_values_to_not_be_null("phone", mostly=0.95)
v.expect_column_values_to_match_regex(
    column="phone",
    regex=r"^\+91\s[6-9]\d{9}$",
    mostly=0.90,
    meta={"note": "Indian mobile: +91 9XXXXXXXXX"}
)

# ══════════════════════════════════════════════════════════════════════════════
# ADDRESS
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("address")
v.expect_column_values_to_not_be_null("address", mostly=0.90)
v.expect_column_value_lengths_to_be_between(
    column="address", min_value=5, max_value=300, mostly=0.90
)
v.expect_column_values_to_not_match_regex(
    column="address",
    regex=r"^(NULL|N/A|n/a|null|TBD|---|#REF!|Address Unknown|Not Provided|123)$",
    mostly=0.90,
    meta={"note": "Reject known junk placeholders"}
)

# ══════════════════════════════════════════════════════════════════════════════
# ZIP
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("zip")
v.expect_column_values_to_not_be_null("zip", mostly=0.95)
v.expect_column_values_to_match_regex(
    column="zip",
    regex=r"^[1-9]\d{5}$",
    mostly=0.90,
    meta={"note": "Indian PIN: 6 digits, non-zero start"}
)

# ══════════════════════════════════════════════════════════════════════════════
# AGE  — string checks on v, numeric range on t (typed validator)
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("age")
v.expect_column_values_to_not_be_null("age", mostly=0.95)
v.expect_column_values_to_match_regex(
    column="age",
    regex=r"^\d+$",
    mostly=0.90,
    meta={"note": "Age must be a whole number string"}
)

# Range check on TYPED dataframe — age is now float64 (NaN for non-numeric)
t.expect_column_values_to_be_between(
    column="age",
    min_value=18,
    max_value=100,
    mostly=0.90,
    meta={"note": "Valid age: 18-100"}
)

# ══════════════════════════════════════════════════════════════════════════════
# GENDER
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("gender")
v.expect_column_values_to_not_be_null("gender", mostly=0.95)
v.expect_column_values_to_be_in_set(
    column="gender",
    value_set=["Male", "Female", "Other"],
    mostly=0.90,
    meta={"note": "Reject M, F, male, FEMALE, NULL etc."}
)

# ══════════════════════════════════════════════════════════════════════════════
# ACQUISITION_CHANNEL
# ══════════════════════════════════════════════════════════════════════════════

VALID_CHANNELS = [
    "Organic", "Paid Search", "Social Media", "Email Campaign",
    "Referral", "Direct", "Affiliate", "TV Ad",
    "Influencer", "App Store", "WhatsApp", "Cold Call"
]

v.expect_column_to_exist("acquisition_channel")
v.expect_column_values_to_not_be_null("acquisition_channel", mostly=0.95)
v.expect_column_values_to_be_in_set(
    column="acquisition_channel",
    value_set=VALID_CHANNELS,
    mostly=0.90,
    meta={"note": "Only 12 known channels allowed"}
)

# ══════════════════════════════════════════════════════════════════════════════
# JOINING_DATE — format via regex on v, range via typed datetime on t
# ══════════════════════════════════════════════════════════════════════════════

v.expect_column_to_exist("joining_date")
v.expect_column_values_to_not_be_null("joining_date", mostly=0.95)
v.expect_column_values_to_match_regex(
    column="joining_date",
    regex=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$",
    mostly=0.90,
    meta={"note": "ISO date format YYYY-MM-DD"}
)
v.expect_column_values_to_not_match_regex(
    column="joining_date",
    regex=r"^0000-|^9999-|^99/",
    meta={"note": "Reject garbage date strings"}
)

# Date range check on TYPED dataframe — joining_date is now datetime64
TODAY = pd.Timestamp.today().normalize()
t.expect_column_values_to_be_between(
    column="joining_date",
    min_value=pd.Timestamp("2000-01-01"),
    max_value=TODAY,
    mostly=0.90,
    meta={"note": f"Date must be 2000-01-01 to {TODAY.date()}"}
)

# ── 4. Save both suites ────────────────────────────────────────────────────────
v.save_expectation_suite(discard_failed_expectations=False)
t.save_expectation_suite(discard_failed_expectations=False)
print("✅ Expectation suites saved!\n")

# ── 5. Run Validation on both validators ──────────────────────────────────────
print("🚀 Running validation...\n")

def run_checkpoint(name, validator):
    cp = SimpleCheckpoint(name=name, data_context=context, validator=validator)
    return cp.run()

result_str   = run_checkpoint("checkpoint_str",   v)
result_typed = run_checkpoint("checkpoint_typed", t)

# ── 6. Collect all results ─────────────────────────────────────────────────────
def extract_results(checkpoint_result):
    return list(checkpoint_result.run_results.values())[0]["validation_result"].results

all_results = extract_results(result_str) + extract_results(result_typed)

total       = len(all_results)
passed      = sum(1 for r in all_results if r.success)
failed      = total - passed
quality_pct = round((passed / total) * 100, 1)

# ── 7. Print Summary ───────────────────────────────────────────────────────────
print("=" * 60)
print("  VALIDATION SUMMARY")
print("=" * 60)
print(f"  Total Expectations : {total}")
print(f"  ✅ Passed          : {passed}")
print(f"  ❌ Failed          : {failed}")
print(f"  📊 Quality Score   : {quality_pct}%")
print("=" * 60)

if failed > 0:
    print("\n🔴 FAILED EXPECTATIONS:\n")
    for r in all_results:
        if not r.success:
            col     = r.expectation_config.kwargs.get("column", "TABLE")
            etype   = r.expectation_config.expectation_type
            count   = r.result.get("unexpected_count", "N/A")
            pct     = r.result.get("unexpected_percent")
            pct_s   = f"({round(pct,1)}%)" if pct is not None else ""
            samples = r.result.get("partial_unexpected_list", [])[:6]
            print(f"  Column  : {col}")
            print(f"  Rule    : {etype}")
            print(f"  Failing : {count} rows {pct_s}")
            if samples:
                print(f"  Samples : {samples}")
            print()

# ── 8. Build HTML Data Docs ────────────────────────────────────────────────────
context.build_data_docs()
print("📄 HTML Data Docs generated!")
print("   Open: great_expectations/uncommitted/data_docs/local_site/index.html\n")

# ── 9. Export JSON summary ─────────────────────────────────────────────────────
output = {
    "run_time"          : datetime.now().isoformat(),
    "dataset"           : CSV_PATH,
    "total_rows"        : len(df_str),
    "total_expectations": total,
    "passed"            : passed,
    "failed"            : failed,
    "quality_score_pct" : quality_pct,
    "failed_details": [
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

with open(f"gx_validation_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json", "w") as f:
    json.dump(output, f, indent=2, default=str)   # default=str handles Timestamps in JSON

print("💾 Results saved to gx_validation_results.json")
print("\nDone! ✨")