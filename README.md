# private-fund-dashboard

`private-fund-dashboard` simulates the ingestion, normalization, analytics, and reporting workflow for LP quarterly private equity fund reports.

It generates intentionally messy raw LP reporting files for three private equity funds, cleans and validates them into normalized parquet tables, computes PE performance metrics, and exposes the results in a minimal Streamlit LP portal.

## Features

- Synthetic LP reporting data in CSV and JSON across multiple quarters
- Intentionally messy source formatting:
  - inconsistent column names
  - inconsistent date formats
  - currency strings with `$`, commas, and parentheses
  - slight fund naming variations
  - occasional missing fields
- Ingestion pipeline with validation, normalization, parquet outputs, and issue logging
- Normalized tables:
  - `funds`
  - `investors`
  - `fund_investor_positions`
  - `cashflows`
  - `nav_snapshots`
  - `portfolio_companies`
  - `company_valuations`
- Private equity metrics:
  - TVPI
  - DPI
  - RVPI
  - IRR / XIRR
  - called capital percentage
  - unfunded commitment
- Streamlit dashboard with fund summary cards, time-series charts, portfolio views, and data quality summary
- Tests for cleaning and metrics logic

## Project structure

```text
private-fund-dashboard/
├── app.py
├── requirements.txt
├── data/
│   ├── raw/
│   └── processed/
├── logs/
├── src/private_fund_dashboard/
│   ├── analytics/
│   ├── dashboard/
│   ├── ingestion/
│   ├── utils/
│   └── synthetic/
└── tests/
```

## Setup

Create and activate a virtual environment, then install dependencies:

```bash
cd /Users/karencolman/Documents/New\ project\ 4/private-fund-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the workflow

1. Generate raw synthetic data:

```bash
python -m src.private_fund_dashboard.synthetic.generate_data
```

2. Run ingestion and normalization:

```bash
python -m src.private_fund_dashboard.ingestion.pipeline
```

3. Launch the Streamlit dashboard:

```bash
streamlit run app.py
```

## Run tests

```bash
pytest
```

## Notes

- Processed tables are written as parquet files under `data/processed`.
- Validation and rejected-row details are logged under `logs/ingestion.log`.
- The dashboard expects processed parquet files to exist before launch.
