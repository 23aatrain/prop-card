#!/usr/bin/env python3
"""NBA / NHL analyst check for the Line Shop (Aidan, Dec 14 2026: "test and see if there are any profitable analysts to add to line shop").

Action Network: every pre-game NBA or NHL spread, total, moneyline and team total pick (full game, first half, first quarter /
first period; no live picks, no props) from the public scoreboard picks API, 2023-24 season on, graded by Action Network,
1 unit risked at the posted price.

Walk-forward (same bar as his CFB / CBB lists): a pick counts as "from a profitable analyst" only if, before that day, the
analyst was up in units on at least MIN graded picks in that league. A bet type (spread / total / moneyline / team total) shows
analysts on the Line Shop only if those picks made 3%+ on it (100+ picks). Writes tools/{league}_records.json and updates pro-analysts.json (read by lines.html).

usage: python3 -I tools/pro_analyst_records.py nba|nhl
Read-only public data. Run by .github/workflows/pro-analysts.yml (Action Network can't be reached from everywhere).
"""
import json, re, sys, os, time, urllib.request, concurrent.futures as cf
from datetime import datetime, timezone, timedelta, date

LG = sys.argv[1]
URL = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/' + LG + '?date={d}'
MIN, MIN_ALL, MIN_TYPE, ROI_MIN = 50, 300, 100, 3.0
MARKET = [(re.compile(r'^spread_'), 'spread'), (re.compile(r'^(over|under)$'), 'total'), (re.compile(r'^ml_'), 'moneyline'),
          (re.compile(r'^(home|away)_(over|under)$'), 'teamtotal')]
PERIODS = ('game', 'competition', 'firsthalf', 'firstquarter', 'firstperiod')


def get(url):
    for a in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (pro-analysts)', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
        except Exception:
            if a == 3: return None
            time.sleep(2 + 3 * a)


ts = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def season_of(d):   # NBA/NHL season label by the October it starts
    y = d.year if d.month >= 9 else d.year - 1
    return f'{y}-{str(y + 1)[2:]}'


def main():
    today = datetime.now(timezone.utc).date()
    days, d = [], date(2023, 10, 1)
    while d < today:
        if d.month not in (7, 8, 9): days.append(d)
        d += timedelta(days=1)
    with cf.ThreadPoolExecutor(6) as ex:
        boards = list(ex.map(lambda x: get(URL.format(d=x.strftime('%Y%m%d'))), days))
    seen, picks, names, miss = set(), [], {}, 0
    for day, b in zip(days, boards):
        if b is None: miss += 1; continue
        for g in b.get('games') or []:
            start = ts(g.get('start_time'))
            for e in g.get('experts') or []:
                user = (e.get('username') or '').lower()
                if not user: continue
                for p in e.get('picks') or []:
                    if p.get('id') in seen or p.get('game_id') != g.get('id'): continue
                    seen.add(p.get('id'))
                    if p.get('is_live') or (p.get('period') or 'game') not in PERIODS: continue
                    if p.get('result') not in ('win', 'loss', 'push'): continue
                    mk = next((m for rx, m in MARKET if rx.match(str(p.get('type') or ''))), None)
                    if not mk: continue
                    made = ts(p.get('created_at'))
                    if start and made and made > start: continue
                    try: o = float(p.get('odds'))
                    except (TypeError, ValueError): continue
                    if not o: continue
                    u = (o / 100 if o > 0 else 100 / -o) if p['result'] == 'win' else (-1.0 if p['result'] == 'loss' else 0.0)
                    gd = (start or made).astimezone(timezone(timedelta(hours=-5))).date() if (start or made) else day
                    picks.append((gd, user, mk, p['result'], u))
                    names[user] = (e.get('name') or user).strip()
    if not picks: print('no picks read'); sys.exit(1)
    picks.sort()
    # walk-forward
    rec, bt, i = {}, {}, 0
    by_day = {}
    for x in picks: by_day.setdefault(x[0], []).append(x)
    for gd in sorted(by_day):
        for _, user, mk, res, u in by_day[gd]:
            r = rec.get(user, [0, 0, 0, 0.0])
            ok = r[0] + r[1] >= MIN and r[3] > 0
            s = season_of(gd)
            for key in (('all', 'all'), ('all', mk), (s, 'all'), (s, mk)):
                b = bt.setdefault('|'.join(key), {'ok': [0, 0.0], 'every': [0, 0.0]})
                b['every'][0] += 1; b['every'][1] += u
                if ok: b['ok'][0] += 1; b['ok'][1] += u
        for _, user, mk, res, u in by_day[gd]:   # records update after the day's games
            r = rec.setdefault(user, [0, 0, 0, 0.0]); r[{'win': 0, 'loss': 1, 'push': 2}[res]] += 1; r[3] += u
    roi = lambda v: round(100 * v[1] / v[0], 2) if v[0] else None
    table = {k: {'n_ok': v['ok'][0], 'roi_ok': roi(v['ok']), 'n_all': v['every'][0], 'roi_all': roi(v['every'])} for k, v in sorted(bt.items())}
    A = table.get('all|all', {})
    # Dec 14 2026: a bet type counts only if its profitable-to-date analysts made 3%+ (NBA analysts overall were +0.85% on 7,665
    # picks, spreads +0.25%: too close to break-even to call profitable; same bar as NHL bet grades)
    types = [m for _, m in MARKET if table.get(f'all|{m}', {}).get('n_ok', 0) >= MIN_TYPE and (table[f'all|{m}']['roi_ok'] or -1) >= ROI_MIN]
    passed = bool(types)
    keep = {u: 1 for u, r in rec.items() if r[0] + r[1] >= MIN and r[3] > 0}
    out = {'through': today.isoformat(), 'league': LG, 'min_picks': MIN, 'picks': len(picks), 'days_missed': miss,
           'rule': f'Walk-forward: analysts up in units on {MIN}+ graded {LG.upper()} picks before the day of the pick. Shown on the Line Shop '
                   f'only for bet types where those picks made {ROI_MIN:.0f}%+ ({MIN_TYPE}+ picks).',
           'passed': passed, 'types': types, 'backtest': table,
           'an': {names[u]: [r[0], r[1], r[2], round(r[3], 2)] for u, r in rec.items()}, 'an_users': {u: names[u] for u in rec}}
    json.dump(out, open(f'tools/{LG}_records.json', 'w'), ensure_ascii=False, indent=0)
    P = json.load(open('pro-analysts.json')) if os.path.exists('pro-analysts.json') else {}
    P[LG] = {'through': out['through'], 'passed': passed, 'types': types, 'users': keep if passed else {},
             'roi_ok': A.get('roi_ok'), 'n_ok': A.get('n_ok'), 'roi_all': A.get('roi_all'), 'n_all': A.get('n_all'),
             'by_type': {m: table.get(f'all|{m}') for _, m in MARKET},
             'by_season': {k.split('|')[0]: v for k, v in table.items() if k.endswith('|all') and not k.startswith('all')}}
    json.dump(P, open('pro-analysts.json', 'w'), indent=1)
    print(f'{LG}: {len(picks)} picks, {len(rec)} analysts, {len(keep)} up on {MIN}+; walk-forward profitable-to-date {A}; passed={passed} types={types}')
    for k, v in table.items():
        if k.startswith('all|') or k.endswith('|all'): print(' ', k, v)


if __name__ == '__main__':
    main()
