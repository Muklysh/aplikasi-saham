import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from bs4 import BeautifulSoup
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from urllib.parse import quote
from datetime import datetime
import pytz
import json
import os

# 1. Konfigurasi Halaman
st.set_page_config(page_title="IHSG Syariah Screener & Terminal", page_icon="🕌", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WATCHLIST_FILE = os.path.join(BASE_DIR, "watchlist_saham_syariah.json")
LOCAL_CSV_FILE = os.path.join(BASE_DIR, "daftar_saham_syariah.csv")

DEFAULT_SYARIAH_TICKERS = sorted(list(set([
    "ADRO", "AMMN", "ANTM", "ASII", "BRIS", "BRPT", "CPIN", "EXCL", "ICBP", "INCO",
    "INDF", "INKP", "INTP", "ISAT", "ITMG", "JPFA", "KLBF", "MAPI", "MBMA", "MDKA",
    "MEDC", "MIKA", "NCKL", "PGAS", "PGEO", "PTBA", "SIDO", "SMGR", "TLKM", "UNTR",
    "UNVR", "AKRA", "ACES", "AMRT", "ERAA", "JSMR", "BSDE", "CTRA", "PWON", "SMRA",
    "MYOR", "TKIM", "HRUM", "EMTK", "SCMA", "MTEL", "TOWR", "TBIG", "HEAL", "SILO",
    "BUMI", "DEWA", "ENRG", "RAJA", "ELSA", "ESSA", "PNLF", "BTPS", "AUTO", "DRMA",
    "SMSM", "TAPG", "LSIP", "AALI", "DSNG", "SSMS", "TINS", "INDY", "DOID", "KKGI",
    "MBAP", "BSSR", "POWR", "KEEN", "ARKO", "CLEO", "ULTJ", "CMRY", "ROTI", "GOOD",
    "AVIA", "WTON", "WEGE", "PTPP", "ADHI", "WIKA", "DMAS", "BEST", "KIJA", "PANI",
    "CBDK", "MAPA", "RALS", "LPPF", "MIDI", "FILM", "WIFI", "INET"
])))

# 2. Helper Penyimpanan Lokal & Telegram
def load_local_watchlist():
    default_data = {
        "top_ticker": ["BRIS", "TLKM", "ADRO", "ANTM", "ENRG", "DEWA"],
        "notes": [],
        "tg_token": "",
        "tg_chat_id": ""
    }
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    if not isinstance(data.get("top_ticker"), list):
                        data["top_ticker"] = default_data["top_ticker"]
                    if not isinstance(data.get("notes"), list):
                        data["notes"] = []
                    if "tg_token" not in data:
                        data["tg_token"] = ""
                    if "tg_chat_id" not in data:
                        data["tg_chat_id"] = ""
                    return data
        except Exception:
            pass
    return default_data

def save_local_watchlist(data):
    try:
        with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        st.error(f"Gagal menyimpan file: {e}")

def send_telegram_alert(token, chat_id, message_text):
    if not token or not chat_id:
        return False, "Token atau Chat ID kosong"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message_text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        if resp.status_code == 200:
            return True, "OK"
        return False, resp.json().get("description", "Error API")
    except Exception as e:
        return False, str(e)

if "user_data" not in st.session_state:
    st.session_state.user_data = load_local_watchlist()

# 3. Sidebar Pengaturan
st.sidebar.header("🕌 Screener Saham Syariah")
enable_live = st.sidebar.toggle("Auto-Refresh Harga Atas", value=True)
refresh_interval = st.sidebar.selectbox(
    "Interval Update (Detik)",
    [15, 30, 60, 120],
    index=0,
    disabled=not enable_live
)

default_top_str = ", ".join(st.session_state.user_data.get("top_ticker", ["BRIS", "TLKM", "ADRO", "ANTM", "ENRG", "DEWA"]))
watchlist_input = st.sidebar.text_input("Pantauan Syariah Atas (Maks 6 kode)", value=default_top_str)

if st.sidebar.button("💾 Simpan Pantauan Atas"):
    codes = [t.strip().upper().replace(".JK", "") for t in watchlist_input.split(",") if t.strip()][:6]
    st.session_state.user_data["top_ticker"] = codes
    save_local_watchlist(st.session_state.user_data)
    st.sidebar.success("Tersimpan!")

st.sidebar.divider()
st.sidebar.header("📂 Sumber Daftar Emiten")
uploaded_file = st.sidebar.file_uploader("Upload CSV Daftar Saham DES / ISSI", type=["csv"])
custom_tickers = st.sidebar.text_area("Tambah Kode Saham Syariah Lain", placeholder="Contoh: BREN, CUAN, PTRO")

st.sidebar.divider()
st.sidebar.header("📲 Notifikasi Bot Telegram")
tg_token_input = st.sidebar.text_input(
    "Bot Token",
    value=st.session_state.user_data.get("tg_token", ""),
    type="password",
    placeholder="123456:ABC-DEF..."
)
tg_chat_input = st.sidebar.text_input(
    "Chat ID Anda",
    value=st.session_state.user_data.get("tg_chat_id", ""),
    placeholder="Contoh: 987654321"
)

col_tg1, col_tg2 = st.sidebar.columns(2)
with col_tg1:
    if st.button("💾 Simpan TG"):
        st.session_state.user_data["tg_token"] = tg_token_input.strip()
        st.session_state.user_data["tg_chat_id"] = tg_chat_input.strip()
        save_local_watchlist(st.session_state.user_data)
        st.sidebar.success("Tersimpan!")

with col_tg2:
    if st.button("🔔 Tes Kirim"):
        if tg_token_input and tg_chat_input:
            ok, msg = send_telegram_alert(
                tg_token_input.strip(),
                tg_chat_input.strip(),
                "✅ *Koneksi Berhasil!*\nBot Screener Saham Syariah Anda sudah terhubung."
            )
            if ok:
                st.sidebar.success("Terkirim!")
            else:
                st.sidebar.error(f"Gagal: {msg}")
        else:
            st.sidebar.warning("Isi Token & Chat ID dulu.")

# 4. Live Monitor Atas
def get_live_quotes_free(tickers):
    symbols = ["^JKSE"] + [f"{t}.JK" for t in tickers]
    quotes = []
    try:
        data = yf.download(symbols, period="2d", interval="1m", group_by="ticker", progress=False, threads=True)
        for sym in symbols:
            try:
                df_s = data[sym].dropna() if len(symbols) > 1 else data.dropna()
                if df_s.empty:
                    continue
                last_p = float(df_s["Close"].iloc[-1])
                dates = sorted(list(set(df_s.index.date)))
                if len(dates) >= 2:
                    prev_p = float(df_s[df_s.index.date == dates[-2]]["Close"].iloc[-1])
                else:
                    prev_p = float(df_s["Open"].iloc[0])

                diff = last_p - prev_p
                pct = (diff / prev_p) * 100 if prev_p > 0 else 0
                clean = "IHSG" if sym == "^JKSE" else sym.replace(".JK", "")
                quotes.append({"symbol": clean, "price": last_p, "diff": diff, "pct": pct})
            except Exception:
                continue
    except Exception:
        pass
    return quotes

run_every_sec = refresh_interval if enable_live else None

@st.fragment(run_every=run_every_sec)
def render_top_live_ticker():
    wib = pytz.timezone("Asia/Jakarta")
    now_wib = datetime.now(wib)
    jam_str = now_wib.strftime("%H:%M:%S WIB")

    is_weekday = now_wib.weekday() < 5
    is_market_hours = is_weekday and (9 <= now_wib.hour <= 16)
    status_badge = "🟢 Bursa Buka (Delay ~10-15m)" if is_market_hours else "🔴 Bursa Tutup"

    st.caption(f"**LIVE SYARIAH MONITOR** • Update: `{jam_str}` • {status_badge}")
    watch_codes = [t.strip().upper().replace(".JK", "") for t in watchlist_input.split(",") if t.strip()][:6]
    quotes = get_live_quotes_free(watch_codes)

    if quotes:
        cols = st.columns(len(quotes))
        for idx, q in enumerate(quotes):
            fmt_p = f"{q['price']:,.2f}" if q["symbol"] == "IHSG" else f"Rp {q['price']:,.0f}"
            fmt_d = f"{q['diff']:+,.2f} ({q['pct']:+.2f}%)" if q["symbol"] == "IHSG" else f"{q['diff']:+,.0f} ({q['pct']:+.2f}%)"
            cols[idx].metric(label=q["symbol"], value=fmt_p, delta=fmt_d)
    else:
        st.info("Menunggu data harga pasar...")

render_top_live_ticker()
st.divider()

# 5. Fungsi Fraksi Harga, Indikator Teknikal (VFG + Anti-Bias) & Timing
def round_to_idx_tick(price):
    if pd.isna(price) or price <= 0:
        return 0
    price = float(price)
    if price < 200:
        tick = 1
    elif price < 500:
        tick = 2
    elif price < 2000:
        tick = 5
    elif price < 5000:
        tick = 10
    else:
        tick = 25
    return int(round(price / tick) * tick)

def add_technical_indicators(df):
    df = df.copy()
    df["MA20"] = df["Close"].rolling(window=20).mean()
    df["MA50"] = df["Close"].rolling(window=50).mean()

    std20 = df["Close"].rolling(window=20).std()
    df["BB_Upper"] = df["MA20"] + (2 * std20)
    df["BB_Lower"] = df["MA20"] - (2 * std20)

    delta = df["Close"].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df["RSI"] = 100 - (100 / (1 + rs))

    ema12 = df["Close"].ewm(span=12, adjust=False).mean()
    ema26 = df["Close"].ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["MACD_Signal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    df["MACD_Hist"] = df["MACD"] - df["MACD_Signal"]

    # VFG (Volume Flow Gauge) & Filter Anti-Bias
    high_low_range = (df["High"] - df["Low"]).replace(0, np.nan)
    clv = (((df["Close"] - df["Low"]) - (df["High"] - df["Close"])) / high_low_range).fillna(0)
    avg_vol_20 = df["Volume"].rolling(window=20).mean().replace(0, np.nan)
    vol_ratio = (df["Volume"] / avg_vol_20).fillna(1.0)
    df["VFG"] = (clv * vol_ratio).ewm(span=3, adjust=False).mean()

    body_top = np.maximum(df["Open"], df["Close"])
    df["Upper_Wick_Pct"] = (((df["High"] - body_top) / high_low_range) * 100).fillna(0)
    df["Avg_Tx_20D_M"] = ((df["Close"] * df["Volume"]).rolling(window=20).mean()) / 1_000_000_000
    return df

def calculate_buy_sell_zones(hist):
    if hist is None or len(hist) < 20:
        return None
    last = hist.iloc[-1]
    curr_price = float(last["Close"])
    ma20 = float(last["MA20"]) if not pd.isna(last["MA20"]) else curr_price
    bb_upper = float(last["BB_Upper"]) if not pd.isna(last["BB_Upper"]) else curr_price * 1.05

    high_p = float(last["High"])
    low_p = float(last["Low"])
    close_p = float(last["Close"])
    pivot = (high_p + low_p + close_p) / 3
    r1 = (2 * pivot) - low_p
    r2 = pivot + (high_p - low_p)
    s1 = (2 * pivot) - high_p

    support_20d = float(hist["Low"].tail(20).min())
    resist_20d = float(hist["High"].tail(20).max())

    tr = pd.concat([
        hist["High"] - hist["Low"],
        (hist["High"] - hist["Close"].shift()).abs(),
        (hist["Low"] - hist["Close"].shift()).abs()
    ], axis=1).max(axis=1)
    atr14 = float(tr.rolling(14).mean().iloc[-1])
    if pd.isna(atr14) or atr14 == 0:
        atr14 = curr_price * 0.02

    buy_low = round_to_idx_tick(max(support_20d, min(ma20, s1) - (0.3 * atr14)))
    buy_high = round_to_idx_tick(min(curr_price, max(ma20, pivot)))
    if buy_low >= buy_high:
        buy_low = round_to_idx_tick(buy_high - atr14)

    tp1 = round_to_idx_tick(max(r1, resist_20d, buy_high + (1.5 * atr14)))
    tp2 = round_to_idx_tick(max(r2, bb_upper, tp1 + (1.5 * atr14)))
    if tp2 <= tp1:
        tp2 = round_to_idx_tick(tp1 + atr14)

    sl_price = round_to_idx_tick(min(buy_low - (1.0 * atr14), support_20d * 0.98))
    if sl_price >= buy_low:
        sl_price = round_to_idx_tick(buy_low * 0.96)

    risk_val = max(1, buy_high - sl_price)
    reward_val = max(0, tp1 - buy_high)
    rr_ratio = reward_val / risk_val

    return {
        "buy_low": buy_low,
        "buy_high": buy_high,
        "tp1": tp1,
        "tp2": tp2,
        "sl": sl_price,
        "rr_ratio": rr_ratio,
        "support_20d": round_to_idx_tick(support_20d),
        "resist_20d": round_to_idx_tick(resist_20d)
    }

def calculate_bsjp_levels(close_p):
    buy_high = round_to_idx_tick(close_p)
    buy_low = round_to_idx_tick(close_p * 0.99)
    if buy_low >= buy_high:
        buy_low = round_to_idx_tick(buy_high - 1)

    tp1_pagi = round_to_idx_tick(buy_high * 1.02)
    if tp1_pagi <= buy_high:
        tp1_pagi = round_to_idx_tick(buy_high + 2)

    tp2_pagi = round_to_idx_tick(buy_high * 1.04)
    if tp2_pagi <= tp1_pagi:
        tp2_pagi = round_to_idx_tick(tp1_pagi + 2)

    sl_pagi = round_to_idx_tick(buy_low * 0.98)
    if sl_pagi >= buy_low:
        sl_pagi = round_to_idx_tick(buy_low - 2)

    return buy_low, buy_high, tp1_pagi, tp2_pagi, sl_pagi

def get_bsjp_timing_status(close_pos, vfg_val, wick_pct, vol_spike):
    if wick_pct > 35 or vfg_val < 0:
        return "⛔ Hindari (Distribusi / Ekor Panjang)"
    if close_pos >= 0.85 and vfg_val >= 0.50 and wick_pct <= 20 and vol_spike >= 1.3:
        return "🔥 HAKA Pre-Closing (15:50-16:00 WIB)"
    if close_pos >= 0.75 and vfg_val >= 0.20 and wick_pct <= 30:
        return "🟢 Antre Bid Sore (15:35-15:50 WIB)"
    return "⏳ Pantau Closing (Tunggu Konfirmasi)"

def get_swing_timing_status(curr_p, ma20, ma50, vfg_val, wick_pct, macd_val, macd_sig, prev_hist, rsi14):
    if wick_pct > 40 or vfg_val < -0.10:
        return "⛔ Hindari (Rejection Atas)"
    if rsi14 > 68:
        return "⚠️ Tunggu Pullback (RSI Tinggi)"
    jarak_ma20 = ((curr_p - ma20) / ma20) * 100 if ma20 > 0 else 0
    if -1.5 <= jarak_ma20 <= 3.0 and curr_p >= ma50 and vfg_val >= 0.15:
        return "🎯 Buy on Weakness (Area MA20)"
    if macd_val > macd_sig and prev_hist <= 0 and vfg_val >= 0.35 and wick_pct <= 25:
        return "🚀 Entry Breakout / Golden Cross"
    if curr_p > ma20 and ma20 > ma50 and vfg_val >= 0.25:
        return "🟢 Cicil Beli (Follow Uptrend)"
    return "⏳ Pantau Support Terdekat"

    # 6. Daftar Emiten Syariah (Default / CSV Lokal / Upload)
tickers_to_scan = list(DEFAULT_SYARIAH_TICKERS)

if os.path.exists(LOCAL_CSV_FILE) and uploaded_file is None:
    try:
        df_local_csv = pd.read_csv(LOCAL_CSV_FILE)
        possible_cols = [c for c in df_local_csv.columns if c.strip().lower() in ["kode", "ticker", "code", "emiten", "symbol"]]
        if possible_cols:
            csv_tickers = df_local_csv[possible_cols[0]].dropna().astype(str).str.strip().str.upper().tolist()
            csv_tickers = [t.replace(".JK", "") for t in csv_tickers if len(t.replace(".JK", "")) == 4]
            if csv_tickers:
                tickers_to_scan = list(set(csv_tickers))
    except Exception:
        pass

if uploaded_file is not None:
    try:
        df_csv = pd.read_csv(uploaded_file)
        possible_cols = [c for c in df_csv.columns if c.strip().lower() in ["kode", "ticker", "code", "emiten", "symbol"]]
        if possible_cols:
            csv_tickers = df_csv[possible_cols[0]].dropna().astype(str).str.strip().str.upper().tolist()
            csv_tickers = [t.replace(".JK", "") for t in csv_tickers if len(t.replace(".JK", "")) == 4]
            tickers_to_scan = list(set(csv_tickers))
    except Exception as e:
        st.sidebar.error(f"Gagal membaca CSV: {e}")

if custom_tickers:
    extra = [t.strip().upper().replace(".JK", "") for t in custom_tickers.split(",") if t.strip()]
    tickers_to_scan = list(set(tickers_to_scan + extra))

watch_extra = [t.strip().upper().replace(".JK", "") for t in watchlist_input.split(",") if t.strip()]
tickers_to_scan = list(set(tickers_to_scan + watch_extra))

# 7. Fungsi Pemindai Pasar (Umum, Swing, BSJP, Rincian & Berita)
@st.cache_data(ttl=600)
def scan_market_free(ticker_list):
    results = []
    batch_size = 150
    for i in range(0, len(ticker_list), batch_size):
        batch = ticker_list[i:i + batch_size]
        jk_tickers = [f"{t}.JK" for t in batch]
        try:
            data = yf.download(jk_tickers, period="3mo", group_by="ticker", progress=False, threads=True)
        except Exception:
            continue

        for t in batch:
            jk = f"{t}.JK"
            try:
                df_t = data.dropna() if len(batch) == 1 else data[jk].dropna()
                if len(df_t) < 26:
                    continue

                df_ind = add_technical_indicators(df_t)
                last = df_ind.iloc[-1]
                prev = df_ind.iloc[-2]

                last_close = float(last["Close"])
                prev_close = float(prev["Close"])
                last_vol = float(last["Volume"])
                avg_vol_20d = float(df_ind["Volume"].tail(20).mean())

                tx_val_miliar = (last_close * last_vol) / 1_000_000_000
                change_pct = ((last_close - prev_close) / prev_close) * 100
                vol_spike = (last_vol / avg_vol_20d) if avg_vol_20d > 0 else 0

                ma20 = float(last["MA20"])
                ma50 = float(last["MA50"]) if not np.isnan(last["MA50"]) else 0.0
                rsi14 = float(last["RSI"]) if not np.isnan(last["RSI"]) else 0.0
                macd_hist = float(last["MACD_Hist"])
                prev_macd_hist = float(prev["MACD_Hist"])
                vfg_val = float(last["VFG"]) if not np.isnan(last["VFG"]) else 0.0
                wick_pct = float(last["Upper_Wick_Pct"]) if not np.isnan(last["Upper_Wick_Pct"]) else 0.0
                avg_tx_20d = float(last["Avg_Tx_20D_M"]) if not np.isnan(last["Avg_Tx_20D_M"]) else 0.0

                signals = []
                if vfg_val >= 0.50 and wick_pct <= 35:
                    signals.append("💎 Akumulasi VFG")
                elif vfg_val < -0.30:
                    signals.append("⚠️ Distribusi VFG")
                if last_close > ma20:
                    signals.append("Above MA20")
                if ma50 > 0 and last_close > ma50:
                    signals.append("Above MA50")
                if vol_spike >= 1.5 and change_pct > 0 and wick_pct <= 35:
                    signals.append("🔥 Valid Vol Spike")
                if macd_hist > 0 and prev_macd_hist <= 0:
                    signals.append("MACD Golden Cross")
                if wick_pct > 45:
                    signals.append("🚩 Ekor Atas Panjang")

                if wick_pct > 40 or vfg_val < -0.20:
                    timing_umum = "⛔ Hindari (Distribusi / Ekor Atas)"
                elif vfg_val >= 0.50 and wick_pct <= 25 and last_close > ma20:
                    timing_umum = "🚀 Entry Momentum / Breakout"
                elif last_close > ma20 and (ma50 == 0 or ma20 > ma50) and vfg_val >= 0.15:
                    timing_umum = "🟢 Cicil Beli / Buy on Weakness"
                else:
                    timing_umum = "⏳ Pantau Konfirmasi"

                results.append({
                    "Kode": t,
                    "Harga": round(last_close, 0),
                    "Change (%)": round(change_pct, 2),
                    "VFG": round(vfg_val, 2),
                    "Ekor Atas (%)": round(wick_pct, 1),
                    "Avg Tx 20D (M)": round(avg_tx_20d, 2),
                    "Nilai Transaksi (M)": round(tx_val_miliar, 2),
                    "Vol Spike (x)": round(vol_spike, 2),
                    "RSI (14)": round(rsi14, 1),
                    "MA20": round(ma20, 0),
                    "MA50": round(ma50, 0),
                    "Timing Entry": timing_umum,
                    "Sinyal Teknikal": ", ".join(signals) if signals else "Netral"
                })
            except Exception:
                continue

    df_res = pd.DataFrame(results)
    if not df_res.empty:
        df_res = df_res.sort_values(by=["VFG", "Nilai Transaksi (M)"], ascending=[False, False]).reset_index(drop=True)
    return df_res

@st.cache_data(ttl=600)
def scan_swing_syariah(ticker_list):
    swing_results = []
    batch_size = 150
    for i in range(0, len(ticker_list), batch_size):
        batch = ticker_list[i:i + batch_size]
        jk_tickers = [f"{t}.JK" for t in batch]
        try:
            data = yf.download(jk_tickers, period="4mo", group_by="ticker", progress=False, threads=True)
        except Exception:
            continue

        for t in batch:
            jk = f"{t}.JK"
            try:
                df_t = data.dropna() if len(batch) == 1 else data[jk].dropna()
                if len(df_t) < 55:
                    continue

                df_ind = add_technical_indicators(df_t)
                last = df_ind.iloc[-1]
                prev = df_ind.iloc[-2]

                curr_p = float(last["Close"])
                prev_p = float(prev["Close"])
                vol = float(last["Volume"])

                ma20 = float(last["MA20"])
                ma50 = float(last["MA50"])
                rsi14 = float(last["RSI"]) if not np.isnan(last["RSI"]) else 50.0
                macd_val = float(last["MACD"])
                macd_sig = float(last["MACD_Signal"])
                macd_hist = float(last["MACD_Hist"])
                prev_hist = float(prev["MACD_Hist"])
                vfg_val = float(last["VFG"]) if not np.isnan(last["VFG"]) else 0.0
                wick_pct = float(last["Upper_Wick_Pct"]) if not np.isnan(last["Upper_Wick_Pct"]) else 0.0
                avg_tx_20d = float(last["Avg_Tx_20D_M"]) if not np.isnan(last["Avg_Tx_20D_M"]) else 0.0

                tx_val_miliar = (curr_p * vol) / 1_000_000_000
                change_pct = ((curr_p - prev_p) / prev_p) * 100

                setup_tags = []
                skor_swing = 0

                if curr_p > ma20 and ma20 > ma50:
                    setup_tags.append("Strong Uptrend")
                    skor_swing += 3
                elif curr_p > ma50:
                    setup_tags.append("Above MA50")
                    skor_swing += 1

                jarak_ma20_pct = ((curr_p - ma20) / ma20) * 100 if ma20 > 0 else 0
                if -1.5 <= jarak_ma20_pct <= 4.0 and curr_p >= ma50:
                    setup_tags.append("Near MA20")
                    skor_swing += 2

                if macd_val > macd_sig and prev_hist <= 0:
                    setup_tags.append("MACD Golden Cross")
                    skor_swing += 3
                elif macd_val > macd_sig and macd_hist > prev_hist:
                    setup_tags.append("MACD Bullish")
                    skor_swing += 1

                if vfg_val >= 0.40 and wick_pct <= 30:
                    setup_tags.append("💎 Valid VFG")
                    skor_swing += 2
                elif vfg_val >= 0.15:
                    skor_swing += 1

                if 45 <= rsi14 <= 68:
                    skor_swing += 2

                zones = calculate_buy_sell_zones(df_ind)
                if not zones:
                    continue

                timing_sw = get_swing_timing_status(
                    curr_p, ma20, ma50, vfg_val, wick_pct, macd_val, macd_sig, prev_hist, rsi14
                )

                swing_results.append({
                    "Kode": t,
                    "Harga": round(curr_p, 0),
                    "Change (%)": round(change_pct, 2),
                    "VFG": round(vfg_val, 2),
                    "Ekor Atas (%)": round(wick_pct, 1),
                    "RSI (14)": round(rsi14, 1),
                    "Jarak MA20 (%)": round(jarak_ma20_pct, 1),
                    "Transaksi (M)": round(tx_val_miliar, 2),
                    "Avg Tx 20D (M)": round(avg_tx_20d, 2),
                    "Area Beli Swing": f"{zones['buy_low']:,} - {zones['buy_high']:,}",
                    "Target TP1": zones["tp1"],
                    "Target TP2": zones["tp2"],
                    "Stop Loss": zones["sl"],
                    "R/R (TP1)": round(zones["rr_ratio"], 2),
                    "Skor Swing": skor_swing,
                    "Timing Entry": timing_sw,
                    "Setup Swing": ", ".join(setup_tags) if setup_tags else "Konsolidasi"
                })
            except Exception:
                continue

    df_swing = pd.DataFrame(swing_results)
    if not df_swing.empty:
        df_swing = df_swing.sort_values(
            by=["Skor Swing", "VFG", "R/R (TP1)"],
            ascending=[False, False, False]
        ).reset_index(drop=True)
    return df_swing

@st.cache_data(ttl=300)
def scan_bsjp_syariah(ticker_list):
    bsjp_results = []
    batch_size = 150
    for i in range(0, len(ticker_list), batch_size):
        batch = ticker_list[i:i + batch_size]
        jk_tickers = [f"{t}.JK" for t in batch]
        try:
            data = yf.download(jk_tickers, period="2mo", group_by="ticker", progress=False, threads=True)
        except Exception:
            continue

        for t in batch:
            jk = f"{t}.JK"
            try:
                df_t = data.dropna() if len(batch) == 1 else data[jk].dropna()
                if len(df_t) < 25:
                    continue

                df_ind = add_technical_indicators(df_t)
                last = df_ind.iloc[-1]
                prev = df_ind.iloc[-2]

                open_p = float(last["Open"])
                high_p = float(last["High"])
                low_p = float(last["Low"])
                close_p = float(last["Close"])
                prev_close = float(prev["Close"])
                vol = float(last["Volume"])
                avg_vol_15d = float(df_ind["Volume"].tail(15).mean())

                vfg_val = float(last["VFG"]) if not np.isnan(last["VFG"]) else 0.0
                wick_pct = float(last["Upper_Wick_Pct"]) if not np.isnan(last["Upper_Wick_Pct"]) else 0.0
                avg_tx_20d = float(last["Avg_Tx_20D_M"]) if not np.isnan(last["Avg_Tx_20D_M"]) else 0.0

                tx_val_miliar = (close_p * vol) / 1_000_000_000
                change_pct = ((close_p - prev_close) / prev_close) * 100
                vol_spike = (vol / avg_vol_15d) if avg_vol_15d > 0 else 0

                day_range = high_p - low_p
                close_pos = ((close_p - low_p) / day_range) if day_range > 0 else 0

                b_low, b_high, tp1, tp2, sl = calculate_bsjp_levels(close_p)
                timing_status = get_bsjp_timing_status(close_pos, vfg_val, wick_pct, vol_spike)

                skor = 0
                if close_pos >= 0.80:
                    skor += 2
                elif close_pos >= 0.65:
                    skor += 1
                if vol_spike >= 1.5:
                    skor += 2
                elif vol_spike >= 1.1:
                    skor += 1
                if vfg_val >= 0.50:
                    skor += 2
                elif vfg_val >= 0.20:
                    skor += 1
                if wick_pct <= 25:
                    skor += 1
                if 1.0 <= change_pct <= 10.0 and close_p > open_p:
                    skor += 1

                bsjp_results.append({
                    "Kode": t,
                    "Harga": round(close_p, 0),
                    "Change (%)": round(change_pct, 2),
                    "VFG": round(vfg_val, 2),
                    "Ekor Atas (%)": round(wick_pct, 1),
                    "Close Strength (%)": round(close_pos * 100, 1),
                    "Vol Spike (x)": round(vol_spike, 2),
                    "Transaksi (M)": round(tx_val_miliar, 2),
                    "Avg Tx 20D (M)": round(avg_tx_20d, 2),
                    "Area Beli Sore": f"{b_low:,} - {b_high:,}",
                    "Jual Pagi TP1": tp1,
                    "Jual Pagi TP2": tp2,
                    "Stop Loss": sl,
                    "Skor BSJP": skor,
                    "Timing Entry": timing_status
                })
            except Exception:
                continue

    df_bsjp = pd.DataFrame(bsjp_results)
    if not df_bsjp.empty:
        df_bsjp = df_bsjp.sort_values(
            by=["Skor BSJP", "VFG", "Vol Spike (x)"],
            ascending=[False, False, False]
        ).reset_index(drop=True)
    return df_bsjp

@st.cache_data(ttl=1800)
def get_stock_details(ticker_code):
    stock = yf.Ticker(f"{ticker_code}.JK")
    info = stock.info
    hist = stock.history(period="6mo")
    if not hist.empty:
        hist = add_technical_indicators(hist)
    return info, hist

@st.cache_data(ttl=900)
def get_stock_news(ticker_code, company_name=""):
    query = quote(f"saham {ticker_code} {company_name} BEI")
    url = f"https://news.google.com/rss/search?q={query}&hl=id&gl=ID&ceid=ID:id"
    news_list = []
    try:
        resp = requests.get(url, timeout=10)
        soup = BeautifulSoup(resp.content, features="xml")
        for item in soup.find_all("item")[:10]:
            news_list.append({
                "title": item.title.text,
                "link": item.link.text,
                "pubDate": item.pubDate.text,
                "source": item.source.text if item.source else "Berita Pasar"
            })
    except Exception:
        pass
    return news_list

with st.spinner(f"Memindai {len(tickers_to_scan)} saham syariah IHSG..."):
    df_all = scan_market_free(tickers_to_scan)

# 8. Navigasi 6 Tab Utama
tab1, tab_swing, tab_bsjp, tab2, tab3, tab4 = st.tabs([
    "🕌 Screener Umum",
    "📈 Screener Swing (Multi-Hari)",
    "🌅 Screener BSJP (Beli Sore Jual Pagi)",
    "🔍 Rincian Saham, Grafik & Berita",
    "🧮 Kalkulator Risk & Average",
    "📝 Watchlist & Trading Plan"
])

# TAB 1: SCREENER UMUM
with tab1:
    st.subheader("Filter Likuiditas, VFG & Anti-Bias Saham Syariah")
    f_col1, f_col2, f_col3, f_col4, f_col5 = st.columns(5)
    with f_col1:
        min_val = st.number_input("Min. Transaksi Hari Ini (M)", min_value=0.0, value=5.0, step=2.0)
    with f_col2:
        min_vfg = st.slider("Min. VFG (Arus Volume)", -2.0, 3.0, 0.2, 0.1)
    with f_col3:
        max_wick = st.slider("Maks. Ekor Atas (%)", 10, 100, 40, 5)
    with f_col4:
        rsi_min, rsi_max = st.slider("Rentang RSI (14)", 0, 100, (30, 75))
    with f_col5:
        trend_filter = st.selectbox("Filter Tren", ["Semua", "Harga > MA20", "Harga > MA50", "Harga > MA20 & MA50"])

    if not df_all.empty:
        df_filtered = df_all[
            (df_all["Nilai Transaksi (M)"] >= min_val) &
            (df_all["Avg Tx 20D (M)"] >= 2.0) &
            (df_all["VFG"] >= min_vfg) &
            (df_all["Ekor Atas (%)"] <= max_wick) &
            (df_all["RSI (14)"] >= rsi_min) &
            (df_all["RSI (14)"] <= rsi_max)
        ].copy()

        if trend_filter == "Harga > MA20":
            df_filtered = df_filtered[df_filtered["Harga"] > df_filtered["MA20"]]
        elif trend_filter == "Harga > MA50":
            df_filtered = df_filtered[(df_filtered["MA50"] > 0) & (df_filtered["Harga"] > df_filtered["MA50"])]
        elif trend_filter == "Harga > MA20 & MA50":
            df_filtered = df_filtered[(df_filtered["Harga"] > df_filtered["MA20"]) & (df_filtered["MA50"] > 0) & (df_filtered["Harga"] > df_filtered["MA50"])]

        c_info, c_dl = st.columns([3, 1])
        c_info.markdown(f"Menampilkan **{len(df_filtered)}** saham syariah lolos filter VFG & Anti-Bias.")
        c_dl.download_button(
            label="📥 Export CSV Syariah",
            data=df_filtered.to_csv(index=False).encode("utf-8-sig"),
            file_name="screener_saham_syariah_vfg.csv",
            mime="text/csv"
        )

        st.dataframe(
            df_filtered.style.format({
                "Harga": "{:,.0f}",
                "Change (%)": "{:+.2f}%",
                "VFG": "{:+.2f}",
                "Ekor Atas (%)": "{:.1f}%",
                "Avg Tx 20D (M)": "Rp {:,.2f} M",
                "Nilai Transaksi (M)": "Rp {:,.2f} M",
                "Vol Spike (x)": "{:.2f}x",
                "RSI (14)": "{:.1f}",
                "MA20": "{:,.0f}",
                "MA50": "{:,.0f}"
            }),
            width="stretch",
            height=420
        )
    else:
        st.warning("Gagal memuat data pasar.")

# TAB SWING: SCREENER SWING TRADING SYARIAH
with tab_swing:
    st.subheader("📈 Screener Saham Syariah — Swing Trading (Multi-Hari / Mingguan)")
    st.caption("Menyaring saham syariah dalam fase *Uptrend* sehat dengan VFG positif, ekor atas terkendali, dan rasio *Risk/Reward* terukur.")

    sw_col1, sw_col2, sw_col3, sw_col4, sw_col5 = st.columns(5)
    with sw_col1:
        swing_min_val = st.number_input("Min. Transaksi Swing (M)", min_value=1.0, value=5.0, step=2.0)
    with sw_col2:
        swing_min_vfg = st.slider("Min. VFG Swing", -1.0, 2.5, 0.15, 0.05)
    with sw_col3:
        swing_max_wick = st.slider("Maks. Ekor Atas Swing (%)", 10, 80, 35, 5)
    with sw_col4:
        swing_rsi_range = st.slider("Rentang RSI Swing", 30, 80, (45, 68))
    with sw_col5:
        swing_min_rr = st.slider("Min. Risk/Reward", 0.5, 4.0, 1.2, 0.1)

    with st.spinner("Memindai kandidat Swing Trading saham syariah..."):
        df_swing_all = scan_swing_syariah(tickers_to_scan)

    if not df_swing_all.empty:
        df_swing_filtered = df_swing_all[
            (df_swing_all["Transaksi (M)"] >= swing_min_val) &
            (df_swing_all["Avg Tx 20D (M)"] >= 2.0) &
            (df_swing_all["VFG"] >= swing_min_vfg) &
            (df_swing_all["Ekor Atas (%)"] <= swing_max_wick) &
            (df_swing_all["RSI (14)"] >= swing_rsi_range[0]) &
            (df_swing_all["RSI (14)"] <= swing_rsi_range[1]) &
            (df_swing_all["R/R (TP1)"] >= swing_min_rr) &
            (df_swing_all["Skor Swing"] >= 4)
        ].copy()

        st.markdown(f"Ditemukan **{len(df_swing_filtered)}** kandidat Swing syariah bebas bias:")
        st.dataframe(
            df_swing_filtered.style.format({
                "Harga": "{:,.0f}",
                "Change (%)": "{:+.2f}%",
                "VFG": "{:+.2f}",
                "Ekor Atas (%)": "{:.1f}%",
                "RSI (14)": "{:.1f}",
                "Jarak MA20 (%)": "{:+.1f}%",
                "Transaksi (M)": "Rp {:,.2f} M",
                "Avg Tx 20D (M)": "Rp {:,.2f} M",
                "Target TP1": "{:,.0f}",
                "Target TP2": "{:,.0f}",
                "Stop Loss": "{:,.0f}",
                "R/R (TP1)": "1 : {:.2f}"
            }),
            width="stretch",
            height=380
        )

        if not df_swing_filtered.empty:
            st.markdown("#### ⚡ Aksi Cepat Kandidat Swing")
            act_sw1, act_sw2, act_sw3 = st.columns([2, 1, 1])
            with act_sw1:
                chosen_swing = st.selectbox("Pilih Emiten Swing:", df_swing_filtered["Kode"].tolist(), key="select_swing_plan")
            with act_sw2:
                st.write("")
                st.write("")
                if st.button("➕ Simpan ke Plan Swing"):
                    row_sw = df_swing_filtered[df_swing_filtered["Kode"] == chosen_swing].iloc[0]
                    new_swing_plan = {
                        "Tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "Kode": chosen_swing,
                        "Area Beli": row_sw["Area Beli Swing"],
                        "TP": f"{row_sw['Target TP1']} / {row_sw['Target TP2']}",
                        "SL": str(row_sw["Stop Loss"]),
                        "Status": "Waiting",
                        "Catatan": f"Swing ({row_sw['Timing Entry']} | VFG {row_sw['VFG']:+.2f})"
                    }
                    st.session_state.user_data["notes"].append(new_swing_plan)
                    save_local_watchlist(st.session_state.user_data)
                    st.success(f"✅ Plan Swing **{chosen_swing}** berhasil masuk ke Tab Watchlist & Trading Plan!")
            with act_sw3:
                st.write("")
                st.write("")
                if st.button("📲 Kirim Swing ke TG"):
                    token = st.session_state.user_data.get("tg_token", "")
                    chat_id = st.session_state.user_data.get("tg_chat_id", "")
                    if not token or not chat_id:
                        st.warning("⚠️ Simpan Token & Chat ID di sidebar dulu.")
                    else:
                        row_sw = df_swing_filtered[df_swing_filtered["Kode"] == chosen_swing].iloc[0]
                        msg_sw = (
                            f"📈 *RADAR SWING SYARIAH: {chosen_swing}*\n"
                            f"Harga: Rp {row_sw['Harga']:,.0f} ({row_sw['Change (%)']:+.2f}%)\n"
                            f"• ⏱️ Timing: *{row_sw['Timing Entry']}*\n"
                            f"• 💎 VFG: `{row_sw['VFG']:+.2f}` | Ekor Atas: `{row_sw['Ekor Atas (%)']}%`\n"
                            f"• 🟢 Area Beli: `{row_sw['Area Beli Swing']}`\n"
                            f"• 🔵 Target TP1 / TP2: `{row_sw['Target TP1']:,.0f}` / `{row_sw['Target TP2']:,.0f}`\n"
                            f"• 🔴 Stop Loss: `{row_sw['Stop Loss']:,.0f}` (R/R `1:{row_sw['R/R (TP1)']}`)\n"
                            f"• 👉 [Lihat Chart & Orderbook Stockbit](https://stockbit.com/symbol/{chosen_swing})"
                        )
                        ok, err = send_telegram_alert(token, chat_id, msg_sw)
                        if ok:
                            st.toast(f"✅ Sinyal Swing {chosen_swing} terkirim ke Telegram!")
                        else:
                            st.error(f"Gagal kirim: {err}")
    else:
        st.info("Belum ada emiten syariah yang memenuhi kriteria Swing saat ini.")

# TAB BSJP: BELI SORE JUAL PAGI
with tab_bsjp:
    st.subheader("🌅 Screener Saham Syariah — Beli Sore Jual Pagi (BSJP)")
    st.caption("Menyaring saham syariah dengan penutupan kuat (*Close near High*), VFG positif, ekor atas tipis, dan lonjakan volume.")

    b_col1, b_col2, b_col3, b_col4, b_col5 = st.columns(5)
    with b_col1:
        bsjp_min_val = st.number_input("Min. Transaksi BSJP (M)", min_value=1.0, value=5.0, step=2.0)
    with b_col2:
        bsjp_min_vfg = st.slider("Min. VFG BSJP", -1.0, 3.0, 0.20, 0.05)
    with b_col3:
        bsjp_max_wick = st.slider("Maks. Ekor Atas BSJP (%)", 5, 60, 30, 5)
    with b_col4:
        bsjp_min_close_pos = st.slider("Min. Close Strength (%)", 50, 100, 75, 5)
    with b_col5:
        bsjp_min_spike = st.slider("Min. Vol Spike BSJP (x)", 0.5, 5.0, 1.1, 0.1)

    with st.spinner("Menganalisis kandidat BSJP saham syariah..."):
        df_bsjp_all = scan_bsjp_syariah(tickers_to_scan)

    if not df_bsjp_all.empty:
        df_bsjp_filtered = df_bsjp_all[
            (df_bsjp_all["Transaksi (M)"] >= bsjp_min_val) &
            (df_bsjp_all["Avg Tx 20D (M)"] >= 2.0) &
            (df_bsjp_all["VFG"] >= bsjp_min_vfg) &
            (df_bsjp_all["Ekor Atas (%)"] <= bsjp_max_wick) &
            (df_bsjp_all["Close Strength (%)"] >= bsjp_min_close_pos) &
            (df_bsjp_all["Vol Spike (x)"] >= bsjp_min_spike) &
            (df_bsjp_all["Change (%)"] > 0) &
            (df_bsjp_all["Change (%)"] <= 12.0)
        ].copy()

        st.markdown(f"Ditemukan **{len(df_bsjp_filtered)}** kandidat BSJP syariah lolos filter VFG:")
        st.dataframe(
            df_bsjp_filtered.style.format({
                "Harga": "{:,.0f}",
                "Change (%)": "{:+.2f}%",
                "VFG": "{:+.2f}",
                "Ekor Atas (%)": "{:.1f}%",
                "Close Strength (%)": "{:.1f}%",
                "Vol Spike (x)": "{:.2f}x",
                "Transaksi (M)": "Rp {:,.2f} M",
                "Avg Tx 20D (M)": "Rp {:,.2f} M",
                "Jual Pagi TP1": "{:,.0f}",
                "Jual Pagi TP2": "{:,.0f}",
                "Stop Loss": "{:,.0f}"
            }),
            width="stretch",
            height=360
        )

        if not df_bsjp_filtered.empty:
            st.markdown("#### ⚡ Simpan Kandidat BSJP ke Trading Plan")
            s_col1, s_col2 = st.columns([2, 1])
            with s_col1:
                chosen_bsjp = st.selectbox("Pilih Emiten BSJP:", df_bsjp_filtered["Kode"].tolist(), key="select_bsjp_plan")
            with s_col2:
                st.write("")
                st.write("")
                if st.button("➕ Masukkan ke Plan BSJP"):
                    row_b = df_bsjp_filtered[df_bsjp_filtered["Kode"] == chosen_bsjp].iloc[0]
                    new_bsjp_plan = {
                        "Tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "Kode": chosen_bsjp,
                        "Area Beli": row_b["Area Beli Sore"],
                        "TP": f"{row_b['Jual Pagi TP1']} / {row_b['Jual Pagi TP2']}",
                        "SL": str(row_b["Stop Loss"]),
                        "Status": "Waiting",
                        "Catatan": f"BSJP ({row_b['Timing Entry']} | VFG {row_b['VFG']:+.2f})"
                    }
                    st.session_state.user_data["notes"].append(new_bsjp_plan)
                    save_local_watchlist(st.session_state.user_data)
                    st.success(f"✅ Plan BSJP **{chosen_bsjp}** berhasil ditambahkan ke Tab Watchlist & Trading Plan!")

            st.divider()
            st.markdown("#### 📲 Kirim Radar Sinyal BSJP ke Telegram")
            tg_col1, tg_col2 = st.columns([2, 1])
            with tg_col1:
                if len(df_bsjp_filtered) > 1:
                    top_n_send = st.slider(
                        "Jumlah kandidat teratas yang dikirim:",
                        1,
                        min(10, len(df_bsjp_filtered)),
                        min(5, len(df_bsjp_filtered))
                    )
                else:
                    top_n_send = 1
                    st.info("Tersedia 1 kandidat BSJP yang siap dikirim.")
            with tg_col2:
                st.write("")
                st.write("")
                if st.button("🚀 Kirim Sinyal BSJP ke Telegram"):
                    token = st.session_state.user_data.get("tg_token", "")
                    chat_id = st.session_state.user_data.get("tg_chat_id", "")
                    if not token or not chat_id:
                        st.warning("⚠️ Isi dan simpan Bot Token & Chat ID di sidebar kiri terlebih dahulu.")
                    else:
                        wib = pytz.timezone("Asia/Jakarta")
                        waktu_skrg = datetime.now(wib).strftime("%d %b %Y • %H:%M WIB")
                        pesan = f"🌅 *RADAR SINYAL BSJP SYARIAH*\n🕒 _{waktu_skrg}_\n\n"

                        for _, r in df_bsjp_filtered.head(top_n_send).iterrows():
                            kd = r["Kode"]
                            pesan += (
                                f"🕌 *{kd}* (Rp {r['Harga']:,.0f} | {r['Change (%)']:+.2f}%)\n"
                                f"• ⏱️ Timing: *{r['Timing Entry']}*\n"
                                f"• 💎 VFG: `{r['VFG']:+.2f}` | Ekor Atas: `{r['Ekor Atas (%)']}%`\n"
                                f"• 🟢 Area Beli Sore: `{r['Area Beli Sore']}`\n"
                                f"• 🔵 Jual Pagi TP1/TP2: `{r['Jual Pagi TP1']:,.0f}` / `{r['Jual Pagi TP2']:,.0f}`\n"
                                f"• 🔴 Stop Loss: `{r['Stop Loss']:,.0f}` | Spike: `{r['Vol Spike (x)']}x`\n"
                                f"• 👉 [Buka Orderbook di Stockbit](https://stockbit.com/symbol/{kd})\n\n"
                            )

                        ok, err_msg = send_telegram_alert(token, chat_id, pesan)
                        if ok:
                            st.success(f"✅ {top_n_send} sinyal BSJP berhasil dikirim ke Telegram Anda!")
                        else:
                            st.error(f"Gagal mengirim pesan: {err_msg}")
    else:
        st.info("Belum ada saham yang memenuhi kriteria BSJP saat ini.")

# TAB 2: RINCIAN SAHAM, GRAFIK 5 PANEL (TERMASUK VFG) & BERITA
with tab2:
    available_codes = df_all["Kode"].tolist() if not df_all.empty else DEFAULT_SYARIAH_TICKERS
    col_sel, col_opt1, col_opt2 = st.columns([2, 1.5, 1.5])
    with col_sel:
        selected_stock = st.selectbox("Pilih Kode Saham Syariah:", available_codes)
    with col_opt1:
        show_bb = st.checkbox("Tampilkan Bollinger Bands (20,2)", value=True)
    with col_opt2:
        show_zones = st.checkbox("Tampilkan Garis Area Beli/Jual", value=True)

    if selected_stock:
        with st.spinner(f"Memuat rincian, area beli/jual & berita {selected_stock}..."):
            info, hist = get_stock_details(selected_stock)
            company_name = info.get("longName", selected_stock)

            st.markdown(f"### 🕌 {company_name} (`{selected_stock}.JK`)")
            st.caption(f"Sektor: **{info.get('sector', '-')}** | Industri: **{info.get('industry', '-')}**")

            m1, m2, m3, m4, m5 = st.columns(5)
            curr_p = info.get("currentPrice") or info.get("regularMarketPrice", 0)
            mcap = info.get("marketCap", 0) / 1_000_000_000_000
            pe = info.get("trailingPE", None)
            pbv = info.get("priceToBook", None)
            div_y = info.get("dividendYield", None)

            m1.metric("Harga Terakhir", f"Rp {curr_p:,.0f}")
            m2.metric("Market Cap", f"Rp {mcap:,.2f} T")
            m3.metric("PER", f"{pe:.2f}x" if pe else "N/A")
            m4.metric("PBV", f"{pbv:.2f}x" if pbv else "N/A")
            m5.metric("Div. Yield", f"{div_y*100:.2f}%" if div_y else "N/A")

            zones = calculate_buy_sell_zones(hist)
            if zones:
                st.markdown("#### 🎯 Estimasi Area Beli & Jual (Berbasis Teknikal & Fraksi BEI)")
                z1, z2, z3, z4, z5 = st.columns([1.3, 1.2, 1.2, 1.1, 1.2])

                z1.success(f"**🟢 Area Beli (Buy Zone)**\n\n**Rp {zones['buy_low']:,} – {zones['buy_high']:,}**")
                z2.info(f"**🔵 Area Jual 1 (TP 1)**\n\n**Rp {zones['tp1']:,}** (+{((zones['tp1']-zones['buy_high'])/max(1,zones['buy_high']))*100:.1f}%)")
                z3.info(f"**🟣 Area Jual 2 (TP 2)**\n\n**Rp {zones['tp2']:,}** (+{((zones['tp2']-zones['buy_high'])/max(1,zones['buy_high']))*100:.1f}%)")
                z4.error(f"**🔴 Stop Loss (SL)**\n\n**Rp {zones['sl']:,}** (-{((zones['buy_high']-zones['sl'])/max(1,zones['buy_high']))*100:.1f}%)")

                with z5:
                    st.metric("Risk / Reward (TP1)", f"1 : {zones['rr_ratio']:.2f}")
                    if st.button("➕ Simpan ke Plan", key=f"btn_save_plan_{selected_stock}"):
                        new_entry = {
                            "Tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "Kode": selected_stock,
                            "Area Beli": f"{zones['buy_low']} - {zones['buy_high']}",
                            "TP": f"{zones['tp1']} / {zones['tp2']}",
                            "SL": str(zones['sl']),
                            "Status": "Waiting",
                            "Catatan": f"Auto-Zone (R/R 1:{zones['rr_ratio']:.2f} | Sup20: {zones['support_20d']})"
                        }
                        st.session_state.user_data["notes"].append(new_entry)
                        save_local_watchlist(st.session_state.user_data)
                        st.toast(f"✅ Trading plan {selected_stock} tersimpan ke Tab Watchlist!")

                    st.link_button("📈 Buka di Stockbit", f"https://stockbit.com/symbol/{selected_stock}")

            st.divider()

            left_col, right_col = st.columns([1.45, 1])
            with left_col:
                if not hist.empty:
                    fig = make_subplots(
                        rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.025,
                        row_heights=[0.42, 0.13, 0.15, 0.15, 0.15]
                    )
                    fig.add_trace(go.Candlestick(x=hist.index, open=hist['Open'], high=hist['High'], low=hist['Low'], close=hist['Close'], name="Harga"), row=1, col=1)
                    fig.add_trace(go.Scatter(x=hist.index, y=hist['MA20'], line=dict(color='orange', width=1.2), name="MA20"), row=1, col=1)
                    fig.add_trace(go.Scatter(x=hist.index, y=hist['MA50'], line=dict(color='cyan', width=1.2), name="MA50"), row=1, col=1)

                    if show_bb:
                        fig.add_trace(go.Scatter(x=hist.index, y=hist['BB_Upper'], line=dict(color='gray', width=1, dash='dot'), name="BB Upper"), row=1, col=1)
                        fig.add_trace(go.Scatter(x=hist.index, y=hist['BB_Lower'], line=dict(color='gray', width=1, dash='dot'), name="BB Lower"), row=1, col=1)

                    if show_zones and zones:
                        fig.add_hrect(y0=zones["buy_low"], y1=zones["buy_high"], fillcolor="green", opacity=0.12, line_width=0, row=1, col=1)
                        fig.add_hline(y=zones["buy_high"], line_dash="dash", line_color="green", annotation_text="Buy Zone", row=1, col=1)
                        fig.add_hline(y=zones["tp1"], line_dash="dash", line_color="dodgerblue", annotation_text="TP 1", row=1, col=1)
                        fig.add_hline(y=zones["sl"], line_dash="dash", line_color="red", annotation_text="Stop Loss", row=1, col=1)

                    colors_vol = ['green' if c >= o else 'red' for c, o in zip(hist['Close'], hist['Open'])]
                    fig.add_trace(go.Bar(x=hist.index, y=hist['Volume'], marker_color=colors_vol, name="Volume"), row=2, col=1)

                    fig.add_trace(go.Scatter(x=hist.index, y=hist['RSI'], line=dict(color='purple', width=1.3), name="RSI (14)"), row=3, col=1)
                    fig.add_hline(y=70, line_dash="dash", line_color="red", row=3, col=1)
                    fig.add_hline(y=30, line_dash="dash", line_color="green", row=3, col=1)

                    macd_colors = ['green' if val >= 0 else 'red' for val in hist['MACD_Hist']]
                    fig.add_trace(go.Bar(x=hist.index, y=hist['MACD_Hist'], marker_color=macd_colors, name="MACD Hist"), row=4, col=1)
                    fig.add_trace(go.Scatter(x=hist.index, y=hist['MACD'], line=dict(color='blue', width=1.2), name="MACD"), row=4, col=1)
                    fig.add_trace(go.Scatter(x=hist.index, y=hist['MACD_Signal'], line=dict(color='orange', width=1.2), name="Signal"), row=4, col=1)

                    vfg_colors = ['teal' if val >= 0 else 'crimson' for val in hist['VFG']]
                    fig.add_trace(go.Bar(x=hist.index, y=hist['VFG'], marker_color=vfg_colors, name="VFG Flow"), row=5, col=1)
                    fig.add_hline(y=0, line_color="gray", line_width=1, row=5, col=1)
                    fig.add_hline(y=0.5, line_dash="dot", line_color="green", row=5, col=1)

                    fig.update_yaxes(title_text="RSI", row=3, col=1)
                    fig.update_yaxes(title_text="MACD", row=4, col=1)
                    fig.update_yaxes(title_text="VFG", row=5, col=1)
                    fig.update_layout(xaxis_rangeslider_visible=False, height=780, margin=dict(l=10, r=10, t=15, b=10))
                    st.plotly_chart(fig, width="stretch")

                with st.expander("📄 Profil Perusahaan & Rentang 52 Minggu"):
                    st.write(info.get("longBusinessSummary", "Deskripsi tidak tersedia."))
                    st.write(f"**52-Week High:** Rp {info.get('fiftyTwoWeekHigh', 0):,.0f} | **52-Week Low:** Rp {info.get('fiftyTwoWeekLow', 0):,.0f}")

            with right_col:
                st.markdown(f"#### 📰 Berita Terkini ({selected_stock})")
                clean_name = company_name.replace("PT ", "").replace("Tbk", "").strip().split()[0]
                news_items = get_stock_news(selected_stock, clean_name)
                if news_items:
                    for n in news_items:
                        st.markdown(f"**[{n['title']}]({n['link']})**")
                        st.caption(f"🗞️ {n['source']} • {n['pubDate'][:16]}")
                        st.markdown("---")
                else:
                    st.info("Belum ada berita terbaru ditemukan.")

# TAB 3: KALKULATOR RISK & AVERAGE
with tab3:
    calc_col1, calc_col2 = st.columns(2)

    with calc_col1:
        st.subheader("🎯 Kalkulator Position Sizing & Risk/Reward")
        modal_total = st.number_input("Total Modal Trading (Rp)", min_value=100_000, value=10_000_000, step=500_000)
        risk_pct = st.slider("Maksimal Risiko per Trade (%)", 0.5, 10.0, 2.0, 0.5)
        entry_price = st.number_input("Harga Entry (Rp)", min_value=1, value=700, step=5)
        sl_price = st.number_input("Harga Stop Loss / Cut Loss (Rp)", min_value=1, value=665, step=5)
        tp_price = st.number_input("Target Take Profit (Rp)", min_value=1, value=780, step=5)

        if entry_price > sl_price:
            max_loss_rp = modal_total * (risk_pct / 100)
            risk_per_share = entry_price - sl_price
            reward_per_share = tp_price - entry_price
            rr_ratio = reward_per_share / risk_per_share if risk_per_share > 0 else 0

            max_shares = int(max_loss_rp // risk_per_share)
            max_lots = max_shares // 100

            total_buy_value = max_lots * 100 * entry_price
            actual_loss_rp = max_lots * 100 * risk_per_share
            potential_profit = max_lots * 100 * reward_per_share
            sl_pct = ((entry_price - sl_price) / entry_price) * 100
            tp_pct = ((tp_price - entry_price) / entry_price) * 100

            st.info(
                f"**Rekomendasi Ukuran Posisi:**\n"
                f"- Maksimal Beli: **{max_lots:,} Lot** (Nilai Beli: **Rp {total_buy_value:,.0f}**)\n"
                f"- Batas Kerugian (SL): **-Rp {actual_loss_rp:,.0f}** (-{sl_pct:.2f}%)\n"
                f"- Potensi Profit (TP): **+Rp {potential_profit:,.0f}** (+{tp_pct:.2f}%)\n"
                f"- **Risk / Reward Ratio:** `1 : {rr_ratio:.2f}`"
            )
        else:
            st.warning("Harga Entry harus lebih besar dari harga Stop Loss.")

    with calc_col2:
        st.subheader("⚖️ Kalkulator Average Down / Average Up")
        lot_lama = st.number_input("Jumlah Lot Saat Ini", min_value=1, value=10, step=1)
        avg_lama = st.number_input("Harga Rata-Rata Saat Ini (Rp)", min_value=1.0, value=711.0, step=1.0)
        lot_baru = st.number_input("Rencana Tambah Lot", min_value=1, value=10, step=1)
        harga_baru = st.number_input("Harga Beli Baru (Rp)", min_value=1.0, value=650.0, step=1.0)

        total_lot = lot_lama + lot_baru
        total_nilai_lama = lot_lama * 100 * avg_lama
        total_nilai_baru = lot_baru * 100 * harga_baru
        total_modal_baru = total_nilai_lama + total_nilai_baru
        avg_gabungan = total_modal_baru / (total_lot * 100)

        st.success(
            f"**Hasil Simulasi Average:**\n"
            f"- Total Kepemilikan Baru: **{total_lot:,} Lot**\n"
            f"- Total Modal Tertanam: **Rp {total_modal_baru:,.0f}**\n"
            f"- **Harga Rata-Rata Baru:** **Rp {avg_gabungan:,.2f}**"
        )

# TAB 4: WATCHLIST & TRADING PLAN (DENGAN WIN-RATE & EXPORT CSV)
with tab4:
    st.subheader("📝 Catatan & Trading Plan Saham Syariah")

    with st.form("form_plan", clear_on_submit=True):
        p_col1, p_col2, p_col3, p_col4 = st.columns(4)
        plan_kode = p_col1.text_input("Kode Saham Syariah *", placeholder="Contoh: BRIS")
        plan_area = p_col2.text_input("Area Beli (Rp)", placeholder="Contoh: 2800 - 2850")
        plan_tp = p_col3.text_input("Target TP (Rp)", placeholder="Contoh: 3100")
        plan_sl = p_col4.text_input("Stop Loss (Rp)", placeholder="Contoh: 2700")
        plan_note = st.text_input("Alasan / Setup Teknikal", placeholder="Contoh: Akumulasi VFG > 0.5 dengan volume spike")

        submitted = st.form_submit_button("➕ Tambah ke Trading Plan")

        if submitted:
            kode_clean = str(plan_kode).strip().upper().replace(".JK", "")
            if not kode_clean:
                st.warning("⚠️ Kode saham wajib diisi sebelum menyimpan.")
            else:
                new_entry = {
                    "Tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "Kode": kode_clean,
                    "Area Beli": str(plan_area).strip() or "-",
                    "TP": str(plan_tp).strip() or "-",
                    "SL": str(plan_sl).strip() or "-",
                    "Status": "Waiting",
                    "Catatan": str(plan_note).strip() or "-"
                }
                st.session_state.user_data["notes"].append(new_entry)
                save_local_watchlist(st.session_state.user_data)
                st.success(f"✅ Trading plan untuk **{kode_clean}** berhasil ditambahkan!")

    st.divider()

    notes_list = st.session_state.user_data.get("notes", [])
    if len(notes_list) > 0:
        normalized_notes = []
        for item in notes_list:
            normalized_notes.append({
                "Tanggal": str(item.get("Tanggal", "-")),
                "Kode": str(item.get("Kode", "-")),
                "Area Beli": str(item.get("Area Beli", "-")),
                "TP": str(item.get("TP", "-")),
                "SL": str(item.get("SL", "-")),
                "Status": str(item.get("Status", "Waiting")),
                "Catatan": str(item.get("Catatan", "-"))
            })

        df_notes = pd.DataFrame(normalized_notes)

        total_plan = len(df_notes)
        count_waiting = int((df_notes["Status"] == "Waiting").sum())
        count_tp = int((df_notes["Status"] == "Done / TP").sum())
        count_sl = int((df_notes["Status"] == "Cut Loss").sum())
        count_batal = int((df_notes["Status"] == "Batal").sum())

        closed_trades = count_tp + count_sl
        win_rate = (count_tp / closed_trades * 100) if closed_trades > 0 else 0.0

        st.markdown("#### 📊 Ringkasan Performa Trading")
        stat_c1, stat_c2, stat_c3, stat_c4, stat_c5 = st.columns(5)
        stat_c1.metric("Total Plan", f"{total_plan}")
        stat_c2.metric("⏳ Aktif (Waiting)", f"{count_waiting}")
        stat_c3.metric("✅ Done / TP", f"{count_tp}")
        stat_c4.metric("🛑 Cut Loss", f"{count_sl}")
        stat_c5.metric(
            "🏆 Win-Rate",
            f"{win_rate:.1f}%" if closed_trades > 0 else "N/A",
            delta=f"{count_tp}W - {count_sl}L" if closed_trades > 0 else "Belum ada closed trade",
            delta_color="normal" if win_rate >= 50 or closed_trades == 0 else "inverse"
        )

        if closed_trades > 0:
            st.progress(
                min(max(win_rate / 100.0, 0.0), 1.0),
                text=f"Rasio Keberhasilan: {count_tp} Profit vs {count_sl} Cut Loss (dari {closed_trades} transaksi selesai, {count_batal} batal)"
            )

        st.divider()

        head_c1, head_c2 = st.columns([2.5, 1.5])
        with head_c1:
            st.markdown("#### 📋 Daftar Trading Plan")
        with head_c2:
            filter_status_plan = st.selectbox(
                "Filter Status:",
                ["Semua", "Waiting", "Done / TP", "Cut Loss", "Batal"],
                key="filter_status_plan_box"
            )

        if filter_status_plan == "Semua":
            df_display_notes = df_notes
        else:
            df_display_notes = df_notes[df_notes["Status"] == filter_status_plan]

        st.dataframe(df_display_notes, width="stretch")

        df_export = df_display_notes.copy()
        summary_rows = pd.DataFrame([
            {
                "Tanggal": "---",
                "Kode": "RINGKASAN PERFORMA",
                "Area Beli": f"Total Plan: {total_plan}",
                "TP": f"Done/TP: {count_tp}",
                "SL": f"Cut Loss: {count_sl}",
                "Status": f"Win-Rate: {win_rate:.1f}%" if closed_trades > 0 else "Win-Rate: N/A",
                "Catatan": f"Waiting: {count_waiting} | Batal: {count_batal} | Closed: {closed_trades}"
            }
        ])
        df_csv_final = pd.concat([df_export, summary_rows], ignore_index=True)
        csv_bytes = df_csv_final.to_csv(index=False).encode("utf-8-sig")

        tgl_file = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            label="📥 Download Laporan Trading Plan & Win-Rate (CSV)",
            data=csv_bytes,
            file_name=f"laporan_trading_plan_syariah_{tgl_file}.csv",
            mime="text/csv"
        )

        st.markdown("#### ⚙️ Kelola Baris Plan")
        act_col1, act_col2, act_col3, act_col4 = st.columns([1.2, 1.5, 1.2, 1.2])

        pilihan_baris = [f"{i+1}. {row['Kode']} [{row['Status']}] ({row['Tanggal']})" for i, row in df_notes.iterrows()]
        selected_row_str = act_col1.selectbox("Pilih Baris:", pilihan_baris)
        selected_idx = int(selected_row_str.split(".")[0]) - 1

        new_status = act_col2.selectbox("Ubah Status:", ["Waiting", "Done / TP", "Cut Loss", "Batal"])

        with act_col3:
            st.write("")
            st.write("")
            if st.button("🔄 Update Status"):
                st.session_state.user_data["notes"][selected_idx]["Status"] = new_status
                save_local_watchlist(st.session_state.user_data)
                st.rerun()

        with act_col4:
            st.write("")
            st.write("")
            if st.button("❌ Hapus Baris Ini"):
                st.session_state.user_data["notes"].pop(selected_idx)
                save_local_watchlist(st.session_state.user_data)
                st.rerun()
    else:
        st.info("Belum ada catatan trading plan yang tersimpan. Silakan tambahkan rencana baru melalui form di atas.")