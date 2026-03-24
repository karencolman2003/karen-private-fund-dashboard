"""Pydantic models for normalized datasets."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class FundRecord(BaseModel):
    """Normalized fund metadata."""

    fund_id: str
    fund_name: str
    manager_name: str
    vintage_year: int
    strategy: str
    region: str
    currency: str = "USD"


class InvestorRecord(BaseModel):
    """Normalized investor metadata."""

    investor_id: str
    investor_name: str


class FundInvestorPositionRecord(BaseModel):
    """Normalized fund-investor quarter-end position."""

    position_id: str
    fund_id: str
    investor_id: str
    quarter_end: str
    commitment_amount: float
    called_capital: float
    distributed_to_date: float
    unfunded_commitment: Optional[float] = None


class CashflowRecord(BaseModel):
    """Normalized transaction cashflow."""

    cashflow_id: str
    fund_id: str
    investor_id: str
    transaction_date: str
    quarter: str
    transaction_type: str = Field(
        pattern="^(contribution|distribution|fee|expense|recallable_distribution)$"
    )
    amount: float


class NavSnapshotRecord(BaseModel):
    """Normalized NAV snapshot."""

    nav_id: str
    fund_id: str
    investor_id: str
    snapshot_date: str
    quarter: str
    nav: float
    unfunded_commitment: Optional[float] = None


class PortfolioCompanyRecord(BaseModel):
    """Normalized portfolio company entity."""

    company_id: str
    fund_id: str
    company_name: str
    sector: str
    geography: str


class CompanyValuationRecord(BaseModel):
    """Normalized portfolio company valuation snapshot."""

    valuation_id: str
    company_id: str
    fund_id: str
    quarter_end: str
    cost_basis: float
    fair_value: float
    revenue_ltm: Optional[float] = None
    ebitda_ltm: Optional[float] = None
