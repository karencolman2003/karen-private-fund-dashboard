"""Streamlit LP portal dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ..analytics.metrics import build_fund_metrics
from ..config import PROCESSED_DATA_DIR


def load_table(name: str) -> pd.DataFrame:
    """Load a processed parquet table."""
    path = PROCESSED_DATA_DIR / f"{name}.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


def format_currency(value: float | None) -> str:
    """Format currency for the UI."""
    if value is None or pd.isna(value):
        return "-"
    return f"${value:,.0f}"


def format_multiple(value: float | None) -> str:
    """Format PE multiple metrics."""
    if value is None or pd.isna(value):
        return "-"
    return f"{value:.2f}x"


def build_time_series(cashflows: pd.DataFrame, nav_snapshots: pd.DataFrame) -> pd.DataFrame:
    """Prepare chart-ready quarterly time series."""
    flow_summary = (
        cashflows.assign(abs_amount=cashflows["amount"].abs())
        .groupby(["quarter", "transaction_type"], as_index=False)["abs_amount"]
        .sum()
    )
    nav_summary = nav_snapshots.groupby("quarter", as_index=False)["nav"].sum()
    pivot = flow_summary.pivot(index="quarter", columns="transaction_type", values="abs_amount").reset_index()
    merged = pivot.merge(nav_summary, on="quarter", how="outer").fillna(0)
    ordered_quarters = sorted(merged["quarter"].dropna().tolist())
    merged["quarter"] = pd.Categorical(merged["quarter"], categories=ordered_quarters, ordered=True)
    return merged.sort_values("quarter")


def main() -> None:
    """Render the Streamlit dashboard."""
    st.set_page_config(page_title="Private Fund Dashboard", layout="wide")
    st.markdown(
        """
        <style>
        .stApp {
            background: linear-gradient(180deg, #f5f2eb 0%, #ffffff 28%, #f6f8fb 100%);
            color: #16202a;
        }
        .block-container {
            padding-top: 2rem;
            padding-bottom: 2rem;
            max-width: 1350px;
        }
        [data-testid="stMetricValue"] {
            color: #103b5c;
        }
        .portal-title {
            font-size: 2.2rem;
            font-weight: 700;
            letter-spacing: -0.02em;
        }
        .portal-subtitle {
            color: #4a6072;
            margin-bottom: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    funds = load_table("funds")
    cashflows = load_table("cashflows")
    nav_snapshots = load_table("nav_snapshots")
    positions = load_table("fund_investor_positions")
    companies = load_table("portfolio_companies")
    valuations = load_table("company_valuations")
    quality = load_table("data_quality_summary")

    st.markdown('<div class="portal-title">LP Quarterly Fund Portal</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="portal-subtitle">Synthetic private equity reporting with normalized holdings, cash flows, and performance analytics.</div>',
        unsafe_allow_html=True,
    )

    if funds.empty:
        st.warning("Processed parquet files were not found. Run the data generator and ingestion pipeline first.")
        return

    metrics_df = build_fund_metrics(funds, cashflows, nav_snapshots, positions)
    fund_options = funds.set_index("fund_id")["fund_name"].to_dict()
    selected_fund = st.sidebar.selectbox(
        "Select Fund",
        options=list(fund_options.keys()),
        format_func=lambda value: fund_options[value],
    )

    fund_metrics = metrics_df[metrics_df["fund_id"] == selected_fund].iloc[0]
    fund_cashflows = cashflows[cashflows["fund_id"] == selected_fund].copy()
    fund_nav = nav_snapshots[nav_snapshots["fund_id"] == selected_fund].copy()
    fund_companies = companies[companies["fund_id"] == selected_fund].copy()
    fund_valuations = valuations[valuations["fund_id"] == selected_fund].copy()
    time_series = build_time_series(fund_cashflows, fund_nav)

    card_columns = st.columns(6)
    card_columns[0].metric("TVPI", format_multiple(fund_metrics["tvpi"]))
    card_columns[1].metric("DPI", format_multiple(fund_metrics["dpi"]))
    card_columns[2].metric("RVPI", format_multiple(fund_metrics["rvpi"]))
    card_columns[3].metric("IRR", f"{fund_metrics['irr']:.1%}" if pd.notna(fund_metrics["irr"]) else "-")
    card_columns[4].metric("Called %", f"{fund_metrics['called_capital_pct']:.1%}")
    card_columns[5].metric("Unfunded", format_currency(fund_metrics["unfunded_commitment"]))

    chart_left, chart_right = st.columns((1.35, 1))

    with chart_left:
        st.subheader("Quarterly Fund Activity")
        activity_df = time_series.melt(
            id_vars="quarter",
            value_vars=[column for column in ["contribution", "distribution", "fee", "expense", "recallable_distribution", "nav"] if column in time_series.columns],
            var_name="series",
            value_name="amount",
        )
        fig = px.line(
            activity_df,
            x="quarter",
            y="amount",
            color="series",
            markers=True,
            color_discrete_sequence=["#143d59", "#1f7a8c", "#bf6c3b", "#8d99ae", "#4d908e", "#c0a062"],
        )
        fig.update_layout(
            template="plotly_white",
            legend_title_text="Metric",
            margin=dict(l=10, r=10, t=10, b=10),
            yaxis_title="USD",
            xaxis_title="Quarter",
        )
        st.plotly_chart(fig, use_container_width=True)

    with chart_right:
        st.subheader("Fund Multiples")
        multiples_df = pd.DataFrame(
            {
                "metric": ["TVPI", "DPI", "RVPI"],
                "value": [fund_metrics["tvpi"], fund_metrics["dpi"], fund_metrics["rvpi"]],
            }
        )
        bar_fig = px.bar(
            multiples_df,
            x="metric",
            y="value",
            color="metric",
            color_discrete_sequence=["#143d59", "#1f7a8c", "#c0a062"],
        )
        bar_fig.update_layout(
            template="plotly_white",
            showlegend=False,
            margin=dict(l=10, r=10, t=10, b=10),
            yaxis_title="Multiple",
            xaxis_title="",
        )
        st.plotly_chart(bar_fig, use_container_width=True)

    st.subheader("Portfolio Companies")
    latest_marks = (
        fund_valuations.sort_values("quarter_end")
        .groupby("company_id", as_index=False)
        .tail(1)
        .merge(fund_companies, on=["company_id", "fund_id"], how="left")
        .sort_values("fair_value", ascending=False)
    )
    display_columns = ["company_name", "sector", "geography", "cost_basis", "fair_value", "revenue_ltm", "ebitda_ltm", "quarter_end"]
    st.dataframe(
        latest_marks[display_columns].rename(
            columns={
                "company_name": "Company",
                "sector": "Sector",
                "geography": "Geography",
                "cost_basis": "Cost Basis",
                "fair_value": "Fair Value",
                "revenue_ltm": "Revenue LTM",
                "ebitda_ltm": "EBITDA LTM",
                "quarter_end": "Quarter End",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

    quality_left, quality_right = st.columns((1, 1))
    with quality_left:
        st.subheader("Validation Summary")
        st.dataframe(quality, use_container_width=True, hide_index=True)
    with quality_right:
        st.subheader("Latest NAV by Quarter")
        nav_fig = px.area(
            fund_nav.groupby("quarter", as_index=False)["nav"].sum().sort_values("quarter"),
            x="quarter",
            y="nav",
            color_discrete_sequence=["#143d59"],
        )
        nav_fig.update_layout(
            template="plotly_white",
            showlegend=False,
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis_title="Quarter",
            yaxis_title="NAV",
        )
        st.plotly_chart(nav_fig, use_container_width=True)
