"""
Score the MAIN test in PREREG.md ("Do spot order book walls hold?") with
Amendment 6 (recorder gaps). One pass over heatmap_data, one file at a time.

Run:  python score_main.py
Reads heatmap_data/*.csv and candles/btc_usd_1m.csv (from get_candles.py),
prints Reading A (official verdict) and Reading B (extra, labeled, weaker),
saves events_main_A.csv and events_main_B.csv.

Nothing here is tuned. Every number below comes from PREREG.md. Places where
the written rule needed a concrete choice are marked "CHOICE" so they can be
reviewed before the real run.
"""
import argparse, glob, math, os
from bisect import bisect_right
from collections import defaultdict, deque

import numpy as np
import pandas as pd

# ---- rules (PREREG.md main test + Amendment 6) ------------------------------
BAND = 100               # $50 rows merged into $100 bands
TYPICAL_RANGE = 0.03     # typical = median band size within +/-3% of price
VIEW = 0.05              # Fix 2: band only counts within 5% of price
WALL_X = 3.0             # wall: >= 3x typical
ORD_X = 1.5              # ordinary: < 1.5x typical
HOLD = 360               # 6 clock hours, in minutes
NEED = math.ceil(HOLD * 0.95)   # Reading A: at most 5% of the 6 hours missing
B_MAX_GAP = 720          # Reading B: a gap over 12 hours resets the hold
TOUCH = 50               # touch = price within $50 of the band
LOCK = 1440              # one touch per band per 24 hours
BOUNCE_WIN = 1440        # 24 hours
AWAY, THROUGH = 0.01, 0.005
MIN_WALLS = 30

WIN_START = pd.Timestamp("2026-10-17 06:55")
WIN_END = pd.Timestamp("2026-11-28 23:59")
HALF_SPLIT = pd.Timestamp("2026-11-07 00:00")
GAP_LOG_MIN = 120        # log gaps longer than 2 hours


# ---- helpers ---------------------------------------------------------------
def near_bands(p):
    """Band indices j (band = [100j, 100j+100)) with price within $50 of the band."""
    if p != p:
        return set()
    return set(range(math.ceil((p - 100 - TOUCH) / BAND), math.floor((p + TOUCH) / BAND) + 1))


class Snap:
    """One recorded minute, merged into $100 bands."""
    __slots__ = ("m", "mid", "jl", "arr", "typ", "inview", "big")

    def __init__(self, m, mid, bucket, bid, ask):
        j = np.floor_divide(bucket, BAND).astype(np.int64)
        size = bid + ask
        jl = int(math.floor(mid * (1 - 0.06) / BAND))
        jh = int(math.ceil(mid * (1 + 0.06) / BAND))
        sel = (j >= jl) & (j <= jh)
        arr = np.bincount(j[sel] - jl, weights=size[sel], minlength=jh - jl + 1)
        centers = (np.arange(jl, jh + 1) * BAND) + BAND / 2
        d = np.abs(centers - mid)
        inview = d <= VIEW * mid
        # CHOICE: bands with no orders count as size 0 in the median (they are real bands).
        typ = float(np.median(arr[d <= TYPICAL_RANGE * mid]))
        big = set((np.flatnonzero(inview & (arr >= WALL_X * typ)) + jl).tolist()) if typ > 0 else set()
        self.m, self.mid, self.jl, self.arr, self.typ, self.inview, self.big = m, mid, jl, arr, typ, inview, big

    def ordinary(self, j):
        i = j - self.jl
        return 0 <= i < len(self.arr) and bool(self.inview[i]) and self.typ > 0 and self.arr[i] < ORD_X * self.typ

    def ratio(self, j):
        i = j - self.jl
        return float(self.arr[i] / self.typ) if (0 <= i < len(self.arr) and self.typ > 0) else float("nan")


class Reading:
    """Reading A (bridge=False) or Reading B (bridge=True). Each keeps its own state."""

    def __init__(self, name, bridge):
        self.name, self.bridge = name, bridge
        self.win = deque()            # (minute, set of big bands) of recorded snapshots
        self.cnt = defaultdict(int)   # band -> snapshots in window where it was big
        self.long_end = -1            # B: minute of the snapshot that followed the latest >12h gap
        self.q = {}                   # band -> minute the current wall run qualified
        self.runs = {}                # band -> dict about the current wall run
        self.done_runs = []
        self.lock = {}                # band -> first minute it may be touched again
        self.events, self.skipped = [], []

    # -- window upkeep --
    def _add(self, m, snap):
        if self.win and m - self.win[-1][0] - 1 > B_MAX_GAP:
            self.long_end = m
        self.win.append((m, snap.big))
        for j in snap.big:
            self.cnt[j] += 1
        if self.bridge and len(self.win) > HOLD:
            self._drop()

    def _drop(self):
        _, big = self.win.popleft()
        for j in big:
            self.cnt[j] -= 1
            if self.cnt[j] == 0:
                del self.cnt[j]

    def _flagged(self, m):
        """Bands that hold as walls going into minute m (window = snapshots before m)."""
        if self.bridge:
            n = HOLD
            ok = (len(self.win) == HOLD and self.win[0][0] >= self.long_end
                  # CHOICE: the gap between the newest snapshot and the touch minute
                  # also counts toward the 12-hour limit.
                  and m - self.win[-1][0] - 1 <= B_MAX_GAP)
        else:
            while self.win and self.win[0][0] < m - HOLD:
                self._drop()
            n = len(self.win)
            ok = n >= NEED
        return {j for j, c in self.cnt.items() if c == n} if ok else set()

    def _end_run(self, j):
        self.done_runs.append(self.runs.pop(j))
        del self.q[j]

    # -- one recorded minute --
    def step(self, m, pm, snap, prev_snap, entries, p_prev, gap_near, counting):
        F = self._flagged(m)
        for j in F:
            if j not in self.q:
                # CHOICE: a wall "qualified" at the last snapshot of its window (pm).
                self.q[j] = pm
                self.runs[j] = dict(q=pm, side="buy" if j * BAND + BAND / 2 < snap.mid else "sell",
                                    touched=False, vanished=False)
        for j in [x for x in self.q if x not in F]:
            self._end_run(j)

        if counting:
            for j in sorted(entries):
                if self.lock.get(j, -1) > m:
                    continue
                if j in F:
                    kind, ref = "wall", (prev_snap if (pm == m - 1 and prev_snap is not None) else snap)
                else:
                    # CHOICE: ordinary status is read at the minute before the touch;
                    # if that minute was not recorded, at the touch minute itself.
                    ref = prev_snap if (pm == m - 1 and prev_snap is not None) else snap
                    if not ref.ordinary(j):
                        continue
                    kind = "ordinary"
                gl = gap_near.get(j, ())
                after = self.q[j] if kind == "wall" else pm
                i = bisect_right(gl, after)
                if i < len(gl) and gl[i] < m:       # price was near during an unseen gap minute
                    self.skipped.append(dict(reading=self.name, kind=kind, band_lo=j * BAND,
                                             touch_minute=m, gap_minute=gl[i]))
                    self.lock[j] = gl[i] + LOCK
                    if kind == "wall":
                        self.runs[j]["touched"] = True
                    continue
                self.lock[j] = m + LOCK
                if kind == "wall":
                    self.runs[j]["touched"] = True
                self.events.append(dict(
                    reading=self.name, minute=m, band_lo=j * BAND, kind=kind,
                    side="buy" if j * BAND + BAND <= p_prev else "sell",
                    price_before=p_prev, size_x_typical=round(ref.ratio(j), 2)))

        for j in F:   # wall dropped under 1.5x typical while still in view, before any touch
            run = self.runs[j]
            if not run["touched"] and snap.ordinary(j):
                run["vanished"] = True
        self._add(m, snap)

    def finish(self):
        for j in list(self.q):
            self._end_run(j)


# ---- reading the data ------------------------------------------------------
def iter_snapshots(files, t0):
    """Yield (minute, mid, bucket, bid, ask) in time order, one file in memory at a time."""
    last = -1
    for path in files:
        df = pd.read_csv(path, usecols=["time_utc", "mid", "bucket", "bid_btc", "ask_btc"])
        if df.empty:
            continue
        ts = pd.to_datetime(df["time_utc"])
        minute = (ts.values.astype("datetime64[m]") - t0.to_datetime64().astype("datetime64[m]")).astype(np.int64)
        first = ts.groupby(minute).transform("min")          # earliest snapshot in each minute
        keep = (ts == first).to_numpy()
        minute, mid = minute[keep], df["mid"].to_numpy()[keep]
        bucket, bid, ask = (df[c].to_numpy(dtype=float)[keep] for c in ("bucket", "bid_btc", "ask_btc"))
        cuts = np.flatnonzero(np.diff(minute)) + 1
        for a, b in zip(np.r_[0, cuts], np.r_[cuts, len(minute)]):
            m = int(minute[a])
            if m <= last:
                continue
            last = m
            yield m, float(mid[a]), bucket[a:b], bid[a:b], ask[a:b]
        del df


def load_candles(path):
    c = pd.read_csv(path)
    c["t"] = pd.to_datetime(c["time_utc"])
    t0 = c["t"].iloc[0].floor("min")
    idx = ((c["t"] - t0) // pd.Timedelta(minutes=1)).to_numpy()
    close = pd.Series(c["close"].to_numpy(dtype=float), index=idx)
    close = close.reindex(np.arange(idx.max() + 1)).ffill()      # no candle: last earlier close
    return t0, close.to_numpy()


def bounce_outcome(px, px_end, m, lo, side):
    hi = lo + BAND
    path = px[m + 1: m + 1 + BOUNCE_WIN]
    if side == "buy":
        win, lose = path >= hi * (1 + AWAY), path <= lo * (1 - THROUGH)
    else:
        win, lose = path <= lo * (1 - AWAY), path >= hi * (1 + THROUGH)
    w = int(np.argmax(win)) if win.any() else None
    l = int(np.argmax(lose)) if lose.any() else None
    if w is not None and (l is None or w < l):
        return True
    if l is not None:
        return False
    return False if m + BOUNCE_WIN < px_end else None     # None = window not finished (no data yet)


def score(data_dir="heatmap_data", candles="candles/btc_usd_1m.csv"):
    t0, cpx = load_candles(candles)
    px = np.concatenate([cpx, np.full(3 * 1440, np.nan)])
    rec = np.zeros(len(px), dtype=bool)
    px_end = len(cpx)
    start_m = int((WIN_START - t0) // pd.Timedelta(minutes=1))
    end_m = int((WIN_END - t0) // pd.Timedelta(minutes=1))
    readings = [Reading("A", False), Reading("B", True)]
    gap_near = defaultdict(list)                  # band -> unseen minutes price was within $50
    pm, prev_near, prev_snap = None, set(), None

    for m, mid, bucket, bid, ask in iter_snapshots(sorted(glob.glob(os.path.join(data_dir, "*.csv"))), t0):
        if m >= len(px):
            px = np.concatenate([px, np.full(3 * 1440, np.nan)])
            rec = np.concatenate([rec, np.zeros(3 * 1440, dtype=bool)])
        if pm is None:
            pm = m - 1
            prev_near = near_bands(px[m - 1]) if m >= 1 else set()
        if m <= end_m:
            for g in range(pm + 1, m):             # minutes the recorder did not run: candle price
                prev_near = near_bands(px[g])
                for j in prev_near:
                    gap_near[j].append(g)
        p_prev = px[m - 1] if m >= 1 else float("nan")
        px[m], rec[m] = mid, True                   # recorder minutes keep the recorder's mid
        px_end = max(px_end, m + 1)
        if m > end_m:                               # after the window: only price is needed
            pm = m
            continue
        snap = Snap(m, mid, bucket, bid, ask)
        near_m = near_bands(mid)
        entries = near_m - prev_near
        for r in readings:
            r.step(m, pm, snap, prev_snap, entries, p_prev, gap_near, counting=m >= start_m)
        prev_near, prev_snap, pm = near_m, snap, m
    for r in readings:
        r.finish()

    out = {"t0": t0, "rec": rec[:px_end], "start_m": start_m, "end_m": end_m}
    for r in readings:
        ev = pd.DataFrame(r.events)
        if not ev.empty:
            ev["bounce"] = [bounce_outcome(px, px_end, e.minute, e.band_lo, e.side) for e in ev.itertuples()]
            ev.insert(1, "touch_utc", t0 + pd.to_timedelta(ev["minute"], unit="m"))
            ev["half"] = np.where(ev["touch_utc"] < HALF_SPLIT, "weeks1-3", "weeks4-6")
        out[r.name] = dict(events=ev, skipped=pd.DataFrame(r.skipped), runs=pd.DataFrame(r.done_runs))
    return out


# ---- reporting -------------------------------------------------------------
def rate(s):
    s = s.dropna()
    return 100.0 * s.astype(bool).mean() if len(s) else float("nan")


def block(ev):
    w, o = ev[ev.kind == "wall"], ev[ev.kind == "ordinary"]
    return len(w), rate(w.bounce), len(o), rate(o.bounce), rate(w.bounce) - rate(o.bounce)


def verdict(ev):
    n, wr, no, orr, gap = block(ev)
    if n < MIN_WALLS:
        return f"UNDER {MIN_WALLS} WALL TOUCHES ({n}): not judged; the extension rule applies"
    halves = [block(ev[ev.half == h])[4] for h in ("weeks1-3", "weeks4-6")]
    # CHOICE: "holds in both halves on its own" = each half alone shows +15 or more.
    # "flips direction" = a half where walls bounce LESS than ordinary levels.
    if gap >= 15 and all(h >= 15 for h in halves):
        return "CONFIRMED"
    if gap < 5 or any(h < 0 for h in halves):
        return "REJECTED"
    return "INCONCLUSIVE"


def fmt(x):
    return "  n/a" if x != x else f"{x:5.1f}"


def report_reading(name, label, res, show_events=False):
    ev = res[name]["events"]
    print(f"\n=== Reading {name}: {label} ===")
    if ev.empty:
        print("  no touches")
        return
    n, wr, no, orr, gap = block(ev)
    print(f"Wall touches: {n}   bounce {fmt(wr)}%")
    print(f"Ordinary touches: {no}   bounce {fmt(orr)}%")
    print(f"Gap: {gap:+.1f} points")
    for h in ("weeks1-3", "weeks4-6"):
        n, wr, no, orr, gap = block(ev[ev.half == h])
        print(f"  {h}: walls {n} at {fmt(wr)}%, ordinary {no} at {fmt(orr)}%, gap {gap:+.1f}")
    unresolved = int(ev.bounce.isna().sum())
    if unresolved:
        print(f"  ({unresolved} touches still inside their 24h window: left out of the rates)")
    print(f"VERDICT: {verdict(ev)}")
    if show_events:
        print(ev.drop(columns=["reading"]).to_string(index=False))


def report_extras(res):
    rec, t0 = res["rec"], res["t0"]
    r = np.flatnonzero(rec)
    lo, hi = max(res["start_m"], r[0]), min(res["end_m"], r[-1])
    print("\n--- Reported, not judged ---")
    print(f"Recorded share of minutes: {100 * rec[lo:hi + 1].mean():.1f}% "
          f"({t0 + pd.Timedelta(minutes=int(lo)):%Y-%m-%d %H:%M} to {t0 + pd.Timedelta(minutes=int(hi)):%Y-%m-%d %H:%M} UTC)")
    gaps = [(a + 1, b - 1) for a, b in zip(r[:-1], r[1:]) if b - a - 1 > GAP_LOG_MIN and a >= lo and b <= hi]
    print(f"Gaps over 2 hours: {len(gaps)}")
    for a, b in gaps:
        print(f"  {t0 + pd.Timedelta(minutes=int(a)):%Y-%m-%d %H:%M} -> {t0 + pd.Timedelta(minutes=int(b)):%Y-%m-%d %H:%M}"
              f"  ({(b - a + 1) / 60:.1f} h)")
    for name in ("A", "B"):
        d = res[name]
        ev, sk, runs = d["events"], d["skipped"], d["runs"]
        print(f"\nReading {name}:")
        if not ev.empty:
            for s, g in ev[ev.kind == "wall"].groupby("side"):
                print(f"  {s} walls: {len(g)} touches, bounce {fmt(rate(g.bounce))}%")
            for s, g in ev[ev.kind == "ordinary"].groupby("side"):
                print(f"  {s} ordinary: {len(g)} touches, bounce {fmt(rate(g.bounce))}%")
        if not runs.empty:
            print(f"  walls that qualified: {len(runs)}  "
                  f"(buy {int((runs.side == 'buy').sum())}, sell {int((runs.side == 'sell').sum())})")
            v = runs[runs.vanished]
            print(f"  vanished in view before being touched: {len(v)}  "
                  f"(buy {int((v.side == 'buy').sum())}, sell {int((v.side == 'sell').sum())})")
        for k in ("wall", "ordinary"):
            c = int((sk.kind == k).sum()) if not sk.empty else 0
            print(f"  {k} touches skipped because of gaps: {c}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="heatmap_data")
    ap.add_argument("--candles", default="candles/btc_usd_1m.csv")
    ap.add_argument("--out", default="events_main", help="prefix for the events CSVs")
    a = ap.parse_args()
    res = score(a.data, a.candles)
    report_reading("A", "rules as written (OFFICIAL verdict)", res)
    report_reading("B", "overnight bridge (extra, weaker; does NOT decide)", res)
    report_extras(res)
    for name in ("A", "B"):
        res[name]["events"].to_csv(f"{a.out}_{name}.csv", index=False)
    print(f"\nSaved {a.out}_A.csv and {a.out}_B.csv")


if __name__ == "__main__":
    main()
