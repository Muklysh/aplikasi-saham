import yfinance as yf
import requests
from datetime import datetime
import pytz
import json
import os

# Lokasi file konfigurasi yang sama dengan app_saham.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WATCHLIST_FILE = os.path.join(BASE_DIR, "watchlist_saham_syariah.json")

def load_data():
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as e:
            print(f"[ERROR] Gagal membaca {WATCHLIST_FILE}: {e}")
    return {}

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
        print("[SUCCESS] Pengingat pagi berhasil terkirim ke Telegram.")
    else:
        print(f"[ERROR] Gagal kirim Telegram ({resp.status_code}): {resp.text}")

def get_last_prices(codes):
    """Mengambil harga penutupan terakhir sebagai referensi sebelum market buka."""
    prices = {}
    if not codes:
        return prices
    symbols = [f"{c}.JK" for c in set(codes)]
    try:
        data = yf.download(symbols, period="5d", group_by="ticker", progress=False, threads=True)
        for c in set(codes):
            jk = f"{c}.JK"
            try:
                df_t = data.dropna() if len(symbols) == 1 else data[jk].dropna()
                if not df_t.empty:
                    prices[c] = float(df_t["Close"].iloc[-1])
            except Exception:
                continue
    except Exception:
        pass
    return prices

def run_morning_reminder():
    wib = pytz.timezone("Asia/Jakarta")
    now_wib = datetime.now(wib)

    # Lewati hari Sabtu (5) dan Minggu (6) saat bursa tutup
    if now_wib.weekday() >= 5:
        print(f"[SKIP] Hari libur bursa ({now_wib.strftime('%A, %d %b %Y')}).")
        return

    data = load_data()
    token = str(data.get("tg_token", "")).strip()
    chat_id = str(data.get("tg_chat_id", "")).strip()

    if not token or not chat_id:
        print("[ERROR] Bot Token atau Chat ID kosong di watchlist_saham_syariah.json.")
        return

    notes = data.get("notes", [])
    waiting_plans = [
        item for item in notes 
        if isinstance(item, dict) and str(item.get("Status", "")).strip().lower() == "waiting"
    ]

    waktu_str = now_wib.strftime("%d %b %Y • %H:%M WIB")

    if not waiting_plans:
        print("[INFO] Tidak ada trading plan berstatus Waiting pagi ini.")
        return

    kode_list = [str(p.get("Kode", "")).strip().upper() for p in waiting_plans if p.get("Kode")]
    last_prices = get_last_prices(kode_list)

    pesan = f"☀️ *PENGINGAT EKSEKUSI PAGI (PRE-OPENING)*\n🕒 _{waktu_str}_\n"
    pesan += f"📋 Terdapat *{len(waiting_plans)}* trading plan aktif (`Waiting`):\n\n"

    for idx, plan in enumerate(waiting_plans, start=1):
        kd = str(plan.get("Kode", "-")).strip().upper()
        area_beli = str(plan.get("Area Beli", "-")).strip()
        tp = str(plan.get("TP", "-")).strip()
        sl = str(plan.get("SL", "-")).strip()
        catatan = str(plan.get("Catatan", "-")).strip()

        ref_price = last_prices.get(kd)
        harga_str = f"Rp {ref_price:,.0f}" if ref_price else "N/A"

        pesan += (
            f"{idx}. 🕌 *{kd}* (Ref. Close: `{harga_str}`)\n"
            f"   • Area Beli: `{area_beli}`\n"
            f"   • 🎯 Target Jual (TP): `{tp}`\n"
            f"   • 🛑 Stop Loss (SL): `{sl}`\n"
            f"   • 📝 _{catatan}_\n"
            f"   • 👉 [Siapkan Order di Stockbit](https://stockbit.com/symbol/{kd})\n\n"
        )

    pesan += "⚠️ _Disiplin pasang antrean jual TP/SL segera setelah sesi Pre-Opening berakhir._"
    send_telegram_alert(token, chat_id, pesan)

if __name__ == "__main__":
    run_morning_reminder()