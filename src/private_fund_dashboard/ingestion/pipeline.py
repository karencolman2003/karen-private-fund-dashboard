"""Ingest, validate, normalize, and persist processed LP reporting datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError

from ..config import PROCESSED_DATA_DIR, RAW_DATA_DIR
from ..synthetic.generate_data import FUNDS, INVESTORS
from ..utils.logging_utils import configure_logger
from .cleaning import (
    normalize_columns,
    null_safe_string,
    parse_currency,
    parse_date,
    standardize_fund_name,
    standardize_transaction_type,
)
from .schemas import (
    CashflowRecord,
    CompanyValuationRecord,
    FundInvestorPositionRecord,
    FundRecord,
    InvestorRecord,
    NavSnapshotRecord,
    PortfolioCompanyRecord,
)


LOGGER = configure_logger("private_fund_dashboard.ingestion")


def load_raw_files(raw_dir: Path) -> list[tuple[Path, pd.DataFrame]]:
    """Load all CSV and JSON files from the raw directory."""
    datasets: list[tuple[Path, pd.DataFrame]] = []
    for path in sorted(raw_dir.iterdir()):
        if path.suffix == ".csv":
            datasets.append((path, pd.read_csv(path)))
        elif path.suffix == ".json":
            with open(path, "r", encoding="utf-8") as file:
                payload = json.load(file)
            if isinstance(payload, list):
                datasets.append((path, pd.DataFrame(payload)))
    return datasets


def build_reference_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create normalized fund and investor reference tables."""
    funds = pd.DataFrame(
        [
            FundRecord(
                fund_id=fund.fund_id,
                fund_name=fund.canonical_name,
                manager_name=fund.manager,
                vintage_year=fund.vintage_year,
                strategy=fund.strategy,
                region=fund.region,
                currency=fund.currency,
            ).model_dump()
            for fund in FUNDS
        ]
    )
    investor_records = []
    for investor in INVESTORS:
        investor_records.append(
            InvestorRecord(
                investor_id=investor["investor_id"],
                investor_name=investor["investor_name"],
            ).model_dump()
        )
    investors = pd.DataFrame(investor_records)
    return funds, investors


def build_lookup_maps() -> tuple[dict[str, str], dict[str, str]]:
    """Return canonical lookup maps for funds and investors."""
    fund_lookup: dict[str, str] = {}
    for fund in FUNDS:
        for alias in fund.aliases:
            fund_lookup[alias.lower()] = fund.fund_id
        fund_lookup[fund.canonical_name.lower()] = fund.fund_id

    investor_lookup = {investor["investor_name"].lower(): investor["investor_id"] for investor in INVESTORS}
    return fund_lookup, investor_lookup


def validate_record(model_cls: Any, record: dict[str, Any], source: str) -> dict[str, Any] | None:
    """Validate a single normalized record and log rejects."""
    try:
        return model_cls(**record).model_dump()
    except ValidationError as exc:
        LOGGER.warning("Rejected row from %s: %s | record=%s", source, exc.errors(), record)
        return None


def transform_cashflows(frame: pd.DataFrame, fund_lookup: dict[str, str], investor_lookup: dict[str, str], source: str) -> list[dict[str, Any]]:
    """Normalize transaction-level cashflow records."""
    records: list[dict[str, Any]] = []
    cleaned = normalize_columns(frame)
    for index, row in cleaned.iterrows():
        if "transaction_type" not in cleaned.columns or "amount" not in cleaned.columns:
            continue
        fund_name = standardize_fund_name(row.get("fund_name"))
        investor_name = null_safe_string(row.get("investor_name"))
        transaction_type = standardize_transaction_type(row.get("transaction_type"))
        transaction_date = parse_date(row.get("transaction_date"))
        amount = parse_currency(row.get("amount"))
        if not all([fund_name, investor_name, transaction_type, transaction_date]) or amount is None:
            LOGGER.warning("Validation issue in %s row %s: missing key fields", source, index)
            continue
        fund_id = fund_lookup.get(fund_name.lower())
        investor_id = null_safe_string(row.get("investor_id")) or investor_lookup.get(investor_name.lower())
        if not fund_id or not investor_id:
            LOGGER.warning("Rejected row from %s row %s: unresolved identifiers", source, index)
            continue
        record = {
            "cashflow_id": f"CF-{fund_id}-{investor_id}-{index}",
            "fund_id": fund_id,
            "investor_id": investor_id,
            "transaction_date": transaction_date,
            "quarter": null_safe_string(row.get("quarter")) or pd.Period(transaction_date, freq="Q").strftime("%YQ%q"),
            "transaction_type": transaction_type,
            "amount": float(amount),
        }
        validated = validate_record(CashflowRecord, record, source)
        if validated:
            records.append(validated)
    return records


def transform_nav(frame: pd.DataFrame, fund_lookup: dict[str, str], investor_lookup: dict[str, str], source: str) -> list[dict[str, Any]]:
    """Normalize NAV snapshots."""
    records: list[dict[str, Any]] = []
    cleaned = normalize_columns(frame)
    for index, row in cleaned.iterrows():
        if "nav" not in cleaned.columns:
            continue
        fund_name = standardize_fund_name(row.get("fund_name"))
        investor_name = null_safe_string(row.get("investor_name"))
        snapshot_date = parse_date(row.get("snapshot_date"))
        nav = parse_currency(row.get("nav"))
        if not all([fund_name, investor_name, snapshot_date]) or nav is None:
            LOGGER.warning("Validation issue in %s row %s: invalid NAV fields", source, index)
            continue
        fund_id = null_safe_string(row.get("fund_id")) or fund_lookup.get(fund_name.lower())
        investor_id = null_safe_string(row.get("investor_id")) or investor_lookup.get(investor_name.lower())
        if not fund_id or not investor_id:
            LOGGER.warning("Rejected NAV row from %s row %s: unresolved identifiers", source, index)
            continue
        record = {
            "nav_id": f"NAV-{fund_id}-{investor_id}-{index}",
            "fund_id": fund_id,
            "investor_id": investor_id,
            "snapshot_date": snapshot_date,
            "quarter": null_safe_string(row.get("quarter")) or null_safe_string(row.get("quarter_label")) or pd.Period(snapshot_date, freq="Q").strftime("%YQ%q"),
            "nav": float(nav),
            "unfunded_commitment": parse_currency(row.get("unfunded_commitment")),
        }
        validated = validate_record(NavSnapshotRecord, record, source)
        if validated:
            records.append(validated)
    return records


def transform_positions(frame: pd.DataFrame, fund_lookup: dict[str, str], investor_lookup: dict[str, str], nav_records: pd.DataFrame, source: str) -> list[dict[str, Any]]:
    """Normalize fund-investor position snapshots."""
    records: list[dict[str, Any]] = []
    cleaned = normalize_columns(frame)
    nav_lookup = {
        (row["fund_id"], row["investor_id"], row["quarter"]): row["unfunded_commitment"]
        for _, row in nav_records.iterrows()
    }
    for index, row in cleaned.iterrows():
        fund_name = standardize_fund_name(row.get("fund_name"))
        investor_name = null_safe_string(row.get("investor_name"))
        quarter_end = parse_date(row.get("quarter_end"))
        commitment = parse_currency(row.get("commitment_amount"))
        called = parse_currency(row.get("called_capital"))
        distributed = parse_currency(row.get("distributed_to_date"))
        quarter = null_safe_string(row.get("quarter"))
        if not all([fund_name, investor_name, quarter_end, quarter]) or None in {commitment, called, distributed}:
            LOGGER.warning("Validation issue in %s row %s: invalid position fields", source, index)
            continue
        fund_id = fund_lookup.get(fund_name.lower())
        investor_id = investor_lookup.get(investor_name.lower())
        if not fund_id or not investor_id:
            LOGGER.warning("Rejected position row from %s row %s: unresolved identifiers", source, index)
            continue
        record = {
            "position_id": f"POS-{fund_id}-{investor_id}-{index}",
            "fund_id": fund_id,
            "investor_id": investor_id,
            "quarter_end": quarter_end,
            "commitment_amount": float(commitment),
            "called_capital": float(called),
            "distributed_to_date": float(distributed),
            "unfunded_commitment": nav_lookup.get((fund_id, investor_id, quarter)),
        }
        validated = validate_record(FundInvestorPositionRecord, record, source)
        if validated:
            records.append(validated)
    return records


def transform_portfolio(frame: pd.DataFrame, fund_lookup: dict[str, str], source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Normalize portfolio companies and valuation snapshots."""
    cleaned = normalize_columns(frame)
    companies: dict[str, dict[str, Any]] = {}
    valuations: list[dict[str, Any]] = []
    for index, row in cleaned.iterrows():
        fund_name = standardize_fund_name(row.get("fund_name"))
        company_id = null_safe_string(row.get("company_id"))
        company_name = null_safe_string(row.get("company_name"))
        quarter_end = parse_date(row.get("quarter_end"))
        cost_basis = parse_currency(row.get("cost_basis"))
        fair_value = parse_currency(row.get("fair_value"))
        if not all([fund_name, company_id, company_name, quarter_end]) or None in {cost_basis, fair_value}:
            LOGGER.warning("Validation issue in %s row %s: invalid company fields", source, index)
            continue
        fund_id = fund_lookup.get(fund_name.lower())
        if not fund_id:
            LOGGER.warning("Rejected company row from %s row %s: unresolved fund", source, index)
            continue
        companies[company_id] = {
            "company_id": company_id,
            "fund_id": fund_id,
            "company_name": company_name,
            "sector": null_safe_string(row.get("sector")) or "Unknown",
            "geography": null_safe_string(row.get("geography")) or "Unknown",
        }
        valuation_record = {
            "valuation_id": f"VAL-{company_id}-{index}",
            "company_id": company_id,
            "fund_id": fund_id,
            "quarter_end": quarter_end,
            "cost_basis": float(cost_basis),
            "fair_value": float(fair_value),
            "revenue_ltm": parse_currency(row.get("revenue_ltm")),
            "ebitda_ltm": parse_currency(row.get("ebitda_ltm")),
        }
        validated = validate_record(CompanyValuationRecord, valuation_record, source)
        if validated:
            valuations.append(validated)

    company_records = []
    for record in companies.values():
        validated = validate_record(PortfolioCompanyRecord, record, source)
        if validated:
            company_records.append(validated)
    return company_records, valuations


def write_parquet(name: str, frame: pd.DataFrame) -> None:
    """Persist a dataframe as parquet."""
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(PROCESSED_DATA_DIR / f"{name}.parquet", index=False)


def main() -> None:
    """Run the full ingestion and normalization workflow."""
    datasets = load_raw_files(RAW_DATA_DIR)
    funds_df, investors_df = build_reference_tables()
    fund_lookup, investor_lookup = build_lookup_maps()

    cashflow_records: list[dict[str, Any]] = []
    nav_records: list[dict[str, Any]] = []
    position_records: list[dict[str, Any]] = []
    company_records: list[dict[str, Any]] = []
    valuation_records: list[dict[str, Any]] = []

    for path, frame in datasets:
        cleaned = normalize_columns(frame)
        columns = set(cleaned.columns)
        source = path.name
        if {"transaction_type", "amount"} & columns:
            cashflow_records.extend(transform_cashflows(frame, fund_lookup, investor_lookup, source))
        elif {"nav", "snapshot_date"} & columns:
            nav_records.extend(transform_nav(frame, fund_lookup, investor_lookup, source))
        elif {"called_capital", "distributed_to_date"} & columns:
            nav_df_for_lookup = pd.DataFrame(nav_records) if nav_records else pd.DataFrame(
                columns=["fund_id", "investor_id", "quarter", "unfunded_commitment"]
            )
            position_records.extend(
                transform_positions(frame, fund_lookup, investor_lookup, nav_df_for_lookup, source)
            )
        elif {"company_id", "fair_value"} & columns:
            companies, valuations = transform_portfolio(frame, fund_lookup, source)
            company_records.extend(companies)
            valuation_records.extend(valuations)

    cashflows_df = pd.DataFrame(cashflow_records).drop_duplicates(subset=["cashflow_id"])
    nav_df = pd.DataFrame(nav_records).drop_duplicates(subset=["nav_id"])
    positions_df = pd.DataFrame(position_records).drop_duplicates(subset=["position_id"])
    portfolio_df = pd.DataFrame(company_records).drop_duplicates(subset=["company_id"])
    valuations_df = pd.DataFrame(valuation_records).drop_duplicates(subset=["valuation_id"])

    write_parquet("funds", funds_df)
    write_parquet("investors", investors_df)
    write_parquet("cashflows", cashflows_df)
    write_parquet("nav_snapshots", nav_df)
    write_parquet("fund_investor_positions", positions_df)
    write_parquet("portfolio_companies", portfolio_df)
    write_parquet("company_valuations", valuations_df)

    quality_summary = pd.DataFrame(
        [
            {
                "table_name": "funds",
                "row_count": len(funds_df),
                "null_cell_count": int(funds_df.isna().sum().sum()),
            },
            {
                "table_name": "investors",
                "row_count": len(investors_df),
                "null_cell_count": int(investors_df.isna().sum().sum()),
            },
            {
                "table_name": "cashflows",
                "row_count": len(cashflows_df),
                "null_cell_count": int(cashflows_df.isna().sum().sum()),
            },
            {
                "table_name": "nav_snapshots",
                "row_count": len(nav_df),
                "null_cell_count": int(nav_df.isna().sum().sum()),
            },
            {
                "table_name": "fund_investor_positions",
                "row_count": len(positions_df),
                "null_cell_count": int(positions_df.isna().sum().sum()),
            },
            {
                "table_name": "portfolio_companies",
                "row_count": len(portfolio_df),
                "null_cell_count": int(portfolio_df.isna().sum().sum()),
            },
            {
                "table_name": "company_valuations",
                "row_count": len(valuations_df),
                "null_cell_count": int(valuations_df.isna().sum().sum()),
            },
        ]
    )
    write_parquet("data_quality_summary", quality_summary)
    LOGGER.info("Ingestion complete. Processed tables written to %s", PROCESSED_DATA_DIR)


if __name__ == "__main__":
    main()
