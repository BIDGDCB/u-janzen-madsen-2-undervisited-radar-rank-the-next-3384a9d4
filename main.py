#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON ({"snapshot_date": ..., "games": [...]}) from
<input>/<id>.in and writes {"ranked": [...]} to <output>/<id>.out.

Approach (fitted on the 12 public practice snapshots):
  * For each eligible game (visits < 25,000) project its next 30 days of
    visits by extrapolating its recent daily level at its sustained
    log-growth rate, then score = log(visits + projected future visits).
  * Growth is the log-linear slope of winsorized daily visits, taking the
    smaller of the 14-day slope and the last-7-day slope, so a one-day
    spike that fades cannot inflate it.  The level is a median of the last
    week (spike-resistant).  Games with < 7 days of history get no growth
    credit: their slope is untrustworthy, so they are projected flat.
  * Growth is scaled by a quality factor from favorites/visits and
    average session length (staying power), and a fading-spike penalty
    applies when the last 3 days sit far below the week's peak.
  * The platform's own drift (median log-slope across every game in the
    snapshot) reveals the week kind: viral weeks drift up, quiet weeks
    drift down, no-breakout weeks drift down hardest.  The pick threshold
    and list cap follow the week kind, and a no-breakout-looking week
    outputs an empty list (any pick there scores 0).
Deterministic, standard library only, well under 2 seconds per snapshot.
Inputs are sanitized (non-numeric or negative daily counts, visits,
favorites and session lengths are ignored or coerced) so one malformed
game record cannot abort the whole snapshot.
"""

import json
import math
import os
import statistics
import sys

# --- fitted constants (calibrated on the 12 practice snapshots) ---
Q0 = 0.70        # base quality factor on the growth rate
QF = 0.15        # favorites/visits contribution (capped at fav 0.10)
QS = 0.26        # avg session length contribution (capped at 25 min)
GCAP = 0.18      # max daily log-growth credited
NEWG = 0.0       # growth credited to games with < 7 days of history
PK = 1.36        # fading-spike penalty weight
PK0 = 0.78       # peak-ratio below which the penalty applies
DRIFT_NONE = -0.0087   # below this drift: week looks like no breakouts
DRIFT_QUIET = 0.005     # below this: quiet week
DRIFT_VIRAL = 0.023     # at/above this: viral week
THR_QUIET = 11.6952    # log(120000): pick bar, quiet week
THR_NORM = 11.7753     # log(130000): pick bar, normal week
THR_VIRAL = 11.5129    # log(100000): pick bar, viral week
CAP_QUIET = 4
CAP_NORM = 5
CAP_VIRAL = 10
ELIGIBLE = 25000
HORIZON = 30


def num(x, default=0.0):
    """A finite number as a float, or default for anything else."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return default
    return float(x) if math.isfinite(x) else default


def loglin_slope(xs, ys):
    """Least-squares slope of ys against xs; 0 when undetermined."""
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def platform_drift(games):
    """Median log-slope of log(daily+1) across every game: the week kind."""
    slopes = []
    for g in games:
        raw = g.get("daily_visits")
        d = [num(v) for v in raw if num(v, -1) >= 0] if isinstance(raw, list) else []
        if not d:
            continue
        n = len(d)
        ys = [math.log(v + 1) for v in d]
        slopes.append(loglin_slope(list(range(n)), ys))
    return statistics.median(slopes) if slopes else 0.0


def game_score(g):
    """Log projected 30-day total for one eligible game, or None to skip."""
    raw = g.get("daily_visits")
    d = [num(v) for v in raw if num(v, -1) >= 0] if isinstance(raw, list) else []
    visits = num(g.get("visits"))
    if visits >= ELIGIBLE or not d:
        return None
    nz = [v for v in d if v > 0]
    nzc = len(nz)
    if nzc == 0:
        return None
    n = len(d)
    # Winsorize at 3x the median nonzero day: one spike day must not
    # move the level or the slope.
    med = sorted(nz)[len(nz) // 2]
    cap = max(3.0 * med, 1)
    dw = [min(v, cap) for v in d]

    pts = [(i, math.log(v)) for i, v in enumerate(dw) if v > 0]
    slope14 = loglin_slope([p[0] for p in pts], [p[1] for p in pts])
    # Slope over the last week (at least the last min(7, n) days).
    w0 = max(0, n - 7)
    pts7 = [(i, math.log(v)) for i, v in enumerate(dw[w0:], start=w0) if v > 0]
    slope7 = (loglin_slope([p[0] for p in pts7], [p[1] for p in pts7])
              if len(pts7) >= 2 else slope14)

    # Spike-resistant recent level: median of the last week's nonzero
    # days for young games; for established games the median of the last
    # week, lifted at most 30% toward the last-3-day mean.
    last_nz = [v for v in dw[w0:] if v > 0]
    if nzc < 7:
        level = statistics.median(last_nz) if last_nz else 0.0
    else:
        med7 = statistics.median(last_nz) if last_nz else 0.0
        l3 = sum(dw[-3:]) / 3.0
        level = min(med7 * 1.3, max(l3, med7))
    if level <= 0:
        return None

    fav = num(g.get("favorites")) / visits if visits else 0.0
    sess = num(g.get("avg_session_min"))
    quality = Q0 + QF * min(fav / 0.10, 1.0) + QS * min(sess / 25.0, 1.0)
    if nzc >= 7:
        growth = min(slope14, slope7) * quality
    else:
        growth = NEWG * quality
    growth = min(max(growth, -0.05), GCAP)

    if abs(growth) < 1e-9:
        future = level * HORIZON
    else:
        e = math.exp(growth)
        future = level * e * (e ** HORIZON - 1) / (e - 1)
    score = math.log(max(visits + future, 1.0))

    # Fading spike: last 3 days far below the week's peak day.
    peak = max(d)
    peak_ratio = (sum(d[-3:]) / 3.0) / peak if peak > 0 else 1.0
    if peak_ratio < PK0:
        score -= PK * math.log(PK0 / max(peak_ratio, 0.02))
    return score


def rank(snapshot):
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    if drift < DRIFT_NONE:
        return []
    if drift < DRIFT_QUIET:
        cap, thr = CAP_QUIET, THR_QUIET
    elif drift < DRIFT_VIRAL:
        cap, thr = CAP_NORM, THR_NORM
    else:
        cap, thr = CAP_VIRAL, THR_VIRAL
    scored = []
    for g in games:
        gid = g.get("id")
        if not isinstance(gid, str):
            continue
        s = game_score(g)
        if s is not None and s >= thr:
            scored.append((s, gid))
    # Highest score first; id breaks ties deterministically.
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [gid for _, gid in scored[:cap]]


def find_paths():
    """Locate the single <id>.in and its <id>.out.

    Grader: /input/<id>.in -> /output/<id>.out.  Locally, argv[1]/argv[2]
    or MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR may name them instead.
    """
    if len(sys.argv) >= 3:
        return sys.argv[1], sys.argv[2]
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if os.path.isfile(in_dir):  # env/argv named a file, not a directory
        case = os.path.basename(in_dir)
        stem = case[:-3] if case.endswith(".in") else os.path.splitext(case)[0]
        return in_dir, os.path.join(out_dir, stem + ".out")
    ins = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    if not ins:
        raise SystemExit("no .in file in %s" % in_dir)
    case = ins[0]
    stem = case[:-3]
    return os.path.join(in_dir, case), os.path.join(out_dir, stem + ".out")


def main():
    in_path, out_path = find_paths()
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = rank(snapshot)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")


if __name__ == "__main__":
    main()
