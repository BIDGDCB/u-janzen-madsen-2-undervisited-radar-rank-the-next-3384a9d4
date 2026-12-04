# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/BIDGDCB/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/BIDGDCB/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A forecaster that reads one snapshot of Roblox game records and ranks the
under-25,000-visit titles most likely to pass 100,000 visits within the
next 30 days.

## Approach

For each eligible game the program projects its next 30 days of visits by
extrapolating its recent daily level at its sustained log-growth rate, and
ranks by `log(visits + projected future visits)`:

- **Sustained growth, not spikes.** Growth is the log-linear slope of
  winsorized daily visits, taking the smaller of the 14-day slope and the
  last-7-day slope, so a one-day spike that fades cannot inflate it. The
  level is a median of the last week, and a fading-spike penalty applies
  when the last 3 days sit far below the week's peak day.
- **Staying power.** The growth rate is scaled by a quality factor from
  favorites/visits and average session length.
- **New launches are not trusted.** Games with under 7 days of history get
  no growth credit — a 2–3 day trend says almost nothing about the next
  month — so they are projected flat.
- **The week kind sets the bar.** The platform's own drift (median
  log-slope across every game in the snapshot) reveals whether the week is
  viral, normal, quiet, or a no-breakout week. The pick threshold and list
  cap follow the week kind, and a week that looks like nothing broke out
  outputs an empty list — any pick there scores 0.

## Round 2: input hardening

Real snapshots are messy, and one bad record used to be able to abort the
whole run. Every numeric field now passes through a `num()` sanitizer in
`main.py` before it is used:

- `game_score`, `platform_drift`, and `rank` coerce or drop non-numeric
  and negative daily counts, visits, favorites, and session lengths —
  booleans, strings, `null`, and infinities are treated as missing rather
  than crashing the run.
- A game whose `daily_visits` is not a list is skipped instead of raising.
- A game without a string `id` is skipped, so a malformed record can never
  reach the output list.

The ranking logic itself is unchanged: sanitization only removes or
neutralizes records the forecaster could not have scored anyway, so a
clean snapshot produces exactly the same ranking as before.

## Verified result

Calibrated on the 12 public practice snapshots: all 13 public examples
pass the kit checker (tiny example scores 1.0; practice snapshots score
0.61–1.0, all above the 0.4 bar), including empty lists on all three
no-breakout weeks. Mean score across the public examples: **0.7745**.

## Run it

```sh
python3 main.py
```

The grader runs it with `/input/<id>.in` mounted and writes the answer to
`/output/<id>.out`. Locally you can also pass paths explicitly, or use the
env convention:

```sh
python3 main.py examples/input/p01.in /tmp/p01.out
MAKEFUN_INPUT_DIR=/path/to/input MAKEFUN_OUTPUT_DIR=/path/to/output python3 main.py
```

The answer is `{"ranked": [...]}` — at most 10 eligible game ids, likeliest
first, or an empty list. Deterministic, standard library only, about
0.06 seconds per snapshot.

---

Built for [make.fun](https://make.fun/r/6s2kbv28?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) — join with referral code `6s2kbv28`.
