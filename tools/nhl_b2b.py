"""NHL paper test: home team on the second night of a back-to-back -> UNDER. PAPER ONLY, no alerts.
(Aidan, Dec 18 2026: "Want to try an nhl over/unders model?", then "Ok" to tracking this spot on NHL Potential bets.)

Backtest (DraftKings lines, every half-point total, 2024-25 to Dec 17 2026): home team played the day before -> under.
  vs opener: 2024-25 121 bets +7.1%, 2025-26 161 +16.0%, 2026-27 40 +5.8%
  vs close:  2024-25 +6.6%, 2025-26 +15.5%, 2026-27 +9.3%
Both teams on a back-to-back: also positive every season (155 games). Away team alone: no edge (lost 2 of 3 seasons), not tracked.
A full totals model (Team Grades total, shot and goal pace, goalie save %, rest, penalties, recent O/U) was tried and dropped:
it lost against closing lines in 2025-26 and changed sign with small setting changes.

Prices: best under at his books only (nhl-data/shop.json, FanDuel/BetMGM/Caesars/Fanatics/Novig/Kalshi). The line keeps updating
until puck drop (the last playable number counts, as in the backtest's close test); it locks once the game starts. DraftKings'
opener (nhl-data/odds_now.json) is kept for reference, and its closing total and under price (ESPN's odds feed) are added once the game
is graded (dk_close, dk_close_odds; Dec 22 2026, for the closing-line stats on the page). Each bet is sized
to win 1 unit (Aidan, Dec 22 2026); units only, no dollars.

  python3 tools/nhl_b2b.py SCHEDULE.parquet nhl-data      (in nhl-grades.yml after nhl_shop.py)
  python3 tools/nhl_b2b.py --test
"""
import sys, os, json
from datetime import datetime, timezone, timedelta, date


def pay(o):
    return 100 / -o if o < 0 else o / 100


def b2b_teams(games):
    """games: list of (gid, date_str, home, away). Returns {gid: (home_b2b, away_b2b)}."""
    played = {}
    for gid, d, h, a in games:
        for t in (h, a): played.setdefault(t, set()).add(d)
    out = {}
    for gid, d, h, a in games:
        y = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        out[gid] = (y in played.get(h, ()), y in played.get(a, ()))
    return out


def grade(b, hs, as_):
    tot = hs + as_
    b['score'] = f"{as_}-{hs}"; b['final'] = tot
    b['res'] = 'W' if tot < b['line'] else 'L' if tot > b['line'] else 'P'
    return size(b)


def size(b):
    """to win 1 unit: win +1, loss minus the risk"""
    b['pl'] = {'W': 1.0, 'L': -round(1 / pay(b['odds']), 3), 'P': 0.0}[b['res']]
    return b


def add_closes(bets):
    """DraftKings' closing total and under price for graded games that don't have one yet."""
    import nhl_espn as E
    from zoneinfo import ZoneInfo
    boards = {}
    for b in bets:
        if not b.get('res') or 'dk_close' in b: continue
        try:
            d = datetime.fromisoformat(b['t']).astimezone(ZoneInfo('America/New_York')).strftime('%Y%m%d')
            if d not in boards: boards[d] = E.board(d)
            r = next((r for r in boards[d] if (r['home'], r['away']) == (b['h'], b['a'])), None)
            o = E.parse_core(E.get(E.ODDS.format(r['eid']))) if r else None
            if o and o.get('tot') is not None: b['dk_close'], b['dk_close_odds'] = o['tot'], o.get('under')
        except Exception as e: print('no close for', b['gid'], repr(e)[:120])


def run(sched_path, D, now=None):
    import pandas as pd
    now = now or datetime.now(timezone.utc)
    s = pd.read_parquet(sched_path)
    s = s[s.game_type.astype(str).isin(['R', '2'])]
    s['gid'] = s.game_id.astype(int).astype(str)
    s['d'] = s.game_date.astype(str).str[:10]
    flags = b2b_teams(list(zip(s.gid, s.d, s.home_team_abbr, s.away_team_abbr)))
    rd = lambda f, dflt: json.load(open(os.path.join(D, f))) if os.path.exists(os.path.join(D, f)) else dflt
    shop = {str(r['gid']): r for r in rd('shop.json', {}).get('rows', [])}
    odds = {str(r.get('gid')): r for r in rd('odds_now.json', {}).get('rows', [])}
    live = {str(r.get('gid')) for r in rd('odds_now.json', {}).get('rows', []) if r.get('state') not in (None, 'pre')}
    log = rd('b2b.json', {'bets': []})
    have = {b['gid']: b for b in log['bets']}
    stamp = now.isoformat(timespec='seconds')
    for x in s.itertuples():
        hb, ab = flags[x.gid]
        if not hb: continue
        t = pd.Timestamp(x.game_time)
        t = t.tz_localize('UTC') if t.tzinfo is None else t
        started = t.to_pydatetime() <= now or x.gid in live or str(x.game_state) not in ('FUT', 'PRE')
        b = have.get(x.gid)
        if not started:
            r = shop.get(x.gid)
            if not r or r.get('tot') is None or r.get('under') is None: continue   # no line at his books yet
            if b is None:
                b = dict(gid=x.gid, t=t.isoformat(), h=x.home_team_abbr, a=x.away_team_abbr, both=bool(ab), u=1.0, logged=stamp)
                log['bets'].append(b); have[x.gid] = b
            o = odds.get(x.gid, {})
            b.update(line=float(r['tot']), odds=float(r['under']), bk=r.get('under_bk'), upd=stamp,
                     dk_open=o.get('tot_open'), dk_open_odds=o.get('under_open'))
        elif b is not None and not b.get('res') and str(x.game_state) in ('OFF', 'FINAL') and pd.notna(x.home_score):
            grade(b, int(x.home_score), int(x.away_score))
    for b in log['bets']:
        if b.get('res'): size(b)   # older bets follow the same sizing
    add_closes(log['bets'])
    log['bets'].sort(key=lambda b: b['t'])
    log['updated'] = datetime.now(timezone(timedelta(hours=-5))).strftime('%a %b %-d, %-I:%M %p ET')
    json.dump(log, open(os.path.join(D, 'b2b.json'), 'w'), indent=1)
    return log


def _test():
    f = b2b_teams([('1', '2026-12-17', 'BOS', 'STL'), ('2', '2026-12-18', 'BOS', 'TOR'), ('3', '2026-12-18', 'NYR', 'STL'), ('4', '2026-12-18', 'MTL', 'OTT')])
    assert f['2'] == (True, False) and f['3'] == (False, True) and f['4'] == (False, False) and f['1'] == (False, False)
    assert grade(dict(line=5.5, odds=-110), 2, 3)['res'] == 'W'
    assert grade(dict(line=5.5, odds=-110), 4, 3)['res'] == 'L'
    assert grade(dict(line=6.0, odds=-110), 3, 3)['res'] == 'P'
    assert grade(dict(line=6.5, odds=120), 1, 2)['pl'] == 1 and grade(dict(line=2.5, odds=125), 1, 2)['pl'] == -.8 and grade(dict(line=2.5, odds=-130), 1, 2)['pl'] == -1.3
    print('ok')


if __name__ == '__main__':
    if sys.argv[1:] == ['--test']: _test()
    else: run(sys.argv[1], sys.argv[2])
