from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import requests
from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "portfolio.db"

app = Flask(__name__)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS brokers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            broker_id INTEGER NOT NULL,
            account_number TEXT NOT NULL,
            label TEXT,
            UNIQUE (broker_id, account_number),
            FOREIGN KEY (broker_id) REFERENCES brokers(id)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS holdings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            shares REAL NOT NULL,
            cost_basis REAL NOT NULL,
            acquired_date TEXT NOT NULL,
            broker_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL,
            other_metadata TEXT NOT NULL,
            FOREIGN KEY (broker_id) REFERENCES brokers(id),
            FOREIGN KEY (account_id) REFERENCES accounts(id)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_history (
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,
            close REAL NOT NULL,
            PRIMARY KEY (symbol, date)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_quotes (
            symbol TEXT PRIMARY KEY,
            price REAL NOT NULL,
            fetched_at TEXT NOT NULL
        )
        """
    )
    conn.commit()

    seed_data(conn)
    conn.close()


init_db()


def seed_data(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM brokers")
    if cursor.fetchone()[0] == 0:
        brokers = ["Fidelity", "Vanguard", "Robinhood"]
        cursor.executemany("INSERT INTO brokers (name) VALUES (?)", [(b,) for b in brokers])

    cursor.execute("SELECT COUNT(*) FROM accounts")
    if cursor.fetchone()[0] == 0:
        cursor.execute("SELECT id, name FROM brokers")
        broker_map = {row["name"]: row["id"] for row in cursor.fetchall()}
        accounts = [
            (broker_map["Fidelity"], "F-1001", "Retirement"),
            (broker_map["Fidelity"], "F-2002", "Taxable"),
            (broker_map["Vanguard"], "V-3003", "College"),
            (broker_map["Robinhood"], "R-4004", "Growth"),
        ]
        cursor.executemany(
            "INSERT INTO accounts (broker_id, account_number, label) VALUES (?, ?, ?)",
            accounts,
        )

    cursor.execute("SELECT COUNT(*) FROM holdings")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            """
            SELECT accounts.id AS account_id, accounts.account_number, brokers.id AS broker_id, brokers.name
            FROM accounts
            JOIN brokers ON brokers.id = accounts.broker_id
            """
        )
        account_rows = cursor.fetchall()
        account_lookup = {row["account_number"]: row for row in account_rows}
        holdings = [
            (
                "AAPL",
                12.125,
                1450.30,
                "2023-02-15",
                account_lookup["F-1001"]["broker_id"],
                account_lookup["F-1001"]["account_id"],
                json.dumps({"strategy": "core", "notes": "Long-term hold"}),
            ),
            (
                "AAPL",
                4.5,
                660.00,
                "2024-01-20",
                account_lookup["F-2002"]["broker_id"],
                account_lookup["F-2002"]["account_id"],
                json.dumps({"strategy": "swing", "tax_lot": "2024-Q1"}),
            ),
            (
                "MSFT",
                8.75,
                2180.45,
                "2022-11-02",
                account_lookup["V-3003"]["broker_id"],
                account_lookup["V-3003"]["account_id"],
                json.dumps({"strategy": "growth", "notes": "Dividend reinvest"}),
            ),
            (
                "TSLA",
                3.125,
                780.10,
                "2023-07-09",
                account_lookup["R-4004"]["broker_id"],
                account_lookup["R-4004"]["account_id"],
                json.dumps({"strategy": "momentum", "notes": "High volatility"}),
            ),
        ]
        cursor.executemany(
            """
            INSERT INTO holdings
            (symbol, shares, cost_basis, acquired_date, broker_id, account_id, other_metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            holdings,
        )

    cursor.execute("SELECT COUNT(*) FROM stock_history")
    if cursor.fetchone()[0] == 0:
        seed_history = []
        for symbol, values in {
            "AAPL": [180.12, 182.45, 181.10, 185.30, 187.05],
            "MSFT": [410.20, 412.55, 415.10, 417.25, 419.40],
            "TSLA": [182.30, 185.10, 188.70, 186.50, 190.85],
        }.items():
            for index, close in enumerate(values, start=1):
                date = f"2024-09-0{index}"
                seed_history.append((symbol, date, close))
        cursor.executemany(
            "INSERT INTO stock_history (symbol, date, close) VALUES (?, ?, ?)",
            seed_history,
        )

    conn.commit()


@app.route("/")
def index() -> str:
    return render_template("index.html")


def parse_decimal(value: Any) -> float:
    return float(Decimal(str(value)))


@app.get("/api/brokers")
def list_brokers() -> Any:
    conn = get_db()
    rows = conn.execute("SELECT id, name FROM brokers ORDER BY name").fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/brokers")
def create_broker() -> Any:
    payload = request.get_json(force=True)
    name = payload.get("name", "").strip()
    if not name:
        return jsonify({"error": "Broker name is required."}), 400

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO brokers (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Broker already exists."}), 409

    broker_id = cursor.lastrowid
    conn.close()
    return jsonify({"id": broker_id, "name": name})


@app.get("/api/accounts")
def list_accounts() -> Any:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT accounts.id, accounts.account_number, accounts.label,
               brokers.name AS broker_name, brokers.id AS broker_id
        FROM accounts
        JOIN brokers ON brokers.id = accounts.broker_id
        ORDER BY brokers.name, accounts.account_number
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/accounts")
def create_account() -> Any:
    payload = request.get_json(force=True)
    broker_id = payload.get("broker_id")
    account_number = payload.get("account_number", "").strip()
    label = payload.get("label", "").strip() or None

    if not broker_id or not account_number:
        return jsonify({"error": "Broker and account number are required."}), 400

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO accounts (broker_id, account_number, label) VALUES (?, ?, ?)",
            (broker_id, account_number, label),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Account already exists."}), 409

    account_id = cursor.lastrowid
    conn.close()
    return jsonify(
        {
            "id": account_id,
            "broker_id": broker_id,
            "account_number": account_number,
            "label": label,
        }
    )


@app.get("/api/holdings")
def list_holdings() -> Any:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT holdings.id, holdings.symbol, holdings.shares, holdings.cost_basis,
               holdings.acquired_date, holdings.other_metadata,
               brokers.name AS broker_name, brokers.id AS broker_id,
               accounts.account_number, accounts.label AS account_label, accounts.id AS account_id
        FROM holdings
        JOIN brokers ON brokers.id = holdings.broker_id
        JOIN accounts ON accounts.id = holdings.account_id
        ORDER BY holdings.symbol, holdings.acquired_date
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/holdings")
def create_holding() -> Any:
    payload = request.get_json(force=True)
    required_fields = ["symbol", "shares", "cost_basis", "acquired_date", "broker_id", "account_id"]
    missing = [field for field in required_fields if payload.get(field) in (None, "")]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO holdings (symbol, shares, cost_basis, acquired_date, broker_id, account_id, other_metadata)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload["symbol"].upper().strip(),
            parse_decimal(payload["shares"]),
            parse_decimal(payload["cost_basis"]),
            payload["acquired_date"],
            payload["broker_id"],
            payload["account_id"],
            json.dumps(payload.get("other_metadata", {})),
        ),
    )
    conn.commit()
    holding_id = cursor.lastrowid
    conn.close()
    return jsonify({"id": holding_id})


@app.put("/api/holdings/<int:holding_id>")
def update_holding(holding_id: int) -> Any:
    payload = request.get_json(force=True)
    required_fields = ["symbol", "shares", "cost_basis", "acquired_date", "broker_id", "account_id"]
    missing = [field for field in required_fields if payload.get(field) in (None, "")]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE holdings
        SET symbol = ?, shares = ?, cost_basis = ?, acquired_date = ?, broker_id = ?, account_id = ?, other_metadata = ?
        WHERE id = ?
        """,
        (
            payload["symbol"].upper().strip(),
            parse_decimal(payload["shares"]),
            parse_decimal(payload["cost_basis"]),
            payload["acquired_date"],
            payload["broker_id"],
            payload["account_id"],
            json.dumps(payload.get("other_metadata", {})),
            holding_id,
        ),
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "updated"})


@app.delete("/api/holdings/<int:holding_id>")
def delete_holding(holding_id: int) -> Any:
    conn = get_db()
    conn.execute("DELETE FROM holdings WHERE id = ?", (holding_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "deleted"})


def get_latest_price(conn: sqlite3.Connection, symbol: str) -> float | None:
    row = conn.execute(
        """
        SELECT price FROM stock_quotes WHERE symbol = ?
        """,
        (symbol,),
    ).fetchone()
    if row:
        return row["price"]

    row = conn.execute(
        """
        SELECT close FROM stock_history
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT 1
        """,
        (symbol,),
    ).fetchone()
    return row["close"] if row else None


@app.get("/api/summary")
def portfolio_summary() -> Any:
    conn = get_db()
    holdings = conn.execute(
        """
        SELECT holdings.symbol, holdings.shares,
               accounts.account_number, accounts.label AS account_label
        FROM holdings
        JOIN accounts ON accounts.id = holdings.account_id
        """
    ).fetchall()

    totals = {
        "portfolio_value": 0.0,
        "by_symbol": {},
        "by_account": {},
        "by_label": {},
    }

    for row in holdings:
        symbol = row["symbol"]
        shares = row["shares"]
        price = get_latest_price(conn, symbol) or 0.0
        value = price * shares
        totals["portfolio_value"] += value
        totals["by_symbol"][symbol] = totals["by_symbol"].get(symbol, 0) + value
        account_number = row["account_number"]
        totals["by_account"][account_number] = totals["by_account"].get(account_number, 0) + value
        label = row["account_label"] or "Unlabeled"
        totals["by_label"][label] = totals["by_label"].get(label, 0) + value

    conn.close()
    return jsonify(totals)


@app.get("/api/portfolio-history")
def portfolio_history() -> Any:
    filter_type = request.args.get("filter_type", "all")
    filter_value = request.args.get("filter_value")

    conn = get_db()
    base_query = """
        SELECT stock_history.date AS date,
               SUM(stock_history.close * holdings.shares) AS total_value
        FROM stock_history
        JOIN holdings ON holdings.symbol = stock_history.symbol
        JOIN accounts ON accounts.id = holdings.account_id
    """
    conditions = []
    params: list[Any] = []

    if filter_type == "symbol" and filter_value:
        conditions.append("holdings.symbol = ?")
        params.append(filter_value)
    elif filter_type == "account" and filter_value:
        conditions.append("accounts.account_number = ?")
        params.append(filter_value)
    elif filter_type == "label" and filter_value:
        conditions.append("accounts.label = ?")
        params.append(filter_value)

    if conditions:
        base_query += " WHERE " + " AND ".join(conditions)

    base_query += " GROUP BY stock_history.date ORDER BY stock_history.date"

    rows = conn.execute(base_query, params).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.get("/api/history")
def history_by_symbol() -> Any:
    symbol = request.args.get("symbol", "").upper().strip()
    if not symbol:
        return jsonify({"error": "Symbol is required."}), 400

    conn = get_db()
    rows = conn.execute(
        """
        SELECT date, close FROM stock_history
        WHERE symbol = ?
        ORDER BY date
        """,
        (symbol,),
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/refresh-history")
def refresh_history() -> Any:
    payload = request.get_json(force=True)
    symbol = payload.get("symbol", "").upper().strip()
    if not symbol:
        return jsonify({"error": "Symbol is required."}), 400

    api_key = os.getenv("ALPHA_VANTAGE_API_KEY")
    if not api_key:
        return jsonify({"error": "ALPHA_VANTAGE_API_KEY is not set."}), 400

    response = requests.get(
        "https://www.alphavantage.co/query",
        params={
            "function": "TIME_SERIES_DAILY_ADJUSTED",
            "symbol": symbol,
            "apikey": api_key,
        },
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    series = data.get("Time Series (Daily)")
    if not series:
        return jsonify({"error": "Unable to fetch history data."}), 502

    conn = get_db()
    cursor = conn.cursor()
    for date, values in series.items():
        cursor.execute(
            """
            INSERT INTO stock_history (symbol, date, close)
            VALUES (?, ?, ?)
            ON CONFLICT(symbol, date) DO UPDATE SET close=excluded.close
            """,
            (symbol, date, float(values["4. close"])),
        )
    conn.commit()
    conn.close()

    return jsonify({"status": "refreshed", "symbol": symbol, "days": len(series)})


@app.get("/api/quote")
def quote() -> Any:
    symbol = request.args.get("symbol", "").upper().strip()
    if not symbol:
        return jsonify({"error": "Symbol is required."}), 400

    api_key = os.getenv("ALPHA_VANTAGE_API_KEY")
    if not api_key:
        return jsonify({"error": "ALPHA_VANTAGE_API_KEY is not set."}), 400

    response = requests.get(
        "https://www.alphavantage.co/query",
        params={
            "function": "GLOBAL_QUOTE",
            "symbol": symbol,
            "apikey": api_key,
        },
        timeout=30,
    )
    response.raise_for_status()
    data = response.json().get("Global Quote", {})
    price = data.get("05. price")
    if not price:
        return jsonify({"error": "Unable to fetch quote data."}), 502

    conn = get_db()
    conn.execute(
        """
        INSERT INTO stock_quotes (symbol, price, fetched_at)
        VALUES (?, ?, ?)
        ON CONFLICT(symbol) DO UPDATE SET price=excluded.price, fetched_at=excluded.fetched_at
        """,
        (symbol, float(price), datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()

    return jsonify({"symbol": symbol, "price": float(price)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
