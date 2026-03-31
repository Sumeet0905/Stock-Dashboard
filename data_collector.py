import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

COMPANIES = {
    "RELIANCE": "Reliance Industries",
    "TCS": "Tata Consultancy Services",
    "INFY": "Infosys",
    "HDFCBANK": "HDFC Bank",
    "WIPRO": "Wipro",
}

BASE_PRICES = {
    "RELIANCE": 2850,
    "TCS": 3900,
    "INFY": 1750,
    "HDFCBANK": 1650,
    "WIPRO": 480,
}

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "stocks.db"


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            daily_return REAL,
            ma_7 REAL,
            week52_high REAL,
            week52_low REAL,
            volatility REAL,
            UNIQUE(symbol, date)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS companies (
            symbol TEXT PRIMARY KEY,
            name TEXT NOT NULL
        )
        """
    )

    conn.commit()
    conn.close()
    print(f"Database initialised at {DB_PATH}")


def fetch_dataframe(symbol):
    try:
        import yfinance as yf

        ticker = f"{symbol}.NS"
        end = datetime.today()
        start = end - timedelta(days=400)
        df = yf.download(
            ticker,
            start=start.strftime("%Y-%m-%d"),
            end=end.strftime("%Y-%m-%d"),
            progress=False,
            auto_adjust=True,
        )

        if df.empty:
            raise RuntimeError("download returned no rows")

        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        df = df.reset_index()
        df.columns = [str(column).strip().lower() for column in df.columns]

        if "date" not in df.columns and len(df.columns) > 0:
            df = df.rename(columns={df.columns[0]: "date"})

        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        return df.dropna(subset=["close"]), "yfinance"
    except Exception as exc:
        raise RuntimeError(f"yfinance fetch failed: {exc}") from exc


def generate_mock_dataframe(symbol):
    seed = hash(symbol) % 10000
    np.random.seed(seed)
    random.seed(seed)

    base_price = BASE_PRICES[symbol]
    end = datetime.today()
    dates = pd.bdate_range(end=end, periods=400)
    closes = [base_price]

    for _ in range(len(dates) - 1):
        change = closes[-1] * np.random.normal(0.0003, 0.015)
        closes.append(round(closes[-1] + change, 2))

    rows = []
    for current_date, close in zip(dates, closes):
        spread = close * random.uniform(0.005, 0.02)
        open_price = round(close + random.uniform(-spread, spread), 2)
        high = round(max(open_price, close) + random.uniform(0, spread), 2)
        low = round(min(open_price, close) - random.uniform(0, spread), 2)
        volume = random.randint(500_000, 10_000_000)
        rows.append(
            {
                "date": current_date.strftime("%Y-%m-%d"),
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
            }
        )

    return pd.DataFrame(rows), "mock"


def add_metrics(df):
    df = df.copy().sort_values("date").reset_index(drop=True)
    df["daily_return"] = ((df["close"] - df["open"]) / df["open"]).round(6)
    df["ma_7"] = df["close"].rolling(window=7).mean().round(4)
    df["week52_high"] = df["close"].rolling(window=252, min_periods=1).max().round(4)
    df["week52_low"] = df["close"].rolling(window=252, min_periods=1).min().round(4)
    df["volatility"] = df["daily_return"].rolling(window=7).std().round(6)
    return df


def store(symbol, name, df):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO companies VALUES (?, ?)", (symbol, name))
    cursor.execute("DELETE FROM stock_data WHERE symbol = ?", (symbol,))

    row_count = 0
    for _, row in df.iterrows():
        try:
            cursor.execute(
                """
                INSERT OR REPLACE INTO stock_data
                    (symbol, date, open, high, low, close, volume,
                     daily_return, ma_7, week52_high, week52_low, volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symbol,
                    row["date"],
                    round(float(row["open"]), 4),
                    round(float(row["high"]), 4),
                    round(float(row["low"]), 4),
                    round(float(row["close"]), 4),
                    int(row["volume"]) if pd.notna(row["volume"]) else None,
                    float(row["daily_return"]) if pd.notna(row["daily_return"]) else None,
                    float(row["ma_7"]) if pd.notna(row["ma_7"]) else None,
                    float(row["week52_high"]) if pd.notna(row["week52_high"]) else None,
                    float(row["week52_low"]) if pd.notna(row["week52_low"]) else None,
                    float(row["volatility"]) if pd.notna(row["volatility"]) else None,
                ),
            )
            row_count += 1
        except Exception as exc:
            print(f"Row error: {exc}")

    conn.commit()
    conn.close()
    return row_count


def run():
    print("Starting data collection...\n")
    init_db()

    for symbol, name in COMPANIES.items():
        print(f"{symbol}...", end=" ", flush=True)
        try:
            df, source = fetch_dataframe(symbol)
        except RuntimeError as exc:
            print(f"using mock data ({exc})", end=" ", flush=True)
            df, source = generate_mock_dataframe(symbol)

        df = add_metrics(df)
        row_count = store(symbol, name, df)
        print(f"{row_count} rows [{source}]")

    print("\nDatabase is ready.")


if __name__ == "__main__":
    run()
