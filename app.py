
import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path
from prepare_data import prepare_data
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🌙",
    layout="wide"
)

st.markdown("""
<style>
[data-testid="stMetric"] {
    border: 1px solid #64748b;
    border-radius: 12px;
    padding: 15px;
}
.block-container {
    padding-top: 2rem;
}
</style>
""", unsafe_allow_html=True)

@st.cache_data
def load_data():

    prepare_data()

    orders = pd.read_csv(
        OUTPUT / "orders_with_margin.csv"
    )

    assignments = pd.read_csv(
        DATA / "experiment_assignment.csv"
    )

    orders = orders.drop(
        columns=["experiment_group"],
        errors="ignore"
    ).merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
        validate="many_to_one"
    )

    orders["created_at_ist"] = pd.to_datetime(
        orders["created_at_ist"]
    )

    orders["launch_week"] = (
        (orders["created_at_ist"].dt.normalize()
         - pd.Timestamp("2026-09-28")).dt.days // 7
    ) + 1

    store_nights = pd.read_csv(
        OUTPUT / "store_nights.csv"
    )

    store_nights["date"] = pd.to_datetime(
        store_nights["date"]
    )

    store_nights["launch_week"] = (
        (store_nights["date"]
         - pd.Timestamp("2026-09-28")).dt.days // 7
    ) + 1

    experiment = pd.read_csv(
        OUTPUT / "experiment_results.csv"
    )

    weekly = pd.read_csv(
        OUTPUT / "weekly_experiment.csv"
    )

    answers = pd.read_csv(
        OUTPUT / "business_answers.csv"
    )

    quality = pd.read_csv(
        OUTPUT / "cleaning_summary.csv"
    )

    balance = pd.read_csv(
        OUTPUT / "randomisation_balance.csv"
    )

    exp_summary = pd.read_csv(
        OUTPUT / "experiment_summary.csv"
    )

    return (
        orders, store_nights, experiment,
        weekly, answers, quality,
        balance, exp_summary
    )

(
    orders, store_nights, experiment,
    weekly, answers, quality,
    balance, exp_summary
) = load_data()

st.title("🌙 Zippto Night Owl")

st.caption(
    "Late-night profitability, customer behaviour "
    "and free-delivery experiment analysis"
)

st.caption(
    "Post-launch period: 28 September – 22 November 2026 | IST"
)

# SIDEBAR FILTERS

st.sidebar.header("Dashboard Filters")

all_cities = sorted(orders["city"].unique())
all_weeks = sorted(orders["launch_week"].unique())
all_groups = sorted(
    orders["experiment_group"].dropna().unique()
)

cities = st.sidebar.multiselect(
    "City",
    all_cities,
    default=all_cities
)

bands = st.sidebar.multiselect(
    "Hour band",
    ["Day", "Night"],
    default=["Day", "Night"]
)

weeks = st.sidebar.multiselect(
    "Post-launch week",
    all_weeks,
    default=all_weeks
)

groups = st.sidebar.multiselect(
    "Experiment group",
    all_groups,
    default=all_groups
)

st.sidebar.markdown("---")
st.sidebar.caption("Night hours: 00:00–03:59 IST")
st.sidebar.caption("Day hours: 04:00–23:59 IST")

filtered = orders[
    orders["city"].isin(cities) &
    orders["hour_band"].isin(bands) &
    orders["launch_week"].isin(weeks) &
    orders["experiment_group"].isin(groups)
].copy()

if filtered.empty:
    st.warning("No orders match the selected filters.")
    st.stop()

# FIXED COSTS FOR ZERO-ORDER STORE-NIGHTS

empty_nights = store_nights[
    (store_nights["night_order_count"] == 0) &
    store_nights["city"].isin(cities) &
    store_nights["launch_week"].isin(weeks)
].copy()

if "Night" not in bands:
    empty_nights = empty_nights.iloc[0:0]

all_groups_selected = set(groups) == set(all_groups)

if not all_groups_selected:
    empty_nights = empty_nights.iloc[0:0]

    st.caption(
        "Group-specific margin uses allocated store costs. "
        "Unallocated zero-order fixed costs are not assigned "
        "to individual experiment groups."
    )

empty_cost = empty_nights["night_store_cost"].sum()

# KPI CALCULATIONS

total_orders = len(filtered)
net_gmv = filtered["net_gmv"].sum()
aov = filtered["gmv"].mean()

total_margin = (
    filtered["contribution_margin"].sum()
    - empty_cost
)

margin_per_order = total_margin / total_orders

on_time = filtered["on_time"].mean() * 100

night = filtered[
    filtered["hour_band"] == "Night"
]

night_customer_counts = night.groupby(
    "customer_id"
).size()

repeat_rate = (
    (night_customer_counts >= 2).mean() * 100
    if len(night_customer_counts) else None
)

refund_rate = (
    filtered["refund_amount"].sum()
    / filtered["gmv"].sum() * 100
    if filtered["gmv"].sum() else 0
)

def money(value):
    return f"₹{value:,.2f}"

# KPI CARDS

c1, c2, c3, c4 = st.columns(4)

c1.metric("Delivered Orders", f"{total_orders:,}")
c2.metric("Net GMV", f"\u20b9{net_gmv/10000000:.2f} Cr", help=money(net_gmv))
c3.metric("Average Order Value", money(aov))
c4.metric("Margin / Order", money(margin_per_order))

c5, c6, c7, c8 = st.columns(4)

c5.metric("Total Contribution", f"\u20b9{total_margin/10000000:.2f} Cr", help=money(total_margin))
c6.metric("On-time Delivery", f"{on_time:.2f}%")

c7.metric(
    "Night Repeat Rate",
    f"{repeat_rate:.2f}%"
    if repeat_rate is not None else "N/A"
)

c8.metric("Refund GMV Rate", f"{refund_rate:.2f}%")

st.divider()

# DASHBOARD TABS

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Overview",
    "City Drill-down",
    "Hourly Analysis",
    "A/B Experiment",
    "Business Answers",
    "Data Quality"
])

# TAB 1: OVERVIEW

with tab1:

    st.subheader("Business Performance")

    band_summary = filtered.groupby(
        "hour_band"
    ).agg(
        orders=("order_id", "count"),
        net_gmv=("net_gmv", "sum"),
        margin=("contribution_margin", "sum"),
        aov=("gmv", "mean")
    ).reset_index()

    band_summary.loc[
        band_summary["hour_band"] == "Night",
        "margin"
    ] -= empty_cost

    band_summary["margin_per_order"] = (
        band_summary["margin"]
        / band_summary["orders"]
    )

    left, right = st.columns(2)

    with left:

        fig = px.pie(
            band_summary,
            names="hour_band",
            values="orders",
            hole=0.55,
            title="Day vs Night Order Share",
            color="hour_band",
            color_discrete_map={
                "Day": "#F59E0B",
                "Night": "#6366F1"
            }
        )

        st.plotly_chart(fig, use_container_width=True)

    with right:
        fig = px.bar(
            band_summary,
            x="hour_band",
            y="margin_per_order",
            color="hour_band",
            title="Contribution Margin per Order",
            text_auto=".2f",
            labels={
                "hour_band": "Delivery Period",
                "margin_per_order": "Margin per Order (₹)"
            },
            color_discrete_map={
                "Day": "#10B981",
                "Night": "#6366F1"
            }
        )
        

        fig.add_hline(y=0)

        st.plotly_chart(fig, use_container_width=True)

    daily = filtered.groupby(
        ["date", "hour_band"]
    ).agg(
        orders=("order_id", "count"),
        net_gmv=("net_gmv", "sum")
    ).reset_index()

    fig = px.line(
        daily,
        x="date",
        y="orders",
        color="hour_band",
        title="Daily Order Trends", labels={"date": "Date", "orders": "Total Orders", "hour_band": "Delivery Period"}
    )

    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(
        band_summary.style.format({
            "orders": "{:,.0f}",
            "net_gmv": "₹{:,.2f}",
            "margin": "₹{:,.2f}",
            "aov": "₹{:,.2f}",
            "margin_per_order": "₹{:,.2f}"
        }).map(
            lambda v: "color: #ef4444" if v < 0
            else "color: #10b981" if v > 0
            else "",
            subset=["margin", "margin_per_order"]
        ),
        column_config={
            "hour_band": "Delivery Period",
            "orders": "Total Orders",
            "net_gmv": "Net GMV (₹)",
            "margin": "Contribution Margin (₹)",
            "aov": "Average Order Value (₹)",
            "margin_per_order": "Margin per Order (₹)"
        },
        use_container_width=True,
        hide_index=True
    )

# TAB 2: CITY DRILL-DOWN

with tab2:

    st.subheader("City-level Profitability")

    city_summary = filtered.groupby(
        ["city", "hour_band"]
    ).agg(
        orders=("order_id", "count"),
        net_gmv=("net_gmv", "sum"),
        margin=("contribution_margin", "sum"),
        aov=("gmv", "mean"),
        on_time=("on_time", "mean")
    ).reset_index()

    for city, cost in empty_nights.groupby(
        "city"
    )["night_store_cost"].sum().items():

        mask = (
            (city_summary["city"] == city) &
            (city_summary["hour_band"] == "Night")
        )

        if mask.any():
            city_summary.loc[mask, "margin"] -= cost
        else:
            city_summary.loc[len(city_summary)] = {
                "city": city,
                "hour_band": "Night",
                "orders": 0,
                "net_gmv": 0,
                "margin": -cost,
                "aov": float("nan"),
                "on_time": float("nan")
            }

    city_summary["margin_per_order"] = (
        city_summary["margin"]
        / city_summary["orders"].replace(0, float("nan"))
    )

    city_summary["on_time"] *= 100

    fig = px.bar(
        city_summary,
        x="city",
        y="margin_per_order",
        color="hour_band",
        barmode="group",
        text_auto=".2f",
        title="City-wise Contribution per Order", labels={"city": "City", "hour_band": "Delivery Period", "margin_per_order": "Margin per Order (Rs.)"}
    )

    fig.add_hline(y=0)

    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(
        city_summary.round(2).rename(columns={"city": "City", "hour_band": "Delivery Period", "orders": "Total Orders", "net_gmv": "Net GMV (Rs.)", "margin": "Contribution Margin (Rs.)", "aov": "Average Order Value (Rs.)", "on_time": "On-time Delivery (%)", "margin_per_order": "Margin per Order (Rs.)"}),
        use_container_width=True,
        hide_index=True
    )

    selected_city = st.selectbox(
        "Select city for detailed analysis",
        sorted(filtered["city"].unique())
    )

    city_data = filtered[
        filtered["city"] == selected_city
    ]

    store_summary = city_data.groupby(
        ["store_id", "hour_band"]
    ).agg(
        orders=("order_id", "count"),
        net_gmv=("net_gmv", "sum"),
        margin=("contribution_margin", "sum")
    ).reset_index()

    city_empty = empty_nights[
        empty_nights["city"] == selected_city
    ]

    for store, cost in city_empty.groupby(
        "store_id"
    )["night_store_cost"].sum().items():

        mask = (
            (store_summary["store_id"] == store) &
            (store_summary["hour_band"] == "Night")
        )

        if mask.any():
            store_summary.loc[mask, "margin"] -= cost
        else:
            store_summary.loc[len(store_summary)] = {
                "store_id": store,
                "hour_band": "Night",
                "orders": 0,
                "net_gmv": 0,
                "margin": -cost
            }

    store_summary["margin_per_order"] = (
        store_summary["margin"]
        / store_summary["orders"].replace(0, float("nan"))
    )

    st.markdown("#### Store-level drill-down")

    st.dataframe(
        store_summary.round(2).rename(columns={"store_id": "Store ID", "hour_band": "Delivery Period", "orders": "Total Orders", "net_gmv": "Net GMV (Rs.)", "margin": "Contribution Margin (Rs.)", "margin_per_order": "Margin per Order (Rs.)"}),
        use_container_width=True,
        hide_index=True
    )

# TAB 3: HOURLY ANALYSIS

with tab3:

    st.subheader("Demand and Profitability by Hour")

    hourly = filtered.groupby("hour").agg(
        orders=("order_id", "count"),
        margin=("contribution_margin", "sum"),
        aov=("gmv", "mean")
    ).reset_index()

    hourly["margin_per_order"] = (
        hourly["margin"] / hourly["orders"]
    )

    hourly["hour_band"] = hourly["hour"].apply(
        lambda h: "Night" if h < 4 else "Day"
    )

    fig = px.bar(
        hourly,
        x="hour",
        y="orders",
        color="hour_band",
        title="Orders by Hour of Day", labels={"hour": "Hour of Day (IST)", "orders": "Total Orders", "hour_band": "Delivery Period"}
    )

    fig.update_xaxes(dtick=1)

    st.plotly_chart(fig, use_container_width=True)

    fig = px.line(
        hourly,
        x="hour",
        y="margin_per_order",
        markers=True,
        title="Allocated Contribution Margin per Order", labels={"hour": "Hour of Day (IST)", "margin_per_order": "Margin per Order (Rs.)"}
    )

    fig.add_hline(y=0)
    fig.update_xaxes(dtick=1)

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "Hourly margin includes allocated store costs. "
        "Zero-order store-night costs cannot be attributed "
        "to an individual order hour."
    )

    heatmap_data = filtered.pivot_table(
        index="city",
        columns="hour",
        values="order_id",
        aggfunc="count",
        fill_value=0
    )

    fig = px.imshow(
        heatmap_data,
        aspect="auto", labels={"x": "Hour of Day (IST)", "y": "City", "color": "Total Orders"},
        color_continuous_scale="Blues",
        title="City × Hour Demand Heatmap"
    )

    st.plotly_chart(fig, use_container_width=True)

# TAB 4: EXPERIMENT

with tab4:

    st.subheader("Free Delivery A/B Experiment")

    st.info(
        "Experiment statistics use the complete randomized "
        "population and all eight post-launch weeks. "
        "Sidebar filters do not change this tab."
    )

    es = exp_summary.iloc[0]

    a, b, c = st.columns(3)

    a.metric(
        "Free Delivery Users",
        f"{int(es['Free users']):,}"
    )

    b.metric(
        "Control Users",
        f"{int(es['Control users']):,}"
    )

    c.metric(
        "Frequency Lift",
        f"{es['Frequency lift (%)']:.2f}%"
    )

    st.write(
        "Sample ratio mismatch p-value:",
        round(es["SRM p-value"], 4)
    )

    st.markdown("#### Statistical Results")

    st.dataframe(
        experiment.style.format({
            "Free delivery": "{:.4f}",
            "Control": "{:.4f}",
            "Difference": "{:.4f}",
            "CI lower": "{:.4f}",
            "CI upper": "{:.4f}",
            "P-value": "{:.3e}",
            "Holm adjusted p-value": "{:.3e}"
        }),
        use_container_width=True,
        hide_index=True
    )

    fig = px.line(
        weekly,
        x="Week",
        y=["Free frequency", "Control frequency"],
        markers=True,
        title="Weekly Night Orders per Assigned User"
    )

    st.plotly_chart(fig, use_container_width=True)

    fig = px.line(
        weekly,
        x="Week",
        y="Lift (%)",
        markers=True,
        title="Novelty Effect: Weekly Frequency Lift"
    )

    fig.add_hline(y=0)

    st.plotly_chart(fig, use_container_width=True)

    st.markdown("#### Randomisation Balance")

    st.dataframe(
        balance.round(6),
        use_container_width=True,
        hide_index=True
    )

    st.warning(
        "Free delivery increases order frequency but "
        "significantly worsens contribution margin. "
        "The frequency benefit also declines over time."
    )

# TAB 5: BUSINESS ANSWERS

with tab5:

    st.subheader("12 Business Questions")

    st.caption(
        "Fixed reference answers using the required "
        "analysis periods, unaffected by sidebar filters."
    )

    for _, row in answers.iterrows():

        with st.expander(
            f"Q{row['Question Number']}: {row['Question']}"
        ):

            st.markdown("**Answer**")
            st.code(str(row["Answer"]), language="text")

            st.markdown("**SQL Query**")
            st.code(str(row["SQL Query"]), language="sql")

    st.download_button(
        "Download Business Answers",
        answers.to_csv(index=False),
        "business_answers.csv",
        "text/csv"
    )

# TAB 6: DATA QUALITY

with tab6:

    st.subheader("Data Cleaning and Validation")

    st.dataframe(
        quality,
        use_container_width=True,
        hide_index=True
    )

    audit = pd.read_csv(
        OUTPUT / "data_quality_report.csv"
    )

    st.dataframe(
        audit,
        use_container_width=True,
        hide_index=True
    )

    st.success(
        "Duplicate removal, timezone normalization, "
        "city standardization and refund reconciliation "
        "completed."
    )

    st.markdown("#### AI Judgment")

    st.write(
        "An initial AI-generated cleaning script compared "
        "duplicate timestamps before timezone conversion. "
        "An assertion exposed the issue. The pipeline was "
        "corrected to normalize timestamps to IST before "
        "duplicate validation."
    )

    st.markdown("#### Metric Definitions")

    st.write("""
    - Night: 00:00 to 03:59 IST.
    - Net GMV: Gross GMV minus linked refunds.
    - AOV: Gross GMV divided by delivered orders.
    - Repeat rate: Night customers with at least two
      night orders divided by unique night customers.
    - Contribution: Net revenue minus rider,
      packaging and night store costs.
    """)

st.divider()

st.markdown("""
<div style="text-align: center; color: gray;">
    <h4><b>🌙 Zippto Night Owl</b></h4>
    <p><i>“Uncovering Insights Beyond Midnight.”</i></p>
    <p>Developed by <b>Pulla Hindawi</b></p>
    <p>Decision Support Dashboard</p>
</div>
""", unsafe_allow_html=True)





