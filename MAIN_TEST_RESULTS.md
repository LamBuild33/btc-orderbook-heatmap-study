# Main test results: do spot order book walls hold? (24h bounce)

Scored once, as written in PREREG.md + Amendment 6, on heatmap_data (main window
2026-10-17 06:55 to 2026-11-28 23:59 UTC). Scorer: score_main.py (commit 4185f96).
Events: events_main_A.csv, events_main_B.csv. No rule was changed after seeing results.

## Verdict
**Reading A (official): REJECTED.** Reading B (extra, does not decide): INCONCLUSIVE.
No extension is run.

| | Wall touches (bounce %) | Ordinary touches (bounce %) | Gap | Weeks 1-3 | Weeks 4-6 | Verdict |
|---|---|---|---|---|---|---|
| Reading A (official) | 30 (46.7%) | 110 (40.0%) | +6.7 pts | 14 walls at 28.6%, 24 ordinary at 33.3%, gap -4.8 | 16 walls at 62.5%, 86 ordinary at 41.9%, gap +20.6 | REJECTED |
| Reading B (extra) | 33 (48.5%) | 110 (40.0%) | +8.5 pts | 17 walls at 35.3%, 24 ordinary at 33.3%, gap +2.0 | 16 walls at 62.5%, 86 ordinary at 41.9%, gap +20.6 | INCONCLUSIVE |

A is REJECTED because walls bounced less often than ordinary levels in weeks 1-3
(a flip in one half), and the overall gap (+6.7) is far below the +15 needed to confirm.

## Reported, not judged
- Recorded share of minutes in the window: 61.2%.
- Gaps over 2 hours: 40.

```
Gaps over 2 hours: 40
  2026-10-17 12:42 -> 2026-10-17 16:36  (3.9 h)
  2026-10-18 12:39 -> 2026-10-18 17:29  (4.8 h)
  2026-10-19 11:06 -> 2026-10-19 16:35  (5.5 h)
  2026-10-20 09:42 -> 2026-10-20 16:19  (6.6 h)
  2026-10-21 09:18 -> 2026-10-21 17:14  (8.0 h)
  2026-10-22 11:27 -> 2026-10-22 16:44  (5.3 h)
  2026-10-23 09:55 -> 2026-10-23 17:32  (7.6 h)
  2026-10-24 08:25 -> 2026-10-24 16:35  (8.2 h)
  2026-10-24 20:20 -> 2026-10-25 19:09  (22.8 h)
  2026-10-25 21:00 -> 2026-10-25 23:37  (2.6 h)
  2026-10-26 07:06 -> 2026-10-26 15:12  (8.1 h)
  2026-10-26 20:20 -> 2026-10-26 23:25  (3.1 h)
  2026-10-27 02:08 -> 2026-10-28 22:26  (44.3 h)
  2026-10-29 11:05 -> 2026-10-29 17:59  (6.9 h)
  2026-10-30 08:33 -> 2026-10-30 14:46  (6.2 h)
  2026-10-31 12:45 -> 2026-10-31 18:46  (6.0 h)
  2026-11-01 10:59 -> 2026-11-01 17:49  (6.8 h)
  2026-11-02 10:29 -> 2026-11-02 16:48  (6.3 h)
  2026-11-03 10:16 -> 2026-11-03 23:38  (13.4 h)
  2026-11-04 10:38 -> 2026-11-04 16:20  (5.7 h)
  2026-11-05 10:09 -> 2026-11-05 16:03  (5.9 h)
  2026-11-06 10:04 -> 2026-11-06 16:42  (6.7 h)
  2026-11-07 09:10 -> 2026-11-07 14:38  (5.5 h)
  2026-11-08 11:27 -> 2026-11-08 16:06  (4.7 h)
  2026-11-09 10:48 -> 2026-11-09 17:22  (6.6 h)
  2026-11-11 10:09 -> 2026-11-12 01:19  (15.2 h)
  2026-11-12 10:10 -> 2026-11-12 16:57  (6.8 h)
  2026-11-13 10:06 -> 2026-11-13 15:49  (5.7 h)
  2026-11-14 10:00 -> 2026-11-14 18:14  (8.2 h)
  2026-11-15 09:33 -> 2026-11-15 16:45  (7.2 h)
  2026-11-16 09:59 -> 2026-11-16 21:08  (11.2 h)
  2026-11-17 09:23 -> 2026-11-17 15:08  (5.8 h)
  2026-11-18 12:13 -> 2026-11-18 16:24  (4.2 h)
  2026-11-19 13:49 -> 2026-11-19 18:18  (4.5 h)
  2026-11-20 10:39 -> 2026-11-20 17:46  (7.1 h)
  2026-11-21 12:41 -> 2026-11-21 17:34  (4.9 h)
  2026-11-22 08:53 -> 2026-11-22 17:19  (8.4 h)
  2026-11-23 11:11 -> 2026-11-23 17:17  (6.1 h)
  2026-11-24 11:45 -> 2026-11-24 19:43  (8.0 h)
  2026-11-25 10:30 -> 2026-11-25 16:48  (6.3 h)
```

| | Reading A | Reading B |
|---|---|---|
| Buy walls | 16 touches, bounce 31.2% | 20 touches, bounce 40.0% |
| Sell walls | 14 touches, bounce 64.3% | 13 touches, bounce 61.5% |
| Buy ordinary | 33 touches, bounce 39.4% | 33 touches, bounce 39.4% |
| Sell ordinary | 77 touches, bounce 40.3% | 77 touches, bounce 40.3% |
| Walls that qualified | 206 (buy 154, sell 52) | 154 (buy 107, sell 47) |
| Vanished in view before being touched | 6 (buy 4, sell 2) | 21 (buy 16, sell 5) |
| Wall touches skipped because of gaps | 0 | 3 |
| Ordinary touches skipped because of gaps | 0 | 0 |

## Caveats
- Only 30 wall touches in A, exactly the minimum. The weeks 1-3 flip is 4 bounces out of 14 touches, so it is noisy. The rules are fixed, so it counts as written.
- The halves are uneven: 24 ordinary touches in weeks 1-3 versus 86 in weeks 4-6.
- Zero ordinary touches were skipped because of gaps. Not investigated; may simply be rare.
- A has more qualified walls than B (206 vs 154), consistent with A restarting its hold after each night gap while B bridges it. Not investigated.
- The recorder caught 61.2% of minutes; nobody saw the book in the gaps. Reading B is weaker for that reason.

Sell-wall vs buy-wall split noticed after results; idea only, not a finding.
