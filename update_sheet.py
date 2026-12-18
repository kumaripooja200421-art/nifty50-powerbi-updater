
import json
import os
import gspread
import pandas as pd
import yfinance as yf
from google.oauth2.service_account import Credentials

SPREADSHEET_ID = os.environ.get(
    "SHEET_ID",
    "11zn6jxzxTf4D73HO_CjG6kJPX-mKsdoP129BfANNR6s",
)
WORKSHEET_NAME = "Daily_Market_Data"
TICKER = os.environ.get("STOCK_TICKER", "DIVISLAB.NS")
INDEX_TICKER = os.environ.get("INDEX_TICKER", "^NSEI")
DISPLAY_TICKER = os.environ.get("DISPLAY_TICKER", "DIVISLAB")


def get_client() -> gspread.Client:
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    raw_json = os.environ["GCP_SERVICE_ACCOUNT_JSON"]
    creds = Credentials.from_service_account_info(json.loads(raw_json), scopes=scopes)
    return gspread.authorize(creds)


def fetch_latest_rows(existing_dates: set[str]) -> list[list]:
    stock = yf.download(TICKER, period="90d", interval="1d", auto_adjust=True, progress=False)
    nifty = yf.download(INDEX_TICKER, period="90d", interval="1d", auto_adjust=True, progress=False)

    if stock.empty or nifty.empty:
        raise RuntimeError("Market feed returned empty data.")

    if isinstance(stock.columns, pd.MultiIndex):
        stock.columns = stock.columns.get_level_values(0)
    if isinstance(nifty.columns, pd.MultiIndex):
        nifty.columns = nifty.columns.get_level_values(0)

    df = pd.DataFrame(index=stock.index)
    df["Close"] = stock["Close"]
    df["Pct_Change"] = stock["Close"].pct_change() * 100
    df["Volume"] = stock["Volume"]
    df["DMA_50"] = stock["Close"].rolling(50).mean()
    df["Nifty_50"] = nifty["Close"].reindex(stock.index).ffill()
    df = df.dropna(subset=["Close", "Pct_Change", "Volume", "DMA_50", "Nifty_50"])

    rows_to_append = []
    for dt, row in df.iterrows():
        date_str = dt.strftime("%Y-%m-%d")
        if date_str in existing_dates:
            continue

        candidate = [
            date_str,
            DISPLAY_TICKER,
            round(float(row["Close"]), 2),
            round(float(row["Pct_Change"]), 2),
            int(round(float(row["Volume"]))),
            round(float(row["DMA_50"]), 2),
            round(float(row["Nifty_50"]), 2),
        ]
        if all(v is not None and v != "" for v in candidate):
            rows_to_append.append(candidate)

    return rows_to_append


def main() -> None:
    gc = get_client()
    ws = gc.open_by_key(SPREADSHEET_ID).worksheet(WORKSHEET_NAME)

    col_a = ws.col_values(1)
    existing_dates = {d.strip() for d in col_a[1:] if d.strip()}

    new_rows = fetch_latest_rows(existing_dates)
    if not new_rows:
        print("No new complete trading rows to append.")
        return

    ws.append_rows(new_rows, value_input_option="USER_ENTERED")
    print(f"Appended {len(new_rows)} row(s) to {WORKSHEET_NAME}.")


if __name__ == "__main__":
    main()
