# Crypto Algo Bot — Paper Trading V1

A beginner-friendly Streamlit dashboard for Android browser use.

## Features
- Reads public Binance USD-M Futures klines, funding rate, and current open interest.
- Shows a simple educational LONG / SHORT / WAIT signal using EMA20/EMA50, rolling VWAP, and RSI.
- Includes a manual paper-trade log.
- Does not request API keys and cannot place real orders.

## Deploy
1. Create a GitHub repository and upload `app.py` and `requirements.txt`.
2. Open https://share.streamlit.io/ and sign in with GitHub.
3. Choose the repository, branch `main`, and main file `app.py`.
4. Deploy. Open the resulting app URL on your Android phone.

## Important
This is a prototype, not a profitable strategy. The signal is intentionally basic and is not a recommendation to trade. Paper log data is session-only and may reset. Public API access can vary by region/host. Never add exchange API secrets to this V1.
