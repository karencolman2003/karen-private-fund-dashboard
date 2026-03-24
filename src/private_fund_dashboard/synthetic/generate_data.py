"""Generate intentionally messy synthetic LP fund reporting data."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import RAW_DATA_DIR


@dataclass(frozen=True)
class FundSeed:
    """Static seed data for a synthetic fund."""

    fund_id: str
    canonical_name: str
    vintage_year: int
    strategy: str
    region: str
    manager: str
    currency: str
    commitment_total: float
    aliases: list[str]


FUNDS = [
    FundSeed(
        fund_id="FUND-001",
        canonical_name="NorthBridge Capital Partners IV",
        vintage_year=2019,
        strategy="Buyout",
        region="North America",
        manager="NorthBridge Capital",
        currency="USD",
        commitment_total=180_000_000,
        aliases=[
            "NorthBridge Capital Partners IV",
            "NorthBridge Capital IV",
            "North Bridge Capital Partners IV",
        ],
    ),
    FundSeed(
        fund_id="FUND-002",
        canonical_name="Summit Harbor Growth Equity II",
        vintage_year=2020,
        strategy="Growth Equity",
        region="North America",
        manager="Summit Harbor",
        currency="USD",
        commitment_total=220_000_000,
        aliases=[
            "Summit Harbor Growth Equity II",
            "Summit Harbor Growth Eq. II",
            "SummitHarbor Growth Equity Fund II",
        ],
    ),
    FundSeed(
        fund_id="FUND-003",
        canonical_name="Crescent Ridge Secondary Opportunities I",
        vintage_year=2018,
        strategy="Secondaries",
        region="Global",
        manager="Crescent Ridge",
        currency="USD",
        commitment_total=160_000_000,
        aliases=[
            "Crescent Ridge Secondary Opportunities I",
            "Crescent Ridge Secondary Opps I",
            "CrescentRidge Secondary Opportunities Fund I",
        ],
    ),
]

INVESTORS = [
    {"investor_id": "INV-100", "investor_name": "Keystone State Pension", "commitment_share": 0.32},
    {"investor_id": "INV-101", "investor_name": "Harborview Endowment", "commitment_share": 0.24},
    {"investor_id": "INV-102", "investor_name": "Granite Family Office", "commitment_share": 0.19},
    {"investor_id": "INV-103", "investor_name": "Summit County Retirement Plan", "commitment_share": 0.25},
]

QUARTERS = [
    ("2023Q2", date(2023, 6, 30)),
    ("2023Q3", date(2023, 9, 30)),
    ("2023Q4", date(2023, 12, 31)),
    ("2024Q1", date(2024, 3, 31)),
    ("2024Q2", date(2024, 6, 30)),
]

TRANSACTION_TYPE_VARIANTS = {
    "contribution": ["Contrib.", "capital call", "Contribution"],
    "distribution": ["distribution", "Dist.", "Distribution"],
    "fee": ["Mgmt Fee", "fee", "Management Fee"],
    "expense": ["Fund Expense", "expense", "Expense"],
    "recallable_distribution": [
        "Recallable Dist.",
        "recallable distribution",
        "Recallable Distribution",
    ],
}

DATE_VARIANTS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%b %d, %Y",
]


def format_currency(value: float, style: int) -> Any:
    """Return a deliberately inconsistent representation of a currency amount."""
    if style == 0:
        return f"${value:,.2f}"
    if style == 1:
        return f"{value:,.0f}"
    if style == 2:
        return f"({abs(value):,.2f})" if value < 0 else f"{value:,.2f}"
    if style == 3:
        return None
    return value


def format_date(value: date, style: int) -> str:
    """Return a date in one of several inconsistent formats."""
    return value.strftime(DATE_VARIANTS[style % len(DATE_VARIANTS)])


def build_cashflows() -> list[dict[str, Any]]:
    """Create synthetic transaction-level LP cashflows."""
    rows: list[dict[str, Any]] = []
    for fund_index, fund in enumerate(FUNDS):
        for investor_index, investor in enumerate(INVESTORS):
            commitment = fund.commitment_total * investor["commitment_share"] / 10
            for quarter_index, (quarter, quarter_end) in enumerate(QUARTERS):
                contribution = round(commitment * (0.08 + 0.01 * quarter_index), 2)
                distribution = round(commitment * max(0, quarter_index - 1) * 0.03, 2)
                fee = round(commitment * 0.0035, 2)
                expense = round(commitment * 0.0012, 2)
                recallable = round(commitment * 0.01, 2) if quarter_index in {2, 4} else 0.0

                transaction_values = [
                    ("contribution", contribution),
                    ("distribution", distribution),
                    ("fee", fee),
                    ("expense", expense),
                ]
                if recallable:
                    transaction_values.append(("recallable_distribution", recallable))

                for t_index, (txn_type, amount) in enumerate(transaction_values):
                    as_outflow = txn_type in {"contribution", "fee", "expense"}
                    raw_amount = -amount if as_outflow else amount
                    variant_index = (fund_index + investor_index + quarter_index + t_index) % 4
                    rows.append(
                        {
                            "Fund Name" if quarter_index % 2 == 0 else "fund_name": fund.aliases[
                                (quarter_index + investor_index) % len(fund.aliases)
                            ],
                            "InvestorName" if quarter_index % 3 == 0 else "investor_name": investor[
                                "investor_name"
                            ],
                            "Investor ID" if quarter_index % 2 == 0 else "investor_id": investor[
                                "investor_id"
                            ],
                            "Txn Date" if t_index % 2 == 0 else "transaction_date": format_date(
                                quarter_end, variant_index
                            ),
                            "Txn Type" if t_index % 2 == 0 else "transaction_type": TRANSACTION_TYPE_VARIANTS[
                                txn_type
                            ][variant_index % 3],
                            "Amount" if quarter_index % 2 == 0 else "txn_amount": format_currency(
                                raw_amount, variant_index
                            ),
                            "Quarter": quarter,
                            "Commitment" if investor_index % 2 == 0 else "commitment_amt": format_currency(
                                commitment, (variant_index + 1) % 4
                            ),
                            "Notes": "auto-generated synthetic report row",
                        }
                    )
    return rows


def build_nav_snapshots() -> list[dict[str, Any]]:
    """Create synthetic fund-investor NAV snapshots."""
    rows: list[dict[str, Any]] = []
    for fund_index, fund in enumerate(FUNDS):
        for investor_index, investor in enumerate(INVESTORS):
            base_commitment = fund.commitment_total * investor["commitment_share"] / 10
            for quarter_index, (quarter, quarter_end) in enumerate(QUARTERS):
                nav = round(base_commitment * (0.72 + quarter_index * 0.06), 2)
                unfunded = round(max(base_commitment - base_commitment * (0.36 + quarter_index * 0.08), 0), 2)
                rows.append(
                    {
                        "Fund" if fund_index % 2 == 0 else "fund": fund.aliases[
                            (quarter_index + fund_index) % len(fund.aliases)
                        ],
                        "Investor" if investor_index % 2 == 0 else "lp_name": investor["investor_name"],
                        "Snapshot Date" if quarter_index % 2 == 0 else "snapshot_date": format_date(
                            quarter_end, quarter_index
                        ),
                        "NAV" if quarter_index % 2 == 0 else "ending_nav": format_currency(
                            nav, (quarter_index + investor_index) % 4
                        ),
                        "Unfunded Commitment" if quarter_index % 3 == 0 else "unfunded": format_currency(
                            unfunded, (quarter_index + fund_index) % 4
                        ),
                        "Quarter Label": quarter,
                        "Fund ID": fund.fund_id if quarter_index != 1 else None,
                        "Investor ID": investor["investor_id"] if quarter_index != 2 else None,
                    }
                )
    return rows


def build_positions() -> list[dict[str, Any]]:
    """Create synthetic LP position snapshots."""
    rows: list[dict[str, Any]] = []
    for fund in FUNDS:
        for investor in INVESTORS:
            commitment = round(fund.commitment_total * investor["commitment_share"] / 10, 2)
            for quarter_index, (quarter, quarter_end) in enumerate(QUARTERS):
                called_pct = min(0.36 + quarter_index * 0.08, 0.84)
                called_amount = round(commitment * called_pct, 2)
                distributed = round(commitment * max(quarter_index - 1, 0) * 0.03, 2)
                rows.append(
                    {
                        "fund_name": fund.aliases[(quarter_index + 1) % len(fund.aliases)],
                        "investor_name": investor["investor_name"],
                        "quarter_end": format_date(quarter_end, quarter_index),
                        "commitment_amount": format_currency(commitment, quarter_index % 4),
                        "called_capital": format_currency(called_amount, (quarter_index + 1) % 4),
                        "distributed_to_date": format_currency(distributed, (quarter_index + 2) % 4),
                        "quarter": quarter,
                    }
                )
    return rows


def build_portfolio_data() -> list[dict[str, Any]]:
    """Create synthetic portfolio company valuations."""
    companies = [
        ("NovaMed Solutions", "Healthcare", "North America"),
        ("VectorGrid Systems", "Industrial Tech", "North America"),
        ("BlueHarbor Payments", "Fintech", "Europe"),
        ("Asterlane Software", "Enterprise SaaS", "North America"),
        ("Helio Renewables", "Energy Transition", "Global"),
        ("Pinecrest Logistics", "Business Services", "North America"),
    ]
    rows: list[dict[str, Any]] = []
    for fund_index, fund in enumerate(FUNDS):
        for company_index, (name, sector, geography) in enumerate(companies):
            if company_index % len(FUNDS) != fund_index and company_index not in {fund_index, fund_index + 3}:
                continue
            company_id = f"CO-{fund_index + 1:02d}-{company_index + 1:02d}"
            cost_basis = 8_000_000 + (fund_index * 1_200_000) + (company_index * 450_000)
            for quarter_index, (_, quarter_end) in enumerate(QUARTERS):
                fair_value = round(cost_basis * (1.02 + quarter_index * 0.09), 2)
                revenue = round(cost_basis * (0.7 + quarter_index * 0.06), 2)
                ebitda = round(revenue * (0.21 + 0.01 * fund_index), 2)
                rows.append(
                    {
                        "Fund Name" if quarter_index % 2 == 0 else "fund": fund.aliases[
                            quarter_index % len(fund.aliases)
                        ],
                        "Company ID": company_id,
                        "Portfolio Company" if company_index % 2 == 0 else "company_name": name,
                        "Sector": sector,
                        "Geography": geography,
                        "Quarter End": format_date(quarter_end, quarter_index),
                        "Cost Basis" if quarter_index % 2 == 0 else "cost_basis": format_currency(
                            cost_basis, (quarter_index + 1) % 4
                        ),
                        "Fair Value" if quarter_index % 2 == 0 else "fair_value": format_currency(
                            fair_value, (quarter_index + 2) % 4
                        ),
                        "Revenue LTM": format_currency(revenue, (quarter_index + 3) % 4),
                        "EBITDA LTM": format_currency(ebitda, quarter_index % 4),
                    }
                )
    return rows


def write_mixed_files(output_dir: Path) -> None:
    """Write raw synthetic data across CSV and JSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)

    cashflows = pd.DataFrame(build_cashflows())
    nav_snapshots = pd.DataFrame(build_nav_snapshots())
    positions = pd.DataFrame(build_positions())
    portfolio = pd.DataFrame(build_portfolio_data())

    cashflows.iloc[: len(cashflows) // 2].to_csv(output_dir / "lp_cashflows_q_series.csv", index=False)
    cashflows.iloc[len(cashflows) // 2 :].to_json(
        output_dir / "lp_cashflows_supplement.json", orient="records", indent=2
    )
    nav_snapshots.to_csv(output_dir / "nav_snapshots_messy.csv", index=False)
    positions.to_json(output_dir / "position_reports.json", orient="records", indent=2)
    portfolio.to_csv(output_dir / "portfolio_company_marks.csv", index=False)


def main() -> None:
    """Entrypoint for synthetic raw data generation."""
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    write_mixed_files(RAW_DATA_DIR)
    manifest = {
        "generated_files": sorted(path.name for path in RAW_DATA_DIR.iterdir()),
        "fund_count": len(FUNDS),
        "quarter_count": len(QUARTERS),
        "investor_count": len(INVESTORS),
    }
    with open(RAW_DATA_DIR / "manifest.json", "w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)


if __name__ == "__main__":
    main()
