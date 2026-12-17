"""
Download Coinbase BTC-USD 1-minute candles (Amendment 6, Fix 1).
Run:  python get_candles.py
Saves candles/btc_usd_1m.csv (time_utc, close). Public endpoint, no key.
"""
import csv, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

URL = "https://api.exchange.coinbase.com/products/BTC-USD/candles"
START = datetime(2026, 10, 16, tzinfo=timezone.utc)
END_CAP = datetime(2026, 12, 28, tzinfo=timezone.utc)
OUT = os.path.join("candles", "btc_usd_1m.csv")
STEP = timedelta(minutes=300)
SLEEP = 0.4


def fetch(a, b):
    q = f"{URL}?granularity=60&start={a:%Y-%m-%dT%H:%M:%SZ}&end={b:%Y-%m-%dT%H:%M:%SZ}"
    for attempt in range(6):
        try:
            req = urllib.request.Request(q, headers={"User-Agent": "candle-downloader"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            time.sleep(2 * (attempt + 1))
            last = e
    sys.exit(f"giving up on {a}: {last}")


def main():
    end = min(END_CAP, datetime.now(timezone.utc).replace(second=0, microsecond=0))
    closes = {}
    a = START
    while a < end:
        b = min(a + STEP - timedelta(minutes=1), end)   # 300 candles max, inclusive ends
        for t, lo, hi, op, cl, vol in fetch(a, b):
            closes[int(t)] = cl
        a += STEP
        time.sleep(SLEEP)
    os.makedirs("candles", exist_ok=True)
    keys = sorted(closes)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "close"])
        for k in keys:
            w.writerow([datetime.fromtimestamp(k, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), closes[k]])
    span = (keys[-1] - keys[0]) // 60 + 1
    print(f"rows: {len(keys)}")
    print(f"first: {datetime.fromtimestamp(keys[0], timezone.utc):%Y-%m-%d %H:%M} UTC")
    print(f"last: {datetime.fromtimestamp(keys[-1], timezone.utc):%Y-%m-%d %H:%M} UTC")
    print(f"missing minutes: {span - len(keys)}")


if __name__ == "__main__":
    main()
