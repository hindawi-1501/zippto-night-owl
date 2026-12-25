
import pandas as pd
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

orders = pd.read_csv(
    OUTPUT / "cleaned_orders.csv"
)

stores = pd.read_csv(DATA / "stores.csv")

rider_cost = pd.read_csv(
    DATA / "cost_rider_by_hour.csv"
)

with open(DATA / "cost_sheet.json") as f:
    costs = json.load(f)

# 1. Select post-launch orders
orders["created_at_ist"] = pd.to_datetime(
    orders["created_at_ist"]
)

launch = pd.Timestamp("2026-09-28")
end = pd.Timestamp("2026-11-22")

orders = orders[
    (orders["created_at_ist"] >= launch) &
    (orders["created_at_ist"] < end + pd.Timedelta(days=1))
].copy()

orders["date"] = (
    orders["created_at_ist"].dt.normalize()
)

# 2. Add rider costs
orders = orders.merge(
    rider_cost,
    on="hour",
    how="left",
    validate="many_to_one"
)

assert orders["rider_cost_per_order"].notna().all()

# 3. Calculate revenue
orders["net_revenue"] = (
    costs["gross_margin_on_goods"] *
    (orders["gmv"] - orders["discount"])
    + orders["delivery_fee"]
)

# 4. Packaging cost
orders["packaging_cost"] = (
    costs["packaging_cost_per_order"]
)

# 5. Calculate margin before store cost
orders["margin_before_store_cost"] = (
    orders["net_revenue"]
    - orders["rider_cost_per_order"]
    - orders["packaging_cost"]
)

# 6. Create all eligible store-nights
night_stores = stores[
    stores["night_enabled"] == True
].copy()

dates = pd.DataFrame({
    "date": pd.date_range(launch, end, freq="D")
})

store_nights = night_stores.merge(
    dates, how="cross"
)

store_nights["night_store_cost"] = (
    costs["night_store_cost_per_store_per_night_inr"]
)

# 7. Count orders for each store-night
night_orders = orders[
    orders["hour_band"] == "Night"
]

night_counts = (
    night_orders.groupby(["store_id", "date"])
    .size()
    .reset_index(name="night_order_count")
)

store_nights = store_nights.merge(
    night_counts,
    on=["store_id", "date"],
    how="left"
)

store_nights["night_order_count"] = (
    store_nights["night_order_count"]
    .fillna(0).astype(int)
)

# 8. Allocate store cost to orders
store_nights["cost_per_order"] = (
    store_nights["night_store_cost"] /
    store_nights["night_order_count"].replace(0, float("nan"))
)

orders = orders.merge(
    store_nights[
        ["store_id", "date", "cost_per_order"]
    ],
    on=["store_id", "date"],
    how="left",
    validate="many_to_one"
)

orders["allocated_store_cost"] = (
    orders["cost_per_order"].fillna(0)
)

orders.loc[
    orders["hour_band"] == "Day",
    "allocated_store_cost"
] = 0

orders["contribution_margin"] = (
    orders["margin_before_store_cost"]
    - orders["allocated_store_cost"]
)

# 9. Identify store-nights without orders
empty_nights = store_nights[
    store_nights["night_order_count"] == 0
].copy()

empty_cost = empty_nights[
    "night_store_cost"
].sum()

# Validate total operating costs
allocated = orders["allocated_store_cost"].sum()
expected = store_nights["night_store_cost"].sum()

assert abs(allocated + empty_cost - expected) < 0.01

# 10. Night versus day summary
summary = orders.groupby("hour_band").agg(
    total_orders=("order_id", "count"),
    gmv=("gmv", "sum"),
    net_gmv=("net_gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost_per_order", "sum"),
    packaging_cost=("packaging_cost", "sum"),
    store_cost=("allocated_store_cost", "sum"),
    total_margin=("contribution_margin", "sum")
)

summary.loc["Night", "store_cost"] += empty_cost
summary.loc["Night", "total_margin"] -= empty_cost

summary["margin_per_order"] = (
    summary["total_margin"] /
    summary["total_orders"]
)

# 11. City and hour band summary
city_summary = orders.groupby(
    ["city", "hour_band"]
).agg(
    total_orders=("order_id", "count"),
    gmv=("gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost_per_order", "sum"),
    packaging_cost=("packaging_cost", "sum"),
    store_cost=("allocated_store_cost", "sum"),
    total_margin=("contribution_margin", "sum")
)

for city, cost in empty_nights.groupby(
    "city"
)["night_store_cost"].sum().items():

    city_summary.loc[(city, "Night"), "store_cost"] += cost
    city_summary.loc[(city, "Night"), "total_margin"] -= cost

city_summary["margin_per_order"] = (
    city_summary["total_margin"] /
    city_summary["total_orders"]
)

# 12. Hourly profitability
hourly = orders.groupby("hour").agg(
    total_orders=("order_id", "count"),
    gmv=("gmv", "sum"),
    total_margin=("contribution_margin", "sum")
)

hourly["margin_per_order"] = (
    hourly["total_margin"] /
    hourly["total_orders"]
)

# 13. Save results
orders.to_csv(
    OUTPUT / "orders_with_margin.csv", index=False
)

store_nights.to_csv(
    OUTPUT / "store_nights.csv", index=False
)

summary.round(2).to_csv(
    OUTPUT / "unit_economics_summary.csv"
)

city_summary.round(2).to_csv(
    OUTPUT / "city_margin_summary.csv"
)

hourly.round(2).to_csv(
    OUTPUT / "hourly_margin.csv"
)

# 14. Display results
print("\nZIP PTO NIGHT OWL - UNIT ECONOMICS")
print("=" * 55)

print("Post-launch orders:", len(orders))
print("Night-enabled stores:", len(night_stores))
print("Total store-nights:", len(store_nights))
print("Store-nights with no orders:", len(empty_nights))
print("Total night store cost:", expected)

print("\nNIGHT VS DAY")
print(summary.round(2).to_string())

print("\nCITY-WISE MARGIN")
print(city_summary.round(2).to_string())

night_city = city_summary.xs(
    "Night", level="hour_band"
)

worst_city = night_city[
    "margin_per_order"
].idxmin()

print("\nWorst night profitability:", worst_city)

print("\nUNIT ECONOMICS COMPLETED SUCCESSFULLY!")
