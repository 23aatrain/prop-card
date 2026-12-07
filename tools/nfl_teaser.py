#!/usr/bin/env python3
"""Teaser check for the NFL pre-game board (Aidan, Dec 7 2026: "can you add to the pregame check for each future game as part
of the scheduled run", after asking whether DAL @ SEA was teaserable and how teaser legs had done this season).

For every game on the board, each side is checked as a 6-point teaser leg at the game's current spread (nfl-data/bets.csv
market_home, nflverse's line when the grades last ran) and total (nfl-data/totals.csv market_total):
  * classic underdog leg: +1.5 to +2.5, teased to +7.5 / +8.5 (through both the 3 and the 7)
  * classic favorite leg: -7.5 to -8.5, teased to -1.5 / -2.5 (through both the 7 and the 3)
  * anything else: not a teaser leg (the 6 points don't cross both key numbers)
A leg is "profitable" only if its type has beaten the 2-team 6-point teaser break-even (73.9% a leg at -120) since 2021, scored
from nflverse's closing spreads (games.csv). Dec 7 2026 check: underdog legs 192-59 (76.5%) in 2021-25 and 31-8 this season;
favorite legs only 76-34 (69.1%) in 2021-25 and 11-6 this season, so favorite legs are shown as classic but not profitable.
The total is a note only (dogs were 78.0% with totals of 49 or less, 76.5% overall).

Records are recomputed every run from games.csv, so the board always shows this season's record so far.
"""
import csv, os, subprocess

GAMES_URL = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'
TEASE = 6.0
BREAKEVEN = 0.739      # 2-team 6-point teaser at -120: sqrt(120/220)
LOW_TOTAL = 49.0
FIX = {'JAC': 'JAX', 'LAR': 'LA', 'WSH': 'WAS'}


def tm(t): return FIX.get(t, t)


def kind(line):
    """line = the team's own spread (negative = favored)."""
    if line > 0 and 1.5 <= line <= 2.5: return 'dog'
    if line < 0 and 7.5 <= -line <= 8.5: return 'fav'
    return None


def load_games(path=None):
    try:
        if path and os.path.exists(path): return list(csv.DictReader(open(path)))
        txt = subprocess.run(['curl', '-sSfL', '--max-time', '60', GAMES_URL], capture_output=True, text=True, check=True).stdout
        return list(csv.DictReader(txt.splitlines()))
    except Exception:
        return []


def records(rows, season):
    """{'dog'|'fav': {'season': [w, l, p], 'since2021': [w, l, p]}} from final regular- and post-season games."""
    R = {k: {'season': [0, 0, 0], 'since2021': [0, 0, 0]} for k in ('dog', 'fav')}
    for r in rows:
        try:
            yr = int(r['season']); hs = float(r['spread_line']); a, h = int(r['away_score']), int(r['home_score'])
        except (ValueError, KeyError, TypeError):
            continue
        for line, marg in ((-hs, h - a), (hs, a - h)):     # nflverse spread_line: positive = home favored
            k = kind(line)
            if not k: continue
            res = marg + line + TEASE
            i = 0 if res > 0 else 1 if res < 0 else 2
            if yr == season: R[k]['season'][i] += 1
            elif 2021 <= yr < season: R[k]['since2021'][i] += 1
    return R


def pct(r): return r[0] / (r[0] + r[1]) if r[0] + r[1] else None


def fmt(r):
    s = f"{r[0]}-{r[1]}" + (f"-{r[2]}" if r[2] else '')
    p = pct(r)
    return s + (f" ({p * 100:.1f}%)" if p is not None else '')


def check(home, away, market_home, total, R):
    """market_home = expected home margin (positive = home favored), as in bets.csv."""
    legs = []
    for team, line in ((away, market_home), (home, -market_home)):
        k = kind(line)
        teased = line + TEASE
        leg = dict(team=team, line=line, teased=teased, kind=k)
        if k:
            hist = R[k]['since2021']; p = pct(hist)
            leg['profitable'] = p is not None and p >= BREAKEVEN
            word = 'Underdog' if k == 'dog' else 'Favorite'
            leg['note'] = (f"{word} leg {line:+g} to {teased:+g} crosses the 3 and the 7. Since 2021: {fmt(hist)}; this season: {fmt(R[k]['season'])}. "
                           f"Break-even for a 2-team 6-point teaser at -120 is {BREAKEVEN * 100:.1f}% a leg.")
            if k == 'fav' and not leg['profitable']:
                leg['note'] += ' Favorite legs have lost money since 2021, so this is not a bet.'
        else:
            leg['profitable'] = False
            # final margins (team's points minus opponent's) that lose at the line but win teased: -line-6 < m <= -line
            hit = lambda n: any(-line - TEASE < m <= -line for m in (n, -n))
            got = ' and '.join(w for n, w in ((3, 'the 3'), (7, 'the 7')) if hit(n)) or 'neither key number'
            leg['note'] = f"{line:+g} to {teased:+g} crosses {got}" + (", not both" if got != 'neither key number' else '') + ": not a classic teaser leg."
        legs.append(leg)
    good = [l for l in legs if l['profitable']]
    note = (f"Teaser leg: {', '.join(f'{l['team']} {l['teased']:+g}' for l in good)}." if good
            else 'Not teaserable: neither side is a profitable teaser leg at this spread.')
    if total is not None:
        note += f" Total {total:g}" + (" (49 or under, where teasers do best)." if total <= LOW_TOTAL else " (over 49: in higher-scoring games 6 points is worth a little less).")
    return dict(spread_home=market_home, total=total, legs=legs, teaserable=bool(good), note=note)


def add_teasers(B, betsf, totalsf, season, games_path=None):
    """Adds g['teaser'] to every board game with a spread in bets.csv, and B['teaser_records']. Returns (n_games, n_teaserable, why)."""
    rows = load_games(games_path)
    if not rows: return 0, 0, 'nflverse games.csv could not be read: teaser records left off'
    R = records(rows, int(season or 0))
    B['teaser_records'] = {k: {'season': fmt(v['season']), 'since2021': fmt(v['since2021'])} for k, v in R.items()}
    B['teaser_note'] = (f"Teaser check: 6-point legs. Underdogs +1.5 to +2.5 since 2021 {fmt(R['dog']['since2021'])}, this season {fmt(R['dog']['season'])}; "
                        f"favorites -7.5 to -8.5 since 2021 {fmt(R['fav']['since2021'])}, this season {fmt(R['fav']['season'])}. "
                        f"Break-even {BREAKEVEN * 100:.1f}% a leg (2-team at -120). Spreads are nflverse's when your team grades last ran; check the current line before you bet.")
    spread = {}
    for r in csv.DictReader(open(betsf)):
        try: spread[r['matchup'].replace(' ', '')] = float(r['market_home'])
        except (ValueError, KeyError): pass
    tot = {}
    if totalsf and os.path.exists(totalsf):
        for r in csv.DictReader(open(totalsf)):
            try: tot[r['matchup'].replace(' ', '')] = float(r['market_total'])
            except (ValueError, KeyError): pass
    # fallback for a board game bets.csv no longer lists: nflverse's own line in games.csv (same sign: positive = home favored)
    nv = {}
    for r in rows:
        if str(r.get('season')) != str(season): continue
        try: nv[f"{tm(r['away_team'])}@{tm(r['home_team'])}"] = (float(r['spread_line']), float(r['total_line']) if r.get('total_line') else None)
        except (ValueError, KeyError, TypeError): pass
    n = good = 0
    for g in B.get('games', []):
        keys = [f"{g['away']}@{g['home']}", f"{tm(g['away'])}@{tm(g['home'])}"]
        mh = next((spread[k] for k in keys if k in spread), None)
        t = next((tot[k] for k in keys if k in tot), None)
        if mh is None and keys[1] in nv: mh, t = nv[keys[1]][0], (t if t is not None else nv[keys[1]][1])
        if mh is None: continue
        g['teaser'] = check(tm(g['home']), tm(g['away']), mh, t, R)
        n += 1; good += g['teaser']['teaserable']
    return n, good, f"teaser check: {n} games, {good} with a profitable teaser leg"
