import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timezone

st.set_page_config(page_title="Crypto Futures Paper Bot", page_icon="📊", layout="wide")
st.title("📊 Crypto Futures Algo Bot — Paper Mode")
st.caption("Version 2 • Bybit public linear-futures market data • Paper only • No real orders")

st.warning("यह केवल शैक्षणिक Paper Trading prototype है। कोई वास्तविक ऑर्डर नहीं लगता और लाभ की गारंटी नहीं है।")
st.info("डेटा स्रोत: Bybit के सार्वजनिक USDT linear-futures market endpoints. इस Version में Binance order execution/API keys का उपयोग नहीं है।")

BASE = "https://api.bybit.com"
HEADERS = {"User-Agent": "CryptoPaperBot/2.0"}

def api_get(path, params):
    r = requests.get(BASE + path, params=params, headers=HEADERS, timeout=15)
    r.raise_for_status()
    data = r.json()
    if data.get("retCode") != 0:
        raise RuntimeError(f"Bybit API {data.get('retCode')}: {data.get('retMsg')}")
    return data.get("result", {})

@st.cache_data(ttl=60, show_spinner=False)
def get_klines(symbol, interval):
    result = api_get("/v5/market/kline", {
        "category": "linear", "symbol": symbol, "interval": interval, "limit": 200
    })
    rows = result.get("list", [])
    if not rows:
        raise RuntimeError("Kline API ने कोई डेटा नहीं लौटाया।")
    df = pd.DataFrame(rows, columns=["start", "open", "high", "low", "close", "volume", "turnover"])
    for c in ["open", "high", "low", "close", "volume", "turnover"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["time"] = pd.to_datetime(pd.to_numeric(df["start"]), unit="ms", utc=True)
    df = df.sort_values("time").reset_index(drop=True)
    return df

@st.cache_data(ttl=60, show_spinner=False)
def get_derivatives(symbol):
    ticker_result = api_get("/v5/market/tickers", {"category": "linear", "symbol": symbol})
    tickers = ticker_result.get("list", [])
    if not tickers:
        raise RuntimeError("Ticker API ने कोई डेटा नहीं लौटाया।")
    ticker = tickers[0]

    oi_result = api_get("/v5/market/open-interest", {
        "category": "linear", "symbol": symbol, "intervalTime": "15min", "limit": 2
    })
    oi_rows = oi_result.get("list", [])
    oi_now = float(oi_rows[0]["openInterest"]) if oi_rows else None
    oi_prev = float(oi_rows[1]["openInterest"]) if len(oi_rows) > 1 else None
    oi_change = ((oi_now - oi_prev) / oi_prev * 100) if oi_now is not None and oi_prev else None

    ratio_result = api_get("/v5/market/account-ratio", {
        "category": "linear", "symbol": symbol, "period": "15min", "limit": 1
    })
    ratio_rows = ratio_result.get("list", [])
    buy_ratio = float(ratio_rows[0]["buyRatio"]) if ratio_rows else None
    sell_ratio = float(ratio_rows[0]["sellRatio"]) if ratio_rows else None

    return {
        "last_price": float(ticker.get("lastPrice", 0)),
        "mark_price": float(ticker.get("markPrice", 0)),
        "funding_rate": float(ticker.get("fundingRate", 0)),
        "open_interest": oi_now,
        "oi_change_pct": oi_change,
        "buy_ratio": buy_ratio,
        "sell_ratio": sell_ratio,
        "turnover_24h": float(ticker.get("turnover24h", 0)),
        "volume_24h": float(ticker.get("volume24h", 0)),
    }

def analyze(df):
    d = df.copy()
    close = d["close"]
    d["ema20"] = close.ewm(span=20, adjust=False).mean()
    d["ema50"] = close.ewm(span=50, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14, min_periods=5).mean()
    loss = (-delta.clip(upper=0)).rolling(14, min_periods=5).mean()
    rs = gain / loss.where(loss != 0)
    d["rsi"] = 100 - (100 / (1 + rs))
    vol_sum = d["volume"].rolling(20, min_periods=1).sum()
    d["vwap"] = (d["close"] * d["volume"]).rolling(20, min_periods=1).sum() / vol_sum.where(vol_sum != 0)
    last = d.iloc[-1]
    score = 0
    score += 1 if last["ema20"] > last["ema50"] else -1
    score += 1 if pd.notna(last["vwap"]) and last["close"] > last["vwap"] else -1
    if pd.notna(last["rsi"]):
        score += 1 if last["rsi"] > 52 else (-1 if last["rsi"] < 48 else 0)
    signal = "LONG BIAS" if score >= 2 else ("SHORT BIAS" if score <= -2 else "WAIT")
    return d, signal, score

symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
interval_map = {"5m": "5", "15m": "15", "1h": "60", "4h": "240", "1d": "D"}
label = st.selectbox("Futures chart timeframe", list(interval_map.keys()), index=1)
interval = interval_map[label]

if st.button("🔄 Refresh market data"):
    st.cache_data.clear()

rows, details, errors = [], {}, []
for symbol in symbols:
    try:
        df = get_klines(symbol, interval)
        df, signal, score = analyze(df)
        deriv = get_derivatives(symbol)
        last = df.iloc[-1]
        rows.append({
            "Pair": symbol,
            "Last price": round(float(last["close"]), 4),
            "Signal (technical)": signal,
            "Score": score,
            "RSI": round(float(last["rsi"]), 2) if pd.notna(last["rsi"]) else "—",
            "Funding %": round(deriv["funding_rate"] * 100, 5),
            "OI change % (15m samples)": round(deriv["oi_change_pct"], 3) if deriv["oi_change_pct"] is not None else "—",
            "Long account ratio": round(deriv["buy_ratio"], 3) if deriv["buy_ratio"] is not None else "—",
            "Short account ratio": round(deriv["sell_ratio"], 3) if deriv["sell_ratio"] is not None else "—",
        })
        details[symbol] = (df, deriv)
    except Exception as e:
        rows.append({"Pair": symbol, "Last price": "—", "Signal (technical)": "DATA ERROR",
                     "Score": "—", "RSI": "—", "Funding %": "—",
                     "OI change % (15m samples)": "—", "Long account ratio": "—",
                     "Short account ratio": "—"})
        errors.append(f"{symbol}: {type(e).__name__}: {e}")

st.subheader("USDT linear-futures market scanner")
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

if errors:
    with st.expander("Data diagnostics — tap to view"):
        for err in errors:
            st.code(err)

selected = st.selectbox("Coin chart", symbols)
if selected in details:
    df, deriv = details[selected]
    chart = df.tail(120).set_index("time")
    st.subheader(f"{selected} — futures candles and indicators")
    st.line_chart(chart[["close", "ema20", "ema50"]], use_container_width=True)
    last = df.iloc[-1]
    a, b, c = st.columns(3)
    a.metric("RSI", f"{last['rsi']:.2f}" if pd.notna(last["rsi"]) else "—")
    b.metric("EMA 20", f"{last['ema20']:.4f}")
    c.metric("EMA 50", f"{last['ema50']:.4f}")
    st.subheader("Derivatives snapshot")
    x1, x2, x3 = st.columns(3)
    x1.metric("Funding rate", f"{deriv['funding_rate'] * 100:.5f}%")
    x2.metric("Open interest", f"{deriv['open_interest']:,.3f}" if deriv["open_interest"] is not None else "—")
    x3.metric("OI change (15m samples)", f"{deriv['oi_change_pct']:.3f}%" if deriv["oi_change_pct"] is not None else "—")
    st.caption("Long/Short account ratio उपलब्ध हो तो scanner table में दिखता है। यह account ratio है, पूरे बाजार की सभी positions का पूर्ण माप नहीं।")

st.divider()
st.subheader("Manual paper-trade journal")
if "trades" not in st.session_state:
    st.session_state.trades = []
c1, c2 = st.columns(2)
with c1:
    side = st.selectbox("Side", ["LONG", "SHORT"])
    entry = st.number_input("Entry price", min_value=0.0, value=0.0, format="%.4f")
    stop = st.number_input("Stop-loss price", min_value=0.0, value=0.0, format="%.4f")
with c2:
    target = st.number_input("Target price", min_value=0.0, value=0.0, format="%.4f")
    risk = st.number_input("Planned paper risk (USDT)", min_value=0.0, value=1.0, format="%.2f")
    st.caption("यह केवल मैनुअल जर्नल है; exchange order नहीं भेजता।")
if st.button("➕ Add paper trade"):
    valid = entry > 0 and stop > 0 and target > 0
    valid = valid and ((side == "LONG" and stop < entry < target) or
                       (side == "SHORT" and target < entry < stop))
    if valid:
        st.session_state.trades.append({
            "Time UTC": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "Side": side, "Entry": entry, "Stop": stop, "Target": target,
            "Risk USDT": risk, "Status": "OPEN — paper journal"
        })
        st.success("Paper journal में दर्ज हुआ। कोई वास्तविक ऑर्डर नहीं लगा।")
    else:
        st.error("LONG: Stop < Entry < Target; SHORT: Target < Entry < Stop.")
if st.session_state.trades:
    st.dataframe(pd.DataFrame(st.session_state.trades), use_container_width=True, hide_index=True)
    if st.button("Clear paper journal"):
        st.session_state.trades = []
        st.rerun()

st.caption("Not investment advice. No API keys, no exchange account connection, no real trading. Funding/OI/ratio are snapshots and can be delayed; liquidity heatmap and liquidation data are not included in V2.")
