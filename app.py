import os
from datetime import datetime, timezone

import requests
import yfinance as yf
from flask import Flask, jsonify, render_template

app = Flask(__name__)

# این دو مقدار رو بعدا توی تنظیمات Render وارد می‌کنیم (نه اینجا توی کد)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")


def get_gold_price():
    """قیمت لحظه‌ای طلا (اونس / دلار) رو از Yahoo Finance می‌گیره."""
    symbols_to_try = ["GC=F", "XAUUSD=X"]
    for symbol in symbols_to_try:
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(period="1d", interval="1m")
            if not data.empty:
                price = float(data["Close"].iloc[-1])
                return price, symbol
        except Exception:
            continue
    return None, None


def save_price_to_supabase(price, symbol):
    if not SUPABASE_URL or not SUPABASE_KEY:
        return False, "تنظیمات Supabase انجام نشده"

    url = f"{SUPABASE_URL}/rest/v1/gold_prices"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    payload = {
        "price": round(price, 2),
        "symbol": symbol,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        if r.status_code in (200, 201):
            return True, None
        return False, f"خطا {r.status_code}: {r.text}"
    except Exception as e:
        return False, str(e)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/price")
def api_price():
    price, symbol = get_gold_price()
    if price is None:
        return jsonify({"ok": False, "error": "قیمت پیدا نشد، دوباره تلاش کن"}), 500

    saved, err = save_price_to_supabase(price, symbol)
    return jsonify(
        {
            "ok": True,
            "price": round(price, 2),
            "currency": "USD",
            "unit": "هر اونس",
            "symbol": symbol,
            "saved": saved,
            "save_error": err,
            "time_utc": datetime.now(timezone.utc).isoformat(),
        }
    )


@app.route("/api/history")
def api_history():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return jsonify({"ok": False, "error": "تنظیمات Supabase انجام نشده"}), 500

    url = f"{SUPABASE_URL}/rest/v1/gold_prices?select=*&order=recorded_at.desc&limit=200"
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code != 200:
            return jsonify({"ok": False, "error": r.text}), 500
        return jsonify({"ok": True, "history": r.json()})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/cron")
def api_cron():
    """این آدرس رو سرویس cron-job.org هر چند دقیقه صدا می‌زنه تا قیمت خودکار ذخیره بشه."""
    price, symbol = get_gold_price()
    if price is None:
        return jsonify({"ok": False}), 500
    saved, err = save_price_to_supabase(price, symbol)
    return jsonify({"ok": True, "saved": saved, "save_error": err, "price": round(price, 2)})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
