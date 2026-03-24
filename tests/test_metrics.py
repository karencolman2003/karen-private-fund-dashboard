"""Tests for PE performance metrics."""

import pandas as pd

from private_fund_dashboard.analytics.metrics import compute_performance_metrics, xirr


def test_xirr_returns_positive_rate_for_simple_cashflows() -> None:
    result = xirr(
        [-100.0, 40.0, 90.0],
        ["2023-01-01", "2023-12-31", "2024-12-31"],
    )
    assert result is not None
    assert result > 0


def test_compute_performance_metrics_uses_latest_nav() -> None:
    cashflows = pd.DataFrame(
        [
            {"transaction_type": "contribution", "amount": -100.0, "transaction_date": "2023-01-01"},
            {"transaction_type": "distribution", "amount": 30.0, "transaction_date": "2023-12-31"},
        ]
    )
    nav = pd.DataFrame(
        [
            {"snapshot_date": "2023-12-31", "nav": 80.0},
            {"snapshot_date": "2024-03-31", "nav": 90.0},
        ]
    )
    positions = pd.DataFrame(
        [
            {
                "quarter_end": "2024-03-31",
                "commitment_amount": 150.0,
                "called_capital": 100.0,
                "unfunded_commitment": 50.0,
            }
        ]
    )
    result = compute_performance_metrics(cashflows, nav, positions)
    assert round(result["tvpi"], 2) == 1.20
    assert round(result["dpi"], 2) == 0.30
    assert round(result["rvpi"], 2) == 0.90
    assert round(result["called_capital_pct"], 2) == 0.67
    assert result["unfunded_commitment"] == 50.0
