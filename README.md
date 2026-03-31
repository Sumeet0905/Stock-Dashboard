# Stock Dashboard

Simple FastAPI app for collecting NSE stock data, storing it in SQLite, and showing it in a browser dashboard.

## Run

1. Create a virtual environment:

   ```bash
   python -m venv venv
   ```

2. Activate it:

   ```bash
   venv\Scripts\activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Load the data:

   ```bash
   python data_collector.py
   ```

5. Start the server:

   ```bash
   uvicorn main:app --reload
   ```

6. Open `http://localhost:8000` in the browser.

## API

- `GET /companies`
- `GET /data/{symbol}?days=30`
- `GET /summary/{symbol}`
- `GET /compare?symbol1=INFY&symbol2=TCS&days=30`
- `GET /gainers-losers`
- `GET /docs`

## Files

- `main.py` - API routes and app setup
- `data_collector.py` - data loading and database updates
- `index.html` - dashboard UI
- `data/stocks.db` - SQLite database
