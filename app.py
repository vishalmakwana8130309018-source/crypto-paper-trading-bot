import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timezone

st.set_page_config(page_title="Crypto Algo Bot — Paper Mode", page_icon="📊", layout="wide")
st.title("📊 Crypto Algo Bot — Paper Trading")
st.caption("Version 1 • Public market data • Paper signals only • No real orders")

st.warning("यह शुरुआती शैक्षणिक संस्करण है। यह कोई वित्तीय सलाह या लाभ की गारंटी नहीं है। इसमें API keys नहीं चाहिए और कोई वास्तविक ऑर्डर नहीं लगता।")

BASE = "https://fapi.binance.com"

@st.cache_data(ttl=60)
def get_klines(symbol, interval="15m", limit=150):
    r = requests.get(f"{BASE}/fapi/v1/klines",
                     params={"symbol": symbol, "interval": interval, "limit": limit},
                     timeout=12)
    r.raise_for_status()
    raw = r.json()
    df = pd.DataFrame(raw, columns=[
        "time","open","high","low","close","volume","close_time",
        "quote_volume","trades","taker_buy_base","taker_buy_quote","ignore"
    ])
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    return df

@st.cache_data(ttl=60)
def get_funding(symbol):
    r = requests.get(f"{BASE}/fapi/v1/premiumIndex",
                     params={"symbol": symbol}, timeout=12)
    r.raise_for_status()
    return float(r.json().get("lastFundingRate", 0))

@st.cache_data(ttl=60)
def get_oi(symbol):
    r = requests.get(f"{BASE}/fapi/v1/openInterest",
                     params={"symbol": symbol}, timeout=12)
    r.raise_for_status()
    return float(r.json().get("openInterest", 0))

def analyze(df):
    close = df["close"]
    df["ema20"] = close.ewm(span=20, adjust=False).mean()
    df["ema50"] = close.ewm(span=50, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, pd.NA)
    df["rsi"] = 100 - (100 / (1 + rs))
    df["vwap"] = (df["close"] * df["volume"]).rolling(20).sum() / df["volume"].rolling(20).sum()
    last = df.iloc[-1]
    score = 0
    score += 1 if last["ema20"] > last["ema50"] else -1
    score += 1 if last["close"] > last["vwap"] else -1
    score += 1 if last["rsi"] > 52 else (-1 if last["rsi"] < 48 else 0)
    signal = "LONG" if score >= 2 else ("SHORT" if score <= -2 else "WAIT")
    return df, signal, score

symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
interval = st.selectbox("Chart timeframe", ["5m", "15m", "1h", "4h"], index=1)
if st.button("🔄 Refresh market data"):
    st.cache_data.clear()

rows = []
details = {}
for symbol in symbols:
    try:
        df = get_klines(symbol, interval)
        df, signal, score = analyze(df)
        funding = get_funding(symbol)
        oi = get_oi(symbol)
        last = df.iloc[-1]
        rows.append({
            "Coin": symbol, "Last Price": round(float(last["close"]), 4),
            "Signal": signal, "Score": score,
            "RSI": round(float(last["rsi"]), 2),
            "Funding %": round(funding * 100, 5),
            "Open Interest (contracts)": round(oi, 3)
        })
        details[symbol] = df
    except Exception as e:
        rows.append({"Coin": symbol, "Last Price": "—", "Signal": "DATA ERROR",
                     "Score": "—", "RSI": "—", "Funding %": "—",
                     "Open Interest (contracts)": str(e)[:80]})

st.subheader("Market scanner")
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

chosen = st.selectbox("Coin chart", symbols)
if chosen in details:
    d = details[chosen].tail(100).set_index("time")
    st.subheader(f"{chosen} — closing price and moving averages")
    st.line_chart(d[["close", "ema20", "ema50"]], use_container_width=True)
    st.subheader("Latest indicator readings")
    x = d.iloc[-1]
    a, b, c = st.columns(3)
    a.metric("RSI", f"{x['rsi']:.2f}")
    b.metric("EMA 20", f"{x['ema20']:.4f}")
    c.metric("EMA 50", f"{x['ema50']:.4f}")

st.divider()
st.subheader("Paper trade log")
if "trades" not in st.session_state:
    st.session_state.trades = []
col1, col2, col3 = st.columns(3)
with col1:
    side = st.selectbox("Side", ["LONG", "SHORT"])
with col2:
    entry = st.number_input("Entry price", min_value=0.0, value=0.0, format="%.4f")
with col3:
    stop = st.number_input("Stop-loss price", min_value=0.0, value=0.0, format="%.4f")
target = st.number_input("Target price", min_value=0.0, value=0.0, format="%.4f")
if st.button("➕ Add paper trade"):
    valid = entry > 0 and stop > 0 and target > 0
    valid = valid and ((side == "LONG" and stop < entry < target) or
                       (side == "SHORT" and target < entry < stop))
    if valid:
        st.session_state.trades.append({
            "Time (UTC)": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "Side": side, "Entry": entry, "Stop": stop, "Target": target,
            "Status": "OPEN (manual paper log)"
        })
        st.success("Paper trade log में जोड़ा गया। कोई ऑर्डर नहीं लगाया गया।")
    else:
        st.error("कृपया सही कीमतें दें: LONG में Stop < Entry < Target; SHORT में Target < Entry < Stop.")
if st.session_state.trades:
    st.dataframe(pd.DataFrame(st.session_state.trades), use_container_width=True, hide_index=True)
    if st.button("Clear paper trade log"):
        st.session_state.trades = []
        st.rerun()

st.caption("Signal logic is deliberately simple: EMA20/EMA50 + VWAP + RSI vote. It does not yet use liquidation heatmaps, whale detection, or automatic execution. Data availability depends on Binance API access from the hosting region.")
