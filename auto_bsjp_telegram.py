import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime
import pytz
import json
import os

# Lokasi file konfigurasi yang sama dengan app_saham.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WATCHLIST_FILE = os.path.join(BASE_DIR, "watchlist_saham_syariah.json")
CSV_SYARIAH_FILE = os.path.join(BASE_DIR, "daftar_saham_syariah.csv")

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

# Pengaturan Filter BSJP Anti-Bias
MIN_TRANSAKSI_MILIAR = 5.0
MIN_AVG_TX_20D_MILIAR = 2.0
MIN_VFG_BSJP = 0.20
MAX_UPPER_WICK_PCT = 30.0
MIN_CLOSE_STRENGTH = 75.0
MIN_VOL_SPIKE = 1.1
MAX_CHANGE_PCT = 12.0
TOP_N_TELEGRAM = 5
TOP_N_AUTO_PLAN = 3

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

def compute_vfg_metrics(df):
    df = df.copy()
    high_low_range = (df["High"] - df["Low"]).replace(0, np.nan)
    clv = (((df["Close"] - df["Low"]) - (df["High"] - df["Close"])) / high_low_range).fillna(0)
    avg_vol_20 = df["Volume"].rolling(window=20).mean().replace(0, np.nan)
    vol_ratio = (df["Volume"] / avg_vol_20).fillna(1.0)
    df["VFG"] = (clv * vol_ratio).ewm(span=3, adjust=False).mean()

    body_top = np.maximum(df["Open"], df["Close"])
    df["Upper_Wick_Pct"] = (((df["High"] - body_top) / high_low_range) * 100).fillna(0)
    df["Avg_Tx_20D_M"] = ((df["Close"] * df["Volume"]).rolling(window=20).mean()) / 1_000_000_000
    return df

def load_watchlist_data():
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
                    if not isinstance(data.get("notes"), list):
                        data["notes"] = []
                    return data
        except Exception as e:
            print(f"[ERROR] Gagal membaca {WATCHLIST_FILE}: {e}")
    return default_data

def save_watchlist_data(data):
    try:
        with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"[INFO] Berhasil memperbarui {WATCHLIST_FILE}")
    except Exception as e:
        print(f"[ERROR] Gagal menyimpan {WATCHLIST_FILE}: {e}")

def get_ticker_list():
    tickers = list(DEFAULT_SYARIAH_TICKERS)
    if os.path.exists(CSV_SYARIAH_FILE):
        try:
            df_csv = pd.read_csv(CSV_SYARIAH_FILE)
            possible_cols = [c for c in df_csv.columns if c.strip().lower() in ["kode", "ticker", "code", "emiten", "symbol"]]
            if possible_cols:
                csv_tickers = df_csv[possible_cols[0]].dropna().astype(str).str.strip().str.upper().tolist()
                csv_tickers = [t.replace(".JK", "") for t in csv_tickers if len(t.replace(".JK", "")) == 4]
                tickers = list(set(csv_tickers))
                print(f"[INFO] Memuat {len(tickers)} emiten dari {CSV_SYARIAH_FILE}")
        except Exception as e:
            print(f"[WARN] Gagal membaca CSV lokal, menggunakan daftar default: {e}")
    return tickers

def send_telegram_alert(token, chat_id, message_text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message_text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True
    }
    resp = requests.post(url, json=payload, timeout=15)
    if resp.status_code == 200:
        print("[SUCCESS] Pesan BSJP berhasil terkirim ke Telegram.")
    else:
        print(f"[ERROR] Gagal kirim Telegram ({resp.status_code}): {resp.text}")

def append_top_bsjp_to_notes(user_data, df_top3, now_wib):
    notes = user_data.get("notes", [])
    today_prefix = now_wib.strftime("%Y-%m-%d")

    existing_waiting_today = {
        str(item.get("Kode", "")).strip().upper()
        for item in notes
        if isinstance(item, dict)
        and str(item.get("Status", "")).strip().lower() == "waiting"
        and str(item.get("Tanggal", "")).startswith(today_prefix)
    }

    added_codes = []
    for _, row in df_top3.iterrows():
        kd = str(row["Kode"]).strip().upper()
        if kd in existing_waiting_today:
            continue

        new_plan = {
            "Tanggal": now_wib.strftime("%Y-%m-%d %H:%M"),
            "Kode": kd,
            "Area Beli": row["Area Beli Sore"],
            "TP": f"{row['Jual Pagi TP1']} / {row['Jual Pagi TP2']}",
            "SL": str(row["Stop Loss"]),
            "Status": "Waiting",
            "Catatan": f"Auto-BSJP (VFG {row['VFG']:+.2f} | Wick {row['Ekor Atas (%)']}% | {row['Timing Entry']})"
        }
        notes.append(new_plan)
        added_codes.append(kd)

    if added_codes:
        user_data["notes"] = notes
        save_watchlist_data(user_data)
    return added_codes

def run_bsjp_scanner():
    wib = pytz.timezone("Asia/Jakarta")
    now_wib = datetime.now(wib)

    if now_wib.weekday() >= 5:
        print(f"[SKIP] Hari libur bursa ({now_wib.strftime('%A, %d %b %Y')}).")
        return

    user_data = load_watchlist_data()
    token = str(user_data.get("tg_token", "")).strip()
    chat_id = str(user_data.get("tg_chat_id", "")).strip()

    if not token or not chat_id:
        print("[ERROR] Bot Token atau Chat ID kosong! Isi & simpan dulu di sidebar app_saham.py.")
        return

    tickers = get_ticker_list()
    print(f"[INFO] Memulai pemindaian BSJP VFG untuk {len(tickers)} saham syariah...")

    bsjp_results = []
    batch_size = 150
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i:i + batch_size]
        jk_tickers = [f"{t}.JK" for t in batch]
        try:
            data = yf.download(jk_tickers, period="2mo", group_by="ticker", progress=False, threads=True)
        except Exception as e:
            print(f"[WARN] Gagal mengunduh batch {i}: {e}")
            continue

        for t in batch:
            jk = f"{t}.JK"
            try:
                df_t = data.dropna() if len(batch) == 1 else data[jk].dropna()
                if len(df_t) < 25:
                    continue

                df_ind = compute_vfg_metrics(df_t)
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
                close_strength = close_pos * 100

                # Filter ketat BSJP + VFG + Anti-Ekor Atas + Likuiditas 20D
                if (
                    tx_val_miliar >= MIN_TRANSAKSI_MILIAR and
                    avg_tx_20d >= MIN_AVG_TX_20D_MILIAR and
                    vfg_val >= MIN_VFG_BSJP and
                    wick_pct <= MAX_UPPER_WICK_PCT and
                    close_strength >= MIN_CLOSE_STRENGTH and
                    vol_spike >= MIN_VOL_SPIKE and
                    0 < change_pct <= MAX_CHANGE_PCT
                ):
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
                        "Close Strength (%)": round(close_strength, 1),
                        "Vol Spike (x)": round(vol_spike, 2),
                        "Transaksi (M)": round(tx_val_miliar, 2),
                        "Area Beli Sore": f"{b_low:,} - {b_high:,}",
                        "Jual Pagi TP1": tp1,
                        "Jual Pagi TP2": tp2,
                        "Stop Loss": sl,
                        "Skor BSJP": skor,
                        "Timing Entry": timing_status
                    })
            except Exception:
                continue

    waktu_str = now_wib.strftime("%d %b %Y • %H:%M WIB")
    if not bsjp_results:
        pesan_kosong = (
            f"🌅 *AUTO-RADAR BSJP SYARIAH (VFG FILTER)*\n"
            f"🕒 _{waktu_str}_\n\n"
            f"ℹ️ Sore ini belum ada saham syariah yang lolos filter ketat anti-bias "
            f"(VFG ≥ {MIN_VFG_BSJP:+.2f}, Ekor Atas ≤ {MAX_UPPER_WICK_PCT:.0f}%, Close Strength ≥ {MIN_CLOSE_STRENGTH:.0f}%)."
        )
        send_telegram_alert(token, chat_id, pesan_kosong)
        return

    df_sorted = pd.DataFrame(bsjp_results).sort_values(
        by=["Skor BSJP", "VFG", "Vol Spike (x)"],
        ascending=[False, False, False]
    )

    df_top3 = df_sorted.head(TOP_N_AUTO_PLAN)
    added_codes = append_top_bsjp_to_notes(user_data, df_top3, now_wib)

    df_top_tg = df_sorted.head(TOP_N_TELEGRAM)
    pesan = f"🌅 *AUTO-RADAR BSJP SYARIAH (VFG FILTER)*\n🕒 _{waktu_str}_\n\n"
    for _, r in df_top_tg.iterrows():
        kd = r["Kode"]
        badge_plan = " 📌 _(Auto-Plan)_" if kd in added_codes else ""
        pesan += (
            f"🕌 *{kd}*{badge_plan} (Rp {r['Harga']:,.0f} | {r['Change (%)']:+.2f}%)\n"
            f"• ⏱️ Timing: *{r['Timing Entry']}*\n"
            f"• 💎 VFG: `{r['VFG']:+.2f}` | Ekor Atas: `{r['Ekor Atas (%)']}%` | Spike: `{r['Vol Spike (x)']}x`\n"
            f"• 🟢 Area Beli Sore: `{r['Area Beli Sore']}`\n"
            f"• 🔵 Jual Pagi TP1/TP2: `{r['Jual Pagi TP1']:,.0f}` / `{r['Jual Pagi TP2']:,.0f}`\n"
            f"• 🔴 Stop Loss: `{r['Stop Loss']:,.0f}`\n"
            f"• 👉 [Buka Orderbook di Stockbit](https://stockbit.com/symbol/{kd})\n\n"
        )

    if added_codes:
        pesan += f"✅ *{', '.join(added_codes)}* otomatis disimpan ke Trading Plan (`Waiting`) untuk pengingat besok pukul 08.55 WIB."

    send_telegram_alert(token, chat_id, pesan)

if __name__ == "__main__":
    run_bsjp_scanner()