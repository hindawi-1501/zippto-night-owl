
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"
OUTPUT.mkdir(exist_ok=True)

df = pd.read_csv(DATA / "orders.csv")
audit = []

def record(issue, before, after, fix):
    audit.append({
        "Issue": issue,
        "Before": before,
        "After": after,
        "Rows affected": before - after,
        "Fix": fix
    })

raw_count = len(df)
utc_count = int(df["created_at"].str.endswith("Z").sum())

print("ZIP PTO NIGHT OWL - DATA CLEANING")
print("=" * 50)
print("Total raw rows:", raw_count)
print("Raw UTC rows:", utc_count)

# 1. Remove exact duplicates
before = len(df)
df = df.drop_duplicates().copy()
exact_duplicates = before - len(df)

record("Exact duplicates", before, len(df),
       "Removed identical rows")

# 2. Standardize city names
city_map = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad"
}

original_city = df["city"].copy()

df["city"] = (
    df["city"].str.strip()
    .str.lower()
    .map(city_map)
)

assert df["city"].notna().all()

city_changes = int(
    (original_city != df["city"]).sum()
)

record("City spelling issues", city_changes, 0,
       "Standardized city names")

# 3. Convert timestamps to IST BEFORE deduplication
utc_mask = df["created_at"].str.endswith("Z")

df["created_at_ist"] = pd.NaT

df.loc[utc_mask, "created_at_ist"] = (
    pd.to_datetime(
        df.loc[utc_mask, "created_at"],
        utc=True
    )
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)

df.loc[~utc_mask, "created_at_ist"] = (
    pd.to_datetime(
        df.loc[~utc_mask, "created_at"]
    )
)

record("UTC timestamps", int(utc_mask.sum()), 0,
       "Converted UTC timestamps to IST")

# 4. Remove remaining duplicate orders
before = len(df)

key = ["order_id", "status"]

conflicts = df[df.duplicated(key, keep=False)]

ignore_columns = [
    "order_id",
    "status",
    "created_at",
    "source_system"
]

for col in df.columns:
    if col not in ignore_columns:
        assert not (
            conflicts.groupby(key)[col]
            .nunique(dropna=False).gt(1).any()
        ), f"Conflicting duplicate values: {col}"

df = df.drop_duplicates(subset=key).copy()

extra_duplicates = before - len(df)
total_duplicates = exact_duplicates + extra_duplicates

record("Remaining duplicate orders",
       before, len(df),
       "Removed duplicates after city and time normalization")

# 5. Remove test orders
before = len(df)

df = df[
    df["is_test"].astype(str).str.lower() == "false"
].copy()

test_removed = before - len(df)

record("Test orders", before, len(df),
       "Excluded test transactions")

# 6. Process refund records
refunds = df[df["status"] == "REFUNDED"].copy()

refunds["original_order_id"] = (
    refunds["order_id"].str.replace(
        r"-R$", "", regex=True
    )
)

refunds["refund_amount"] = -refunds["gmv"]

refund_totals = refunds.groupby(
    "original_order_id"
)["refund_amount"].sum()

# 7. Keep delivered orders
orders = df[df["status"] == "DELIVERED"].copy()

cancelled_count = int(
    (df["status"] == "CANCELLED").sum()
)

record("Cancelled orders", cancelled_count, 0,
       "Excluded cancelled orders")

record("Separate refund rows", len(refunds), 0,
       "Linked refunds to original delivered orders")

orders["refund_amount"] = (
    orders["order_id"].map(refund_totals).fillna(0)
)

orders["net_gmv"] = (
    orders["gmv"] - orders["refund_amount"]
)

# 8. Create time features
orders["hour"] = orders["created_at_ist"].dt.hour
orders["date"] = orders["created_at_ist"].dt.date

orders["hour_band"] = orders["hour"].apply(
    lambda h: "Night" if 0 <= h < 4 else "Day"
)

orders["since_launch"] = (
    orders["created_at_ist"] >=
    pd.Timestamp("2026-09-28")
)

orders["week"] = (
    (orders["created_at_ist"].dt.normalize()
     - pd.Timestamp("2026-08-03")).dt.days // 7
) + 1

# 9. On-time delivery
orders["on_time"] = (
    orders["delivered_minutes"] <=
    orders["promised_minutes"]
)

# 10. Validation
assert orders["order_id"].is_unique
assert orders["created_at_ist"].notna().all()
assert orders["gmv"].ge(0).all()

unmatched = int(
    (~refunds["original_order_id"]
     .isin(orders["order_id"])).sum()
)

# 11. Save output files
orders.to_csv(
    OUTPUT / "cleaned_orders.csv", index=False
)

refunds.to_csv(
    OUTPUT / "refunds.csv", index=False
)

pd.DataFrame(audit).to_csv(
    OUTPUT / "data_quality_report.csv", index=False
)

summary = {
    "Raw rows": raw_count,
    "Exact duplicates": exact_duplicates,
    "Additional duplicates": extra_duplicates,
    "Total duplicates removed": total_duplicates,
    "Raw UTC rows": utc_count,
    "City spellings corrected": city_changes,
    "Test orders removed": test_removed,
    "Cancelled orders": cancelled_count,
    "Refund records": len(refunds),
    "Unmatched refunds": unmatched,
    "Cleaned delivered orders": len(orders)
}

pd.DataFrame(
    summary.items(), columns=["Metric", "Value"]
).to_csv(
    OUTPUT / "cleaning_summary.csv", index=False
)

print("\nDATA CLEANING SUMMARY")
print("=" * 50)

for key, value in summary.items():
    print(f"{key}: {value}")

print("\nCleaning completed successfully!")
print("Files saved in:", OUTPUT)
