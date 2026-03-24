"""Cleaning helpers for messy LP report data."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import pandas as pd


CANONICAL_TRANSACTION_TYPES = {
    "contrib.": "contribution",
    "capital call": "contribution",
    "contribution": "contribution",
    "distribution": "distribution",
    "dist.": "distribution",
    "mgmt fee": "fee",
    "management fee": "fee",
    "fee": "fee",
    "fund expense": "expense",
    "expense": "expense",
    "recallable dist.": "recallable_distribution",
    "recallable distribution": "recallable_distribution",
}

FUND_NAME_ALIASES = {
    "northbridge capital partners iv": "NorthBridge Capital Partners IV",
    "northbridge capital iv": "NorthBridge Capital Partners IV",
    "north bridge capital partners iv": "NorthBridge Capital Partners IV",
    "summit harbor growth equity ii": "Summit Harbor Growth Equity II",
    "summit harbor growth eq. ii": "Summit Harbor Growth Equity II",
    "summitharbor growth equity fund ii": "Summit Harbor Growth Equity II",
    "crescent ridge secondary opportunities i": "Crescent Ridge Secondary Opportunities I",
    "crescent ridge secondary opps i": "Crescent Ridge Secondary Opportunities I",
    "crescentridge secondary opportunities fund i": "Crescent Ridge Secondary Opportunities I",
}

COLUMN_ALIASES = {
    "fund name": "fund_name",
    "fund": "fund_name",
    "investor": "investor_name",
    "investorname": "investor_name",
    "lp_name": "investor_name",
    "investor id": "investor_id",
    "txn date": "transaction_date",
    "txn type": "transaction_type",
    "amount": "amount",
    "txn_amount": "amount",
    "snapshot date": "snapshot_date",
    "ending_nav": "nav",
    "quarter label": "quarter",
    "unfunded commitment": "unfunded_commitment",
    "unfunded": "unfunded_commitment",
    "commitment": "commitment_amount",
    "commitment_amt": "commitment_amount",
    "portfolio company": "company_name",
    "quarter end": "quarter_end",
    "cost basis": "cost_basis",
    "fair value": "fair_value",
    "revenue ltm": "revenue_ltm",
    "ebitda ltm": "ebitda_ltm",
}


def normalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize source column names to snake_case aliases."""
    renamed = {}
    for column in frame.columns:
        key = column.strip().lower()
        key = re.sub(r"[\s\-]+", " ", key)
        renamed[column] = COLUMN_ALIASES.get(key, key.replace(" ", "_"))
    normalized = frame.rename(columns=renamed).copy()
    duplicated_names = normalized.columns[normalized.columns.duplicated()].unique()
    for name in duplicated_names:
        matching = normalized.loc[:, normalized.columns == name]
        normalized = normalized.drop(columns=name)
        normalized[name] = matching.bfill(axis=1).iloc[:, 0]
    return normalized


def parse_currency(value: Any) -> float | None:
    """Parse a messy currency field into a float."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if not text:
        return None

    negative = text.startswith("(") and text.endswith(")")
    cleaned = text.replace("$", "").replace(",", "").replace("(", "").replace(")", "")
    cleaned = cleaned.strip()
    if cleaned == "":
        return None
    amount = float(cleaned)
    return -amount if negative else amount


def parse_date(value: Any) -> str | None:
    """Parse multiple date formats and return ISO date strings."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()

    text = str(value).strip()
    if not text:
        return None

    date_formats = ["%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%b %d, %Y"]
    for fmt in date_formats:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return pd.to_datetime(text, errors="coerce").date().isoformat() if pd.notna(pd.to_datetime(text, errors="coerce")) else None


def standardize_fund_name(name: Any) -> str | None:
    """Map fund aliases to canonical names."""
    if name is None or (isinstance(name, float) and pd.isna(name)):
        return None
    text = str(name).strip()
    if not text:
        return None
    return FUND_NAME_ALIASES.get(text.lower(), text)


def standardize_transaction_type(value: Any) -> str | None:
    """Map messy transaction labels to canonical transaction types."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    return CANONICAL_TRANSACTION_TYPES.get(text)


def null_safe_string(value: Any) -> str | None:
    """Return stripped strings, otherwise None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text if text else None
