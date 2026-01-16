# Portfolio Tracker

A lightweight Flask app for managing stock holdings across brokers and accounts, with charts for portfolio performance and Alpha Vantage market data refreshes.

## Features
- Store holdings with fractional shares, cost basis, acquisition date, broker, account, and JSON metadata.
- Manage broker and account catalogs with labels.
- View estimated total portfolio value and aggregation charts.
- Pre-seeded historical price data in SQLite with on-demand refresh from Alpha Vantage.

## Getting Started

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000` in your browser.

### Alpha Vantage API
Set the API key for live quotes and historical refresh:

```bash
export ALPHA_VANTAGE_API_KEY=your_key_here
```

## Data Storage
All data is stored in `portfolio.db` (SQLite) in the project root. The database is initialized and seeded automatically on first run.
