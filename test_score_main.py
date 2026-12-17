"""
Check score_main.py on three made-up worlds before it ever sees real data.
Run:  python test_score_main.py
Worlds are written to a temp folder (not heatmap_data) and deleted afterwards.
"""
import os, shutil, sys, tempfile
import numpy as np
import pandas as pd
import score_main as sm

DAY = pd.Timestamp("2026-10-20")           # inside the main window
CANDLE_OFFSET = 3.0                        # candles differ from the recorder by $3, so we can tell which is used


def interp(m, pts):
    xs, ys = zip(*pts)
    return float(np.interp(m, xs, ys))


def world1(m):   # wall at 89,000 bounces: dip to the wall, then back up past +1%
    return interp(m, [(0, 90000), (420, 90000), (440, 89100), (450, 89100), (480, 90100), (3000, 90100)])


def world2(m):   # same dip, but price breaks through the wall
    return interp(m, [(0, 90000), (420, 90000), (440, 89100), (450, 89100), (480, 88400), (3000, 88400)])


def world3(m):   # night gap 10:00-16:59 and a short gap 23:30-23:39 (see below)
    return interp(m, [
        (0, 90000), (779, 90000), (780, 90960), (789, 90960), (790, 90000),       # poke at sell wall, inside night gap
        (1040, 90000), (1070, 89100), (1079, 89100), (1110, 90000),               # dip to buy wall after the night gap
        (1130, 90000), (1140, 90960), (1145, 90960), (1170, 90000),               # touch sell wall after the night gap
        (1380, 90000), (1395, 89100), (1400, 89100), (1410, 90000),               # dip to buy wall once A has re-qualified
        (1411, 90000), (1412, 90960), (1414, 90960), (1415, 90000),               # poke at sell wall inside short gap
        (1430, 90000), (1435, 90960), (1440, 90960), (1470, 90000), (4000, 90000)])


def recorded3(m):
    return not (600 <= m < 1020 or 1410 <= m < 1420)


WALLS = [89000, 91000]                      # a 'buy' wall below and a 'sell' wall above price, 5 BTC per $50 row


def write_world(folder, price, recorded=lambda m: True, walls=WALLS, seed=1):
    os.makedirs(folder, exist_ok=True)
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(1440):
        if not recorded(m):
            continue
        mid = price(m)
        stamp = (DAY + pd.Timedelta(minutes=m, seconds=(m * 7) % 50)).strftime("%Y-%m-%d %H:%M:%S")
        for b in range(int(mid * 0.9 // 50) * 50, int(mid * 1.1 // 50) * 50 + 50, 50):
            size = 1.0 + 0.3 * (2 * rng.random() - 1)             # ordinary rows: 0.7-1.3 BTC
            if any(w <= b < w + 100 for w in walls):
                size += 5.0                                        # wall: ~10 BTC per $100 band
            bid = size if b + 50 <= mid else (size / 2 if b <= mid else 0.0)
            ask = size if b > mid else (size / 2 if b + 50 > mid else 0.0)
            rows.append((stamp, round(mid, 2), b, bid, ask))
    pd.DataFrame(rows, columns=["time_utc", "mid", "bucket", "bid_btc", "ask_btc"]).to_csv(
        os.path.join(folder, "2026-10-20.csv"), index=False)


def write_candles(path, price):
    t = pd.date_range("2026-10-19", "2026-10-22", freq="min")
    m0 = (DAY - pd.Timestamp("2026-10-19")) // pd.Timedelta(minutes=1)
    close = [price(i - m0) + CANDLE_OFFSET for i in range(len(t))]
    pd.DataFrame({"time_utc": t.strftime("%Y-%m-%d %H:%M:%S"), "close": close}).to_csv(path, index=False)


def reference_bounce(price, recorded, e, t0):
    """Independent, slow re-implementation of the bounce rule on the same price path."""
    lo, hi = e.band_lo, e.band_lo + 100
    for k in range(1, 1441):
        mm = e.minute + k
        day_m = mm + int((t0 - DAY) // pd.Timedelta(minutes=1))
        p = price(day_m) + (0 if (0 <= day_m < 1440 and recorded(day_m)) else CANDLE_OFFSET)
        if e.side == "buy":
            if p >= hi * 1.01: return True
            if p <= lo * 0.995: return False
        else:
            if p <= lo * 0.99: return True
            if p >= hi * 1.005: return False
    return False


def run_world(name, price, recorded=lambda m: True):
    tmp = tempfile.mkdtemp(prefix="world_")
    try:
        data = os.path.join(tmp, "data")
        write_world(data, price, recorded)
        cpath = os.path.join(tmp, "candles.csv")
        write_candles(cpath, price)
        res = sm.score(data, cpath)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n################ {name} ################")
    sm.report_reading("A", "rules as written", res)
    sm.report_reading("B", "overnight bridge", res)
    for r in "AB":
        sk = res[r]["skipped"]
        print(f"Reading {r} skipped (touch seen only after an unseen gap touch): "
              f"{0 if sk.empty else len(sk)}")
        if not sk.empty:
            print(sk.drop(columns=["reading"]).assign(
                gap_utc=lambda d: res["t0"] + pd.to_timedelta(d.gap_minute, unit="m"),
                touch_utc=lambda d: res["t0"] + pd.to_timedelta(d.touch_minute, unit="m")).to_string(index=False))
        ev = res[r]["events"]
        w = ev[ev.kind == "wall"]
        print(f"Reading {r} WALL events:")
        print(w.drop(columns=["reading", "minute"]).to_string(index=False) if len(w) else "  none")
        # independent check of every bounce outcome (walls and ordinary)
        bad = [e for e in ev.itertuples() if reference_bounce(price, recorded, e, res["t0"]) != e.bounce]
        print(f"Reading {r}: {len(ev)} events total, bounce outcomes disagreeing with independent check: {len(bad)}")
        assert not bad
    return res


def walls_of(res, r):
    ev = res[r]["events"]
    return ev[ev.kind == "wall"]


def main():
    # World 1: the wall bounces
    r1 = run_world("WORLD 1: a wall that clearly bounces", world1)
    for r in "AB":
        w = walls_of(r1, r)
        assert len(w) == 1 and w.iloc[0].band_lo == 89000 and w.iloc[0].side == "buy" and w.iloc[0].bounce == True, r
    # ordinary levels: 8 bands on the way down (89,800..89,100) + 3 re-entered on the way up (89,900, 90,000, 90,100)
    assert (r1["A"]["events"].kind == "ordinary").sum() == 11

    # World 2: the wall breaks
    r2 = run_world("WORLD 2: a wall that breaks through", world2)
    for r in "AB":
        w = walls_of(r2, r)
        assert len(w) == 1 and w.iloc[0].band_lo == 89000 and w.iloc[0].bounce == False, r
    # 8 on the way down to the wall + 7 more below it (88,900..88,300)
    assert (r2["A"]["events"].kind == "ordinary").sum() == 15

    # World 3: night gap + short gap
    r3 = run_world("WORLD 3: night gap (A resets, B bridges) + touches inside gaps", world3, recorded3)
    a, b = walls_of(r3, "A"), walls_of(r3, "B")
    # A: the night gap resets the hold. Its only wall touch is the 23:1x dip, after it re-qualified.
    assert len(a) == 1 and a.iloc[0].band_lo == 89000 and a.iloc[0].touch_utc.hour == 23 and a.iloc[0].bounce == True
    # B: bridges the night gap, so the 17:xx dip to the buy wall counts.
    assert len(b) == 1 and b.iloc[0].band_lo == 89000 and b.iloc[0].touch_utc.hour == 17 and b.iloc[0].bounce == True
    # Skips: B skips the 19:xx sell-wall touch (price poked it at 13:00 inside the night gap).
    #        A skips the 23:3x sell-wall touch (price poked it at 23:32 inside the short gap).
    skA, skB = r3["A"]["skipped"], r3["B"]["skipped"]
    assert len(skA) == 1 and skA.iloc[0].kind == "wall" and skA.iloc[0].band_lo == 91000
    assert len(skB) == 1 and skB.iloc[0].kind == "wall" and skB.iloc[0].band_lo == 91000
    print("\nALL MADE-UP WORLD CHECKS PASSED")


if __name__ == "__main__":
    main()
