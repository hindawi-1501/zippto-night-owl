
import pandas as pd
import numpy as np
from scipy import stats
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

orders = pd.read_csv(
    OUTPUT / "orders_with_margin.csv"
)

cleaned = pd.read_csv(
    OUTPUT / "cleaned_orders.csv"
)

assignments = pd.read_csv(
    DATA / "experiment_assignment.csv"
)

assert assignments["customer_id"].is_unique

assert set(assignments["experiment_group"]) == {
    "free_delivery", "control"
}

print("=" * 60)
print("ZIP PTO NIGHT OWL - EXPERIMENT ANALYSIS")
print("=" * 60)

# 1. Randomisation check
group_counts = assignments[
    "experiment_group"
].value_counts()

chi2, srm_p = stats.chisquare(
    group_counts.values
)

print("\nRANDOMISATION CHECK")
print(group_counts.to_string())
print("Sample ratio mismatch p-value:", round(srm_p, 6))

# 2. Pre-launch balance check
cleaned["created_at_ist"] = pd.to_datetime(
    cleaned["created_at_ist"]
)

pre = cleaned[
    cleaned["created_at_ist"] <
    pd.Timestamp("2026-09-28")
]

baseline = pre.groupby("customer_id").agg(
    baseline_orders=("order_id", "count"),
    baseline_gmv=("gmv", "sum")
).reset_index()

balance = assignments.merge(
    baseline, on="customer_id", how="left"
)

baseline_columns = [
    "baseline_orders", "baseline_gmv"
]

balance[baseline_columns] = (
    balance[baseline_columns].fillna(0)
)

balance_results = []

for metric in baseline_columns:

    a = balance.loc[
        balance["experiment_group"] == "free_delivery",
        metric
    ]

    b = balance.loc[
        balance["experiment_group"] == "control",
        metric
    ]

    test = stats.ttest_ind(
        a, b, equal_var=False
    )

    pooled_sd = np.sqrt(
        (a.var() + b.var()) / 2
    )

    smd = (
        (a.mean() - b.mean()) / pooled_sd
        if pooled_sd > 0 else 0
    )

    balance_results.append({
        "Metric": metric,
        "Free delivery": a.mean(),
        "Control": b.mean(),
        "SMD": smd,
        "P-value": test.pvalue
    })

balance_report = pd.DataFrame(balance_results)

print("\nPRE-LAUNCH BALANCE")
print(balance_report.round(6).to_string(index=False))

# 3. Select night orders
night = orders[
    orders["hour_band"] == "Night"
].copy()

assert night["customer_id"].isin(
    assignments["customer_id"]
).all()

# 4. Aggregate at customer level
customer_metrics = night.groupby(
    "customer_id"
).agg(
    night_orders=("order_id", "count"),
    total_gmv=("gmv", "sum"),
    total_margin=("contribution_margin", "sum")
).reset_index()

users = assignments.merge(
    customer_metrics,
    on="customer_id",
    how="left"
)

metrics = [
    "night_orders",
    "total_gmv",
    "total_margin"
]

users[metrics] = users[metrics].fillna(0)

users["converted"] = (
    users["night_orders"] > 0
).astype(int)

free = users[
    users["experiment_group"] == "free_delivery"
].copy()

control = users[
    users["experiment_group"] == "control"
].copy()

# 5. Mean difference and Welch confidence interval
def compare_means(name, a, b, scale=1):

    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)

    mean_a = a.mean()
    mean_b = b.mean()

    diff = mean_a - mean_b

    v1 = a.var(ddof=1) / len(a)
    v2 = b.var(ddof=1) / len(b)

    se = np.sqrt(v1 + v2)

    if se == 0:
        low = high = diff
        p = 1.0 if diff == 0 else 0.0
    else:
        df = (v1 + v2)**2 / (
            v1**2 / (len(a) - 1) +
            v2**2 / (len(b) - 1)
        )

        critical = stats.t.ppf(0.975, df)

        low = diff - critical * se
        high = diff + critical * se

        p = 2 * stats.t.sf(
            abs(diff / se), df
        )

    return {
        "Metric": name,
        "Free delivery": mean_a * scale,
        "Control": mean_b * scale,
        "Difference": diff * scale,
        "CI lower": low * scale,
        "CI upper": high * scale,
        "P-value": p
    }

results = []

# 6. Conversion
results.append(compare_means(
    "Conversion (%)",
    free["converted"],
    control["converted"],
    scale=100
))

# 7. Frequency
results.append(compare_means(
    "Night orders per assigned user",
    free["night_orders"],
    control["night_orders"]
))

# 8. Margin per assigned user
results.append(compare_means(
    "Margin per assigned user (INR)",
    free["total_margin"],
    control["total_margin"]
))

# 9. Ratio metrics using user-level delta method
def ratio_estimate(group, numerator):

    x = group[numerator].to_numpy(dtype=float)
    y = group["night_orders"].to_numpy(dtype=float)

    ratio = x.sum() / y.sum()

    influence = (
        x - ratio * y
    ) / y.mean()

    variance = (
        influence.var(ddof=1) / len(group)
    )

    return ratio, variance

def compare_ratios(name, numerator):

    a, va = ratio_estimate(free, numerator)
    b, vb = ratio_estimate(control, numerator)

    diff = a - b
    se = np.sqrt(va + vb)

    p = (
        2 * stats.norm.sf(abs(diff / se))
        if se > 0 else 1.0
    )

    return {
        "Metric": name,
        "Free delivery": a,
        "Control": b,
        "Difference": diff,
        "CI lower": diff - 1.96 * se,
        "CI upper": diff + 1.96 * se,
        "P-value": p
    }

# 10. AOV and margin per order
results.append(compare_ratios(
    "Average order value (INR)",
    "total_gmv"
))

results.append(compare_ratios(
    "Margin per night order (INR)",
    "total_margin"
))

experiment = pd.DataFrame(results)

experiment["Significant at 5%"] = (
    experiment["P-value"] < 0.05
)

# Holm adjustment for multiple comparisons
pvalues = experiment["P-value"].to_numpy()
order = np.argsort(pvalues)

adjusted = np.empty(len(pvalues))

running_max = 0

for rank, idx in enumerate(order):

    value = (len(pvalues) - rank) * pvalues[idx]

    running_max = max(running_max, value)

    adjusted[idx] = min(1, running_max)

experiment["Holm adjusted p-value"] = adjusted

# 11. Frequency lift
free_frequency = free["night_orders"].mean()
control_frequency = control["night_orders"].mean()

lift = (
    free_frequency / control_frequency - 1
) * 100

# 12. Weekly novelty effect
night["created_at_ist"] = pd.to_datetime(
    night["created_at_ist"]
)

night["launch_week"] = (
    (night["created_at_ist"].dt.normalize()
     - pd.Timestamp("2026-09-28")).dt.days // 7
) + 1

night = night.drop(
    columns=["experiment_group"],
    errors="ignore"
).merge(
    assignments[["customer_id", "experiment_group"]],
    on="customer_id",
    how="left",
    validate="many_to_one"
)

weekly_results = []

for week in range(1, 9):

    week_orders = night[
        night["launch_week"] == week
    ]

    counts = week_orders.groupby(
        "customer_id"
    ).size()

    a = free["customer_id"].map(
        counts
    ).fillna(0)

    b = control["customer_id"].map(
        counts
    ).fillna(0)

    result = compare_means(
        "Weekly frequency", a, b
    )

    weekly_results.append({
        "Week": week,
        "Free frequency": a.mean(),
        "Control frequency": b.mean(),
        "Lift (%)": (
            (a.mean() / b.mean() - 1) * 100
            if b.mean() > 0 else np.nan
        ),
        "Difference": result["Difference"],
        "CI lower": result["CI lower"],
        "CI upper": result["CI upper"],
        "P-value": result["P-value"]
    })

weekly = pd.DataFrame(weekly_results)

# 13. Compare early and late experiment effects
early = night[
    night["launch_week"] <= 4
].groupby("customer_id").size()

late = night[
    night["launch_week"] > 4
].groupby("customer_id").size()

users["early_frequency"] = (
    users["customer_id"].map(early).fillna(0) / 4
)

users["late_frequency"] = (
    users["customer_id"].map(late).fillna(0) / 4
)

users["frequency_change"] = (
    users["late_frequency"] -
    users["early_frequency"]
)

novelty = compare_means(
    "Late minus early weekly frequency effect",
    users.loc[
        users["experiment_group"] == "free_delivery",
        "frequency_change"
    ],
    users.loc[
        users["experiment_group"] == "control",
        "frequency_change"
    ]
)

# 14. Save all results
experiment.to_csv(
    OUTPUT / "experiment_results.csv",
    index=False
)

balance_report.to_csv(
    OUTPUT / "randomisation_balance.csv",
    index=False
)

weekly.to_csv(
    OUTPUT / "weekly_experiment.csv",
    index=False
)

pd.DataFrame([novelty]).to_csv(
    OUTPUT / "novelty_test.csv",
    index=False
)

users.to_csv(
    OUTPUT / "experiment_user_metrics.csv",
    index=False
)

pd.DataFrame([{
    "Free users": len(free),
    "Control users": len(control),
    "SRM p-value": srm_p,
    "Frequency lift (%)": lift
}]).to_csv(
    OUTPUT / "experiment_summary.csv",
    index=False
)

# 15. Display results
print("\nEXPERIMENT RESULTS")
print(experiment.round(6).to_string(index=False))

print("\nFrequency lift:", round(lift, 2), "%")

print("\nWEEKLY NOVELTY EFFECT")
print(weekly.round(6).to_string(index=False))

print("\nEARLY VS LATE EFFECT")
print(pd.DataFrame([novelty]).round(6).to_string(index=False))

print("\nEXPERIMENT ANALYSIS COMPLETED SUCCESSFULLY!")
