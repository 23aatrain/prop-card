#!/usr/bin/env python3
"""NBA props PAPER board (Aidan, Dec 20 2026: "resume the test but only use it as paper", set up "similar to what we do for NFL":
pre-game props board, profitable analysts only, early props board, nightly paper grading). PAPER ONLY: no bets, no alerts.

Each run (.github/workflows/nba-props-paper.yml, every 30 minutes from late morning to late night ET, so early posts are graded as soon as
they appear and the board keeps updating to tip):
  1. Pulls Action Network's public NBA picks feed for the last 3 days and today, and adds every pre-game player-prop pick to the history
     (picks.csv.gz on the nba-props-data branch; started from the Dec 20 2026 backtest's 2023-24 on history).
  2. Analyst records from that history (Action Network's own grading, 1 unit risked at the posted price, games before today only).
     "Profitable" = up in units on 50+ graded NBA prop picks (the backtest found this beat a by-prop-type list for NBA).
  3. Grades today's props from profitable analysts with tools/nba_props_model.py at the analyst's posted price (hoopR / ESPN box scores).
     PAPER PLAY = profitable analyst + model EV above 0 + priced -150 or better (Aidan's limit). Logged once per prop, at the first
     price that qualified, in nba-data/props/paper.csv; never changed afterwards, even if the line or the model moves.
  4. Grades finished paper plays from the box scores (DNP = void) and writes the record.
Outputs (main): nba-data/props/board.json, paper.csv, summary.json, read by nba-props.html. No dollar amounts anywhere.

usage: python3 tools/nba_props_paper.py HISTORY.csv.gz player_box_CUR.parquet player_box_PREV.parquet
SportsLine NBA prop picks aren't read: their history can't be pulled in bulk, so no SportsLine analyst can be shown to be profitable."""
import csv, gzip, json, math, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_props_model as NM

ET = ZoneInfo('America/New_York')
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'nba-data', 'props')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/nba?date={d}'
PC = ['id', 'user', 'expert', 'game_id', 'away', 'home', 'starts', 'created', 'play', 'ptype', 'side', 'line', 'odds', 'result', 'actual', 'units_net']
LOGC = ['key', 'date', 'start', 'game', 'away', 'home', 'player', 'team', 'stat', 'side', 'line', 'odds', 'experts', 'proj', 'p', 'ev', 'logged',
        'actual', 'result', 'units']
MIN, LIMIT = 50, -150
ts = lambda s: datetime.fromisoformat(str(s).replace('Z', '+00:00')) if s else None


def get(u):
    for a in range(4):
        try:
            r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (nba-props-paper)', 'Accept': 'application/json'})
            with urllib.request.urlopen(r, timeout=60) as f: return json.load(f)
        except Exception:
            if a == 3: return None
            time.sleep(2 + 3 * a)


def pay(o): return o / 100 if o > 0 else 100 / -o
def to_win(res, o): return 1.0 if res == 'Win' else -1 / pay(o) if res == 'Loss' else 0.0   # paper plays are sized to win 1 unit (Aidan, Dec 22 2026)


def main(histf, curf, prevf):
    import pandas as pd
    now = datetime.now(timezone.utc); today = now.astimezone(ET).date()
    os.makedirs(OUT, exist_ok=True)
    # 1. history + refresh
    hist = {r['id']: r for r in csv.DictReader(gzip.open(histf, 'rt'))} if os.path.exists(histf) else {}
    boards = {}
    for k in range(3, -1, -1):
        d = today - timedelta(days=k); b = get(AN.format(d=d.strftime('%Y%m%d')))
        if b is None: print('Action Network feed missing for', d); continue
        boards[d] = b
        for g in b.get('games') or []:
            T = {t['id']: t.get('full_name') for t in g.get('teams') or []}
            for e in g.get('experts') or []:
                for p in e.get('picks') or []:
                    if p.get('type') != 'custom' or p.get('is_live') or (p.get('period') or 'game') not in ('game', 'competition'): continue
                    if not NM.is_player_prop(p.get('custom_pick_type')): continue
                    opt = (p.get('custom_pick_rules') or {}).get('options', {}).get(str((p.get('meta') or {}).get('option_type_id')), {})
                    hist[str(p['id'])] = dict(id=p['id'], user=(e.get('username') or '').lower(), expert=(e.get('name') or '').strip(),
                                              game_id=p.get('game_id'), away=T.get(g.get('away_team_id')), home=T.get(g.get('home_team_id')),
                                              starts=p.get('starts_at') or g.get('start_time'), created=p.get('created_at'), play=p.get('play'),
                                              ptype=p.get('custom_pick_type'), side=opt.get('option_type', ''), line=p.get('value'), odds=p.get('odds'),
                                              result=p.get('result'), actual=p.get('actual_value'), units_net=p.get('units_net'))
    with gzip.open(histf, 'wt', newline='') as f:
        w = csv.DictWriter(f, fieldnames=PC); w.writeheader()
        for r in sorted(hist.values(), key=lambda r: str(r['starts'])): w.writerow({k: r.get(k, '') for k in PC})
    # 2. analyst records (settled pre-game picks, games before today)
    rec = {}
    for r in hist.values():
        st, mk = ts(r['starts']), ts(r['created'])
        if r['result'] not in ('win', 'loss', 'push') or not st or not mk or mk > st or st.astimezone(ET).date() >= today: continue
        try: o = float(r['odds'])
        except (TypeError, ValueError): continue
        if not o: continue
        v = rec.setdefault(r['user'], {'name': r['expert'], 'w': 0, 'l': 0, 'p': 0, 'u': 0.0})
        v[{'win': 'w', 'loss': 'l', 'push': 'p'}[r['result']]] += 1
        v['u'] += pay(o) if r['result'] == 'win' else -1.0 if r['result'] == 'loss' else 0.0
    ok = {u for u, v in rec.items() if v['w'] + v['l'] >= MIN and v['u'] > 0}
    # 3. model
    rows = []
    for f in (prevf, curf):
        if not os.path.exists(f): continue
        b = pd.read_parquet(f)
        b = b[(b.did_not_play != True) & b.minutes.notna()]
        for r in b.itertuples(index=False):
            try: mn = float(r.minutes)
            except (TypeError, ValueError): continue
            if mn <= 0: continue
            g = lambda x: float(x) if x == x and x is not None else 0.0
            rows.append(dict(d=pd.Timestamp(r.game_date).date(), name=r.athlete_display_name, team=r.team_display_name, opp=r.opponent_team_display_name,
                             min=mn, pts=g(r.points), reb=g(r.rebounds), ast=g(r.assists), fg3=g(r.three_point_field_goals_made),
                             stl=g(r.steals), blk=g(r.blocks), tov=g(r.turnovers)))
    M = NM.Model(rows)
    played = {(r['d'], r['name']): r for r in rows}
    team_days = {(r['d'], r['team']) for r in rows}
    # 4. today's board
    logf = os.path.join(OUT, 'paper.csv')
    log = list(csv.DictReader(open(logf))) if os.path.exists(logf) else []
    have = {r['key'] for r in log}
    games = {}
    tb = boards.get(today) or {}
    for g in tb.get('games') or []:
        T = {t['id']: t.get('full_name') for t in g.get('teams') or []}
        away, home = NM.TEAM.get(T.get(g.get('away_team_id')), T.get(g.get('away_team_id'))), NM.TEAM.get(T.get(g.get('home_team_id')), T.get(g.get('home_team_id')))
        start = ts(g.get('start_time'))
        G = games.setdefault(g['id'], dict(id=g['id'], away=away, home=home, start=g.get('start_time'),
                                           tip_et=start.astimezone(ET).strftime('%a %b %-d, %-I:%M %p ET') if start else '',
                                           started=bool(start and start <= now), props={}, other=0))
        for e in g.get('experts') or []:
            user = (e.get('username') or '').lower()
            for p in e.get('picks') or []:
                if p.get('type') != 'custom' or p.get('is_live') or not NM.is_player_prop(p.get('custom_pick_type')): continue
                mk = ts(p.get('created_at'))
                if start and mk and mk > start: continue
                if user not in ok: G['other'] += 1; continue
                stat, fixed, fside = NM.ptype(p.get('custom_pick_type'), p.get('play'))
                opt = (p.get('custom_pick_rules') or {}).get('options', {}).get(str((p.get('meta') or {}).get('option_type_id')), {})
                side = fside or opt.get('option_type', '')
                try: line = float(fixed if fixed is not None else p.get('value')); odds = float(p.get('odds'))
                except (TypeError, ValueError): continue
                name = M.find(p.get('play'), {away, home}, today) if stat else None
                label = name or str(p.get('play') or '').split(' ')[0]
                key = f"{today}|{g['id']}|{label}|{NM.NAME.get(stat, p.get('custom_pick_name'))}|{side}"
                E = G['props'].setdefault(key, dict(key=key, player=label, team=M.team_of.get(name, '') if name else '',
                                                    stat=NM.NAME.get(stat, p.get('custom_pick_name') or 'Other'), side=side, offers=[], experts=[]))
                v = rec[user]
                E['experts'].append(dict(name=v['name'], rec=f"{v['w']}-{v['l']}-{v['p']}", units=round(v['u'], 1), line=line, odds=odds,
                                         posted=mk.astimezone(ET).strftime('%-I:%M %p') if mk else ''))
                gr = M.grade(name, today, stat, line, side, odds) if (name and stat and side in ('Over', 'Under')) else None
                E['offers'].append(dict(line=line, odds=odds, g=gr))
    board = []
    for G in sorted(games.values(), key=lambda g: g['start'] or ''):
        props = []
        for E in G['props'].values():
            gr = [o for o in E['offers'] if o['g']]
            best = max(gr, key=lambda o: o['g']['ev']) if gr else None
            inlim = [o for o in gr if o['odds'] >= LIMIT]
            bl = max(inlim, key=lambda o: o['g']['ev']) if inlim else None
            if not best: status, why = 'no model', 'No model for this prop (player not matched, too few games, or a market the model doesn\u2019t cover).'
            elif bl and bl['g']['ev'] > 0: status, why = 'paper', ''
            elif best['g']['ev'] > 0: status, why = 'over limit', 'The model likes it only at a price worse than -150.'
            else: status, why = 'model disagrees', 'The model\u2019s chance is below the price\u2019s break-even.'
            use = bl if status == 'paper' else best
            E2 = dict(player=E['player'], team=E['team'], stat=E['stat'], side=E['side'], experts=E['experts'], n_experts=len(E['experts']),
                      status=status, why=why, line=use['line'] if use else E['offers'][0]['line'], odds=use['odds'] if use else E['offers'][0]['odds'],
                      model=use['g'] if use else None)
            props.append(E2)
            if status == 'paper' and not G['started'] and E['key'] not in have:
                have.add(E['key'])
                log.append(dict(key=E['key'], date=str(today), start=G['start'], game=f"{G['away']} @ {G['home']}", away=G['away'], home=G['home'],
                                player=E['player'], team=E['team'], stat=E['stat'], side=E['side'], line=use['line'], odds=use['odds'],
                                experts='; '.join(x['name'] for x in E['experts']), proj=use['g']['proj'], p=use['g']['p'], ev=use['g']['ev'],
                                logged=now.astimezone(ET).strftime('%b %-d %-I:%M %p'), actual='', result='', units=''))
        order = {'paper': 0, 'over limit': 1, 'model disagrees': 2, 'no model': 3}
        props.sort(key=lambda x: (order[x['status']], -(x['model'] or {}).get('ev', -9)))
        board.append(dict(game=f"{G['away']} @ {G['home']}", away=G['away'], home=G['home'], start=G['start'], tip_et=G['tip_et'],
                          started=G['started'], props=props, other_picks=G['other']))
    # 5. grade paper plays
    inv = {v: k for k, v in NM.NAME.items()}
    for r in log:
        if r['result']: continue
        d = datetime.fromisoformat(r['date']).date()
        if (d, r['team']) not in team_days: continue   # box score not posted yet
        b = played.get((d, r['player']))
        if not b: r.update(actual='DNP', result='Void', units='0'); continue
        a = sum(b[s] for s in inv[r['stat']]); line, odds = float(r['line']), float(r['odds'])
        res = 'Push' if a == line else ('Win' if (a > line) == (r['side'] == 'Over') else 'Loss')
        r.update(actual=f'{a:g}', result=res, units=f'{to_win(res, odds):.2f}')
    for r in log:   # older plays follow the same sizing
        if r['result'] in ('Win', 'Loss', 'Push'): r['units'] = f"{to_win(r['result'], float(r['odds'])):.2f}"
    with open(logf, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=LOGC); w.writeheader()
        for r in log: w.writerow({k: r.get(k, '') for k in LOGC})
    # 6. summary
    gd = [r for r in log if r['result'] in ('Win', 'Loss', 'Push')]
    def rs(xs):
        u = sum(float(x['units']) for x in xs); risk = sum(1 / pay(float(x['odds'])) for x in xs)
        return dict(w=sum(x['result'] == 'Win' for x in xs), l=sum(x['result'] == 'Loss' for x in xs), p=sum(x['result'] == 'Push' for x in xs),
                    units=round(u, 2), roi=round(100 * u / risk, 1) if xs else None, n=len(xs))
    months = sorted({x['date'][:7] for x in gd})
    stamp = now.astimezone(ET).strftime('%a %b %-d, %-I:%M %p ET')
    summary = dict(updated=stamp, record=rs(gd), by_month={m: rs([x for x in gd if x['date'][:7] == m]) for m in months},
                   by_stat={s: rs([x for x in gd if x['stat'] == s]) for s in sorted({x['stat'] for x in gd})},
                   open=sum(not r['result'] for r in log), voids=sum(r['result'] == 'Void' for r in log),
                   analysts=sorted([dict(name=v['name'], w=v['w'], l=v['l'], p=v['p'], units=round(v['u'], 1)) for u, v in rec.items() if u in ok],
                                   key=lambda x: -x['units']),
                   analysts_rule=f'Up in units on {MIN}+ graded NBA prop picks (Action Network, 2023-24 on, 1 unit risked at the posted price).')
    json.dump(dict(updated=stamp, date=str(today), games=board), open(os.path.join(OUT, 'board.json'), 'w'), indent=0)
    json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), indent=0)
    print(f"{stamp}: history {len(hist)} picks, {len(ok)} profitable analysts, {sum(len(g['props']) for g in board)} props on today's board, "
          f"{sum(p['status'] == 'paper' for g in board for p in g['props'])} paper plays; record {summary['record']}")


if __name__ == '__main__':
    main(*sys.argv[1:4])
