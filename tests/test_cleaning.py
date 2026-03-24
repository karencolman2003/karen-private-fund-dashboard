"""Tests for data cleaning utilities."""

from private_fund_dashboard.ingestion.cleaning import (
    normalize_columns,
    parse_currency,
    parse_date,
    standardize_fund_name,
    standardize_transaction_type,
)


def test_parse_currency_handles_parentheses_and_dollar_signs() -> None:
    assert parse_currency("($1,234.50)") == -1234.50
    assert parse_currency("$4,500.00") == 4500.00


def test_parse_date_supports_multiple_formats() -> None:
    assert parse_date("2024-06-30") == "2024-06-30"
    assert parse_date("06/30/2024") == "2024-06-30"
    assert parse_date("Jun 30, 2024") == "2024-06-30"


def test_standardize_fund_name_maps_aliases() -> None:
    assert standardize_fund_name("North Bridge Capital Partners IV") == "NorthBridge Capital Partners IV"


def test_standardize_transaction_type_maps_variants() -> None:
    assert standardize_transaction_type("Mgmt Fee") == "fee"
    assert standardize_transaction_type("capital call") == "contribution"


def test_normalize_columns_maps_known_aliases() -> None:
    import pandas as pd

    frame = pd.DataFrame([{"Fund Name": "x", "InvestorName": "y", "Txn Date": "2024-06-30"}])
    normalized = normalize_columns(frame)
    assert {"fund_name", "investor_name", "transaction_date"} <= set(normalized.columns)
