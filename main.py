import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR / "data" / "stocks.db")
STATIC_DIR = BASE_DIR / "static"
FRONTEND_FILE = STATIC_DIR / "index.html"

if not FRONTEND_FILE.exists():
    FRONTEND_FILE = BASE_DIR / "index.html"

app = FastAPI(
    title="Stock Dashboard API",
    description="API for the stock dashboard",
    version="1.0.0",
)

@app.get("/health")
def health():
    return {"status": "ok"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/", include_in_schema=False)
def root():
    if not FRONTEND_FILE.exists():
        raise HTTPException(status_code=500, detail="Frontend file not found")
    return FileResponse(str(FRONTEND_FILE))


@app.get("/companies", tags=["Data"])
def list_companies():
    conn = get_db()
    companies = conn.execute("SELECT symbol, name FROM companies").fetchall()

    items = []
    for company in companies:
        symbol = company["symbol"]
        rows = conn.execute(
            """
            SELECT date, close, daily_return
            FROM stock_data
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT 2
            """,
            (symbol,),
        ).fetchall()

        latest = dict(rows[0]) if rows else {}
        previous_close = rows[1]["close"] if len(rows) > 1 else None
        change_pct = None

        if previous_close not in (None, 0):
            change_pct = round(
                (latest.get("close", 0) - previous_close) / previous_close * 100,
                2,
            )

        items.append(
            {
                "symbol": symbol,
                "name": company["name"],
                "latest_date": latest.get("date"),
                "close": latest.get("close"),
                "change_pct": change_pct,
                "daily_return": latest.get("daily_return"),
            }
        )

    conn.close()
    return {"companies": items}


@app.get("/data/{symbol}", tags=["Data"])
def get_stock_data(symbol: str, days: int = 30):
    symbol = symbol.upper()
    conn = get_db()

    company = conn.execute(
        "SELECT name FROM companies WHERE symbol = ?", (symbol,)
    ).fetchone()
    if not company:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found")

    rows = conn.execute(
        """
        SELECT date, open, high, low, close, volume,
               daily_return, ma_7, week52_high, week52_low, volatility
        FROM stock_data
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT ?
        """,
        (symbol, days),
    ).fetchall()

    conn.close()
    return {
        "symbol": symbol,
        "name": company["name"],
        "days": days,
        "records": [dict(row) for row in reversed(rows)],
    }


@app.get("/summary/{symbol}", tags=["Data"])
def get_summary(symbol: str):
    symbol = symbol.upper()
    conn = get_db()

    company = conn.execute(
        "SELECT name FROM companies WHERE symbol = ?", (symbol,)
    ).fetchone()
    if not company:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found")

    stats = conn.execute(
        """
        SELECT
            MAX(week52_high) AS week52_high,
            MIN(week52_low) AS week52_low,
            ROUND(AVG(close), 4) AS avg_close,
            ROUND(MAX(daily_return) * 100, 4) AS best_day_pct,
            ROUND(MIN(daily_return) * 100, 4) AS worst_day_pct,
            ROUND(AVG(volatility), 6) AS avg_volatility,
            SUM(volume) AS total_volume,
            COUNT(*) AS trading_days
        FROM stock_data
        WHERE symbol = ?
        """,
        (symbol,),
    ).fetchone()

    latest = conn.execute(
        "SELECT close, date FROM stock_data WHERE symbol = ? ORDER BY date DESC LIMIT 1",
        (symbol,),
    ).fetchone()

    conn.close()
    return {
        "symbol": symbol,
        "name": company["name"],
        "latest_close": latest["close"] if latest else None,
        "latest_date": latest["date"] if latest else None,
        "week52_high": stats["week52_high"],
        "week52_low": stats["week52_low"],
        "avg_close": stats["avg_close"],
        "best_day_pct": stats["best_day_pct"],
        "worst_day_pct": stats["worst_day_pct"],
        "avg_volatility": stats["avg_volatility"],
        "total_volume": stats["total_volume"],
        "trading_days": stats["trading_days"],
    }


@app.get("/compare", tags=["Bonus"])
def compare_stocks(symbol1: str, symbol2: str, days: int = 30):
    conn = get_db()
    results = {}

    for symbol in [symbol1.upper(), symbol2.upper()]:
        company = conn.execute(
            "SELECT name FROM companies WHERE symbol = ?", (symbol,)
        ).fetchone()
        if not company:
            conn.close()
            raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found")

        rows = conn.execute(
            """
            SELECT date, close, daily_return
            FROM stock_data
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT ?
            """,
            (symbol, days),
        ).fetchall()
        rows = list(reversed(rows))

        base_price = rows[0]["close"] if rows else 1
        normalised = [round(row["close"] / base_price * 100, 4) for row in rows]
        total_return = 0

        if rows:
            total_return = round(
                (rows[-1]["close"] - rows[0]["close"]) / rows[0]["close"] * 100,
                4,
            )

        results[symbol] = {
            "name": company["name"],
            "start_close": rows[0]["close"] if rows else None,
            "end_close": rows[-1]["close"] if rows else None,
            "total_return_pct": total_return,
            "dates": [row["date"] for row in rows],
            "normalised": normalised,
        }

    winner = max(results, key=lambda key: results[key]["total_return_pct"])
    conn.close()

    return {"days": days, "winner": winner, "stocks": results}


@app.get("/gainers-losers", tags=["Insights"])
def top_gainers_losers():
    conn = get_db()
    rows = conn.execute(
        """
        SELECT s.symbol, c.name, s.close, s.daily_return
        FROM stock_data s
        JOIN companies c ON s.symbol = c.symbol
        WHERE s.date = (SELECT MAX(date) FROM stock_data WHERE symbol = s.symbol)
        ORDER BY s.daily_return DESC
        """
    ).fetchall()
    conn.close()

    items = [dict(row) for row in rows]
    return {
        "top_gainer": items[0] if items else None,
        "top_loser": items[-1] if items else None,
        "all": items,
    }
