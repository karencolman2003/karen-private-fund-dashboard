"""Private equity performance metric calculations."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

import numpy as np
import pandas as pd


def xirr(cashflows: Iterable[float], dates: Iterable[str], guess: float = 0.12) -> float | None:
    """Compute XIRR via Newton-Raphson on irregular cashflows."""
    values = list(cashflows)
    parsed_dates = [datetime.fromisoformat(str(value)).date() for value in dates]
    if len(values) < 2 or min(values) >= 0 or max(values) <= 0:
        return None

    base_date = parsed_dates[0]
    day_offsets = np.array([(current - base_date).days / 365.25 for current in parsed_dates], dtype=float)

    rate = guess
    for _ in range(100):
        denominators = np.power(1.0 + rate, day_offsets)
        f_value = np.sum(np.array(values) / denominators)
        derivative = np.sum((-day_offsets * np.array(values)) / np.power(1.0 + rate, day_offsets + 1))
        if abs(derivative) < 1e-10:
            return None
        next_rate = rate - (f_value / derivative)
        if abs(next_rate - rate) < 1e-7:
            return float(next_rate)
        rate = next_rate
        if rate <= -0.9999:
            return None
    return None


def latest_nav(nav_snapshots: pd.DataFrame) -> float:
    """Return the latest NAV value from snapshots."""
    ordered = nav_snapshots.sort_values("snapshot_date")
    return float(ordered.iloc[-1]["nav"]) if not ordered.empty else 0.0


def compute_performance_metrics(
    cashflows: pd.DataFrame,
    nav_snapshots: pd.DataFrame,
    positions: pd.DataFrame,
) -> dict[str, float | None]:
    """Compute fund-level PE metrics from normalized inputs."""
    contributions = -cashflows.loc[
        cashflows["transaction_type"].isin(["contribution", "fee", "expense"]), "amount"
    ].sum()
    distributions = cashflows.loc[
        cashflows["transaction_type"].isin(["distribution", "recallable_distribution"]), "amount"
    ].sum()
    nav = latest_nav(nav_snapshots)
    paid_in_capital = float(contributions) if contributions else 0.0
    dpi = float(distributions / paid_in_capital) if paid_in_capital else 0.0
    rvpi = float(nav / paid_in_capital) if paid_in_capital else 0.0
    tvpi = float((distributions + nav) / paid_in_capital) if paid_in_capital else 0.0

    latest_position = positions.sort_values("quarter_end").iloc[-1] if not positions.empty else None
    commitment = float(latest_position["commitment_amount"]) if latest_position is not None else 0.0
    called_capital = float(latest_position["called_capital"]) if latest_position is not None else 0.0
    unfunded_commitment = (
        float(latest_position["unfunded_commitment"])
        if latest_position is not None and pd.notna(latest_position["unfunded_commitment"])
        else max(commitment - called_capital, 0.0)
    )
    called_capital_pct = float(called_capital / commitment) if commitment else 0.0

    irr_cashflows = cashflows.sort_values("transaction_date").copy()
    irr_values = irr_cashflows["amount"].tolist()
    irr_dates = irr_cashflows["transaction_date"].tolist()
    if nav and not nav_snapshots.empty:
        latest_snapshot = nav_snapshots.sort_values("snapshot_date").iloc[-1]
        irr_values.append(nav)
        irr_dates.append(latest_snapshot["snapshot_date"])
    irr = xirr(irr_values, irr_dates) if nav and irr_dates else None

    return {
        "paid_in_capital": float(paid_in_capital),
        "distributed_capital": float(distributions),
        "latest_nav": float(nav),
        "tvpi": tvpi,
        "dpi": dpi,
        "rvpi": rvpi,
        "irr": irr,
        "called_capital_pct": called_capital_pct,
        "unfunded_commitment": unfunded_commitment,
    }


def build_fund_metrics(
    funds: pd.DataFrame,
    cashflows: pd.DataFrame,
    nav_snapshots: pd.DataFrame,
    positions: pd.DataFrame,
) -> pd.DataFrame:
    """Compute metrics for each fund."""
    rows = []
    for _, fund in funds.iterrows():
        fund_id = fund["fund_id"]
        metrics = compute_performance_metrics(
            cashflows[cashflows["fund_id"] == fund_id],
            nav_snapshots[nav_snapshots["fund_id"] == fund_id],
            positions[positions["fund_id"] == fund_id],
        )
        rows.append({"fund_id": fund_id, "fund_name": fund["fund_name"], **metrics})
    return pd.DataFrame(rows)
