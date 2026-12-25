#!/usr/bin/env python3
"""NBA props PAPER board, version 2 (Aidan, Dec 25 2026: "Combine all into the same paper test new and improved"). PAPER ONLY: no bets, no alerts.

One rule, one record. PAPER PLAY = the pick comes from a profitable Action Network analyst (up in units on 50+ graded NBA props) or any
SportsLine analyst + model v2 EV above 10% at a price open right now at one of his books + -150 or better + not PRA. SportsLine analysts have no
record filter because it didn't help in the backtest; each play keeps its source, so the page shows the two apart as well.

Each run (.github/workflows/nba-props-paper.yml, about every 10 minutes):
  1. Action Network's public NBA picks feed (last 3 days and today) -> pick history (picks.csv.gz, nba-props-data branch) and analyst records.
  2. SportsLine's pending NBA props from Aidan's private sheet (league "nbaprops", filled by his "SportsLine picks for Line Shop" pulls) when SL_URL / SL_KEY
     are set. Only analyst, player, line and price are used; write-ups are never read or published.
  3. Live prices for each picked prop at his books (Action Network's market feed). The play is logged once, at the best EV open at that moment
     within 1 of the analyst's line, never at the analyst's old price. No price at his books, or the feed is down = not logged (tried again next run).
  4. Until tip, each open play's last line and price at his books are saved (close_line / close_odds), so the page can show line movement (CLV).
  5. Finished plays are graded from box scores (hoopR / ESPN). DNP = void. Sized to win 1 unit.
Plays from the first version (Dec 20-25 2026, column rule = v1) stay in paper.csv as a separate record and are still graded.
Outputs (main): nba-data/props/board.json, paper.csv, summary.json, read by nba-props.html. No dollar amounts anywhere.

usage: python3 tools/nba_props_paper.py HISTORY.csv.gz player_box_CUR.parquet player_box_PREV.parquet"""
import csv, gzip, json, os, re, statistics, sys, time, urllib.parse, urllib.request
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
        'actual', 'result', 'units', 'rule', 'src', 'book', 'post_line', 'post_odds', 'mins_after_post', 'close_line', 'close_odds']
MIN, LIMIT, EVMIN, OUTST = 50, -150, 0.10, ('PRA',)
BOOKS = {69: 'FanDuel', 75: 'BetMGM', 49: 'Caesars', 2988: 'Fanatics', 4620: 'theScore Bet'}   # his books on Action Network's feed
MK = 'https://api.actionnetwork.com/web/v2/scoreboard/nba/markets?customPickTypes={t}&date={d}&bookIds=' + ','.join(map(str, BOOKS))
ANT = {'Points': 'core_bet_type_27_points', 'Rebounds': 'core_bet_type_23_rebounds', 'Assists': 'core_bet_type_26_assists', 'Threes': 'core_bet_type_21_3fgm',
       'Pts+Reb': 'core_bet_type_86_points_rebounds', 'Pts+Ast': 'core_bet_type_87_points_assists', 'Reb+Ast': 'core_bet_type_88_rebounds_assists',
       'Steals': 'core_bet_type_24_steals', 'Blocks': 'core_bet_type_25_blocks', 'Stl+Blk': 'core_bet_type_89_steals_blocks'}
SLM = {'TOTAL_POINTS': ('pts',), 'TOTAL_REBOUNDS': ('reb',), 'TOTAL_ASSISTS': ('ast',), 'TOTAL_3POINTS_FIELD_GOAL': ('fg3',), 'TOTAL_STEALS': ('stl',),
       'TOTAL_BLOCKS': ('blk',), 'TOTAL_TURNOVERS': ('tov',), 'TOTAL_POINTS_REBOUNDS': ('pts', 'reb'), 'TOTAL_POINTS_ASSISTS': ('pts', 'ast'),
       'TOTAL_REBOUNDS_ASSISTS': ('reb', 'ast'), 'TOTAL_POINTS_ASSISTS_REBOUNDS': ('pts', 'reb', 'ast'), 'TOTAL_BLOCKS_STEALS': ('stl', 'blk')}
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


def imp(o): return 1 / (1 + pay(o))


class Prices:
    """Main lines open now at his books, per prop type; ok[stat] is False when the feed couldn't be read."""
    def __init__(self, today): self.d, self.m, self.names, self.ids = today.strftime('%Y%m%d'), {}, {}, {}

    def load(self, stat):
        if stat in self.m: return
        if stat not in ANT: self.m[stat] = []; return   # his books don't list it on this feed
        j = get(MK.format(t=ANT[stat], d=self.d))
        if not isinstance(j, dict) or 'markets' not in j: self.m[stat] = None; return
        out = []
        for bk, x in (j.get('markets') or {}).items():
            if int(bk) not in BOOKS: continue
            for o in (x.get('event') or {}).get(ANT[stat]) or []:
                if not o.get('is_live') and not o.get('is_alt_market') and o.get('odds') and o.get('value') is not None: out.append(dict(o, book=BOOKS[int(bk)]))
        self.m[stat] = out
        for pl in j.get('players') or []: self.names[pl['id']] = pl.get('full_name')

    def offers(self, gid, player, stat, side):
        self.load(stat)
        if self.m[stat] is None: return None
        G = [o for o in self.m[stat] if o.get('event_id') == gid and str(o.get('side')).lower() == side.lower()]
        for key in (NM.norm, NM.short_key):   # exact name first, then first letter + last name ('Nic' / 'Nicolas'), if only one player fits
            hit = [o for o in G if key(self.names.get(o.get('player_id')) or '') == key(player)]
            if hit and len({o['player_id'] for o in hit}) == 1: return [dict(book=o['book'], line=float(o['value']), odds=float(o['odds'])) for o in hit]
        return []


def sl_time(t):
    try: return datetime.strptime(re.sub(r'\s*ET$', '', str(t)).strip().upper(), '%b %d %Y, %I:%M %p').replace(tzinfo=ET)
    except ValueError: return None


def sl_picks():
    """([{expert, player, stat, side, line, odds, tip, away, home, made}], status) from the private sheet; no write-ups kept."""
    u, k = os.environ.get('SL_URL', '').strip(), os.environ.get('SL_KEY', '').strip()
    if not u or not k: return [], 'not connected'
    j = get(u + ('&' if '?' in u else '?') + 'action=sl&key=' + urllib.parse.quote(k))
    if not isinstance(j, dict) or not j.get('ok'): return [], 'could not be read'
    rows = [p for p in j.get('picks') or [] if p.get('league') == 'nbaprops']
    out, pulled = [], ''
    for p in rows:
        pulled = max(pulled, str(p.get('pulled_at') or ''))
        m = re.match(r"^'?(.+?) (Over|Under) ([\d.]+)\b.*?([+-]\d{3,})$", str(p.get('pick') or '').strip())
        if m and SLM.get(p.get('market')):
            out.append(dict(expert=p.get('expert') or 'SportsLine', player=m.group(1), stat=SLM[p['market']], side=m.group(2), line=float(m.group(3)),
                            odds=float(m.group(4)), tip=sl_time(p.get('game_time')), away=p.get('away_nick'), home=p.get('home_nick'), made=sl_time(p.get('made'))))
    t = ts(pulled) if pulled else None
    return out, ('last pull ' + t.astimezone(ET).strftime('%b %-d, %-I:%M %p ET')) if t else 'connected, nothing pulled yet'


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
            rows.append(dict(d=pd.Timestamp(r.game_date).date(), name=r.athlete_display_name, team=r.team_display_name, opp=r.opponent_team_display_name, home=r.home_away == 'home',
                             min=mn, pts=g(r.points), reb=g(r.rebounds), ast=g(r.assists), fg3=g(r.three_point_field_goals_made),
                             stl=g(r.steals), blk=g(r.blocks), tov=g(r.turnovers)))
    M = NM.Model(rows)
    played = {(r['d'], r['name']): r for r in rows}
    team_days = {(r['d'], r['team']) for r in rows}
    # 4. today's board: every pick on a prop, both sources, in one list
    logf = os.path.join(OUT, 'paper.csv')
    log = list(csv.DictReader(open(logf))) if os.path.exists(logf) else []
    for r in log:
        if not r.get('rule'): r.update(rule='v1', src='Action Network')
    have = {r['key'] for r in log if r['rule'] == 'v2'}
    px, games = Prices(today), {}
    slrec = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nba_sl_records.json')))['experts']

    def add(G, label, name, stat, side, x):
        st = NM.NAME.get(stat, x.pop('raw', None) or 'Other'); x.pop('raw', None)
        key = f"{today}|{G['id']}|{label}|{st}|{side}"
        E = G['props'].setdefault(key, dict(key=key, player=label, name=name, team=M.team_of.get(name, '') if name else '', stat=st, tup=stat, side=side, experts=[]))
        if not any(e['name'] == x['name'] and e['src'] == x['src'] and e['line'] == x['line'] for e in E['experts']): E['experts'].append(x)

    tb = boards.get(today) or {}
    for g in tb.get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}
        nm = lambda i: NM.TEAM.get((T.get(i) or {}).get('full_name'), (T.get(i) or {}).get('full_name'))
        away, home, start = nm(g.get('away_team_id')), nm(g.get('home_team_id')), ts(g.get('start_time'))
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
                if stat and NM.NAME.get(stat) in ANT and p.get('player_id') not in px.names: px.load(NM.NAME[stat])
                name = M.find(p.get('play'), {away, home}, today, px.names.get(p.get('player_id'))) if stat else None
                v = rec[user]
                add(G, name or str(p.get('play') or '').split(' ')[0], name, stat, side,
                    dict(name=v['name'], src='Action Network', rec=f"{v['w']}-{v['l']}-{v['p']}", units=round(v['u'], 1), line=line, odds=odds,
                         posted=mk.astimezone(ET).strftime('%-I:%M %p') if mk else '', at=mk.isoformat() if mk else '', raw=p.get('custom_pick_name')))
    sls, sl_status = sl_picks(); sl_n = 0
    for p in sls:   # the player's own team picks the game (SportsLine shows team abbreviations only)
        if p['tip'] and p['tip'].date() != today: continue
        hit = [(G, n) for G in games.values() for n in [M.find('', {G['away'], G['home']}, today, p['player'])] if n]
        if len(hit) != 1: print('SportsLine pick not matched:', p['player'], p['away'], '@', p['home']); continue
        G, name = hit[0]; sl_n += 1
        v = slrec.get(p['expert'].lower())
        add(G, name, name, p['stat'], p['side'],
            dict(name=p['expert'], src='SportsLine', rec=f"{v['w']}-{v['l']}-{v['p']}" if v else 'no record', units=v['u'] if v else None, line=p['line'], odds=p['odds'],
                 posted=p['made'].strftime('%-I:%M %p') if p['made'] else '', at=p['made'].isoformat() if p['made'] else ''))
    # SportsLine's pull only holds upcoming games, so once a game starts keep the picks the last board showed for it
    try: prev = json.load(open(os.path.join(OUT, 'board.json')))
    except (OSError, ValueError): prev = {}
    tup = {v: k for k, v in NM.NAME.items()}
    for g in prev.get('games') or [] if prev.get('date') == str(today) else []:
        G = next((x for x in games.values() if x['started'] and (x['away'], x['home']) == (g['away'], g['home'])), None)
        for q in g['props'] if G else []:
            for x in q['experts']:
                if x.get('src') == 'SportsLine' and tup.get(q['stat']): add(G, q['player'], q['player'], tup[q['stat']], q['side'], dict(x, at=''))
    WHY = {'no model': 'No model for this prop (too few games, player not matched, or a market the model doesn\u2019t cover).',
           'left out': 'PRA props are left out: they lost in the backtest.', 'no price': 'Not open within 1 of the analyst\u2019s line, at -150 or better, at your books right now.',
           'price feed down': 'Live prices couldn\u2019t be read this run. Tried again next run.', 'model disagrees': 'The model\u2019s EV is 10% or less at the best price open now.',
           'paper': '', 'closed': 'Game has started.'}
    board = []
    for G in sorted(games.values(), key=lambda g: g['start'] or ''):
        props = []
        for E in G['props'].values():
            X = E['experts']; ref = max(X, key=lambda x: x['at']); use = None
            opp = G['home'] if E['team'] == G['away'] else G['away']
            gr = lambda line, odds: M.grade(E['name'], today, E['tup'], line, E['side'], odds, opp, E['team'] == G['home']) if E['name'] and E['tup'] and E['side'] in ('Over', 'Under') else None
            post = gr(ref['line'], ref['odds'])
            if not post: status = 'no model'
            elif E['stat'] in OUTST: status = 'left out'
            elif G['started']: status = 'closed'
            else:
                of = px.offers(G['id'], E['player'], E['stat'], E['side'])
                if of is None: status = 'price feed down'
                else:
                    if of:   # an analyst may post a ladder of lines: use his pick closest to the line at the books
                        mid = statistics.median([o['line'] for o in of]); ref = min(X, key=lambda x: (abs(x['line'] - mid), x['at'])); post = gr(ref['line'], ref['odds'])
                    of = [dict(o, g=gr(o['line'], o['odds'])) for o in of if o['odds'] >= LIMIT and abs(o['line'] - ref['line']) <= 1]
                    use = max(of, key=lambda o: o['g']['ev']) if of else None
                    status = 'no price' if not use else 'paper' if use['g']['ev'] > EVMIN else 'model disagrees'
            srcs = [z for z in ('Action Network', 'SportsLine') if any(x['src'] == z for x in X)]
            key = E['key']
            if status == 'paper' and key not in have:
                have.add(key); at = ts(ref['at'])
                log.append(dict(key=key, date=str(today), start=G['start'], game=f"{G['away']} @ {G['home']}", away=G['away'], home=G['home'],
                                player=E['player'], team=E['team'], stat=E['stat'], side=E['side'], line=use['line'], odds=use['odds'],
                                experts='; '.join(x['name'] for x in X), proj=use['g']['proj'], p=use['g']['p'], ev=use['g']['ev'],
                                logged=now.astimezone(ET).strftime('%b %-d %-I:%M %p'), actual='', result='', units='', rule='v2', src=' + '.join(srcs),
                                book=use['book'], post_line=ref['line'], post_odds=ref['odds'], mins_after_post=round((now - at).total_seconds() / 60) if at else '',
                                close_line='', close_odds=''))
            props.append(dict(key=key, player=E['player'], team=E['team'], stat=E['stat'], side=E['side'], n_experts=len(X), status=status, why=WHY[status],
                              experts=[{k: v for k, v in x.items() if k != 'at'} for x in X], line=use['line'] if use else ref['line'],
                              odds=use['odds'] if use else ref['odds'], book=use['book'] if use else '', model=use['g'] if use else post))
        lg = {r['key']: r for r in log if r['rule'] == 'v2'}
        for q in props:   # once logged, a play stays a play at the price it was logged at
            r = lg.get(q.pop('key'))
            if r: q.update(status='paper', why='', line=float(r['line']), odds=float(r['odds']), book=r['book'], logged=r['logged'], src=r['src'],
                           model=dict(q['model'] or {}, proj=float(r['proj']), p=float(r['p']), ev=float(r['ev'])))
        order = {'paper': 0, 'model disagrees': 1, 'no price': 2, 'price feed down': 3, 'closed': 4, 'left out': 5, 'no model': 6}
        props.sort(key=lambda x: (order[x['status']], -(x['model'] or {}).get('ev', -9)))
        board.append(dict(game=f"{G['away']} @ {G['home']}", away=G['away'], home=G['home'], start=G['start'], tip_et=G['tip_et'],
                          started=G['started'], props=props, other_picks=G['other']))
    # last line and price before tip at his books, for line movement
    gid = {(G['away'], G['home']): G['id'] for G in games.values()}
    for r in log:
        if r['rule'] != 'v2' or r['result'] or r['date'] != str(today) or ts(r['start']) <= now: continue
        of = px.offers(gid.get((r['away'], r['home'])), r['player'], r['stat'], r['side'])
        if not of: continue
        ln = statistics.median_low([o['line'] for o in of]); same = [o['odds'] for o in of if o['line'] == ln]
        r.update(close_line=ln, close_odds=max(same, key=pay))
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
    allg = [r for r in log if r['result'] in ('Win', 'Loss', 'Push')]
    gd, old = [r for r in allg if r['rule'] == 'v2'], [r for r in allg if r['rule'] == 'v1']
    new = [r for r in log if r['rule'] == 'v2']
    def rs(xs):
        u = sum(float(x['units']) for x in xs); risk = sum(1 / pay(float(x['odds'])) for x in xs)
        return dict(w=sum(x['result'] == 'Win' for x in xs), l=sum(x['result'] == 'Loss' for x in xs), p=sum(x['result'] == 'Push' for x in xs),
                    units=round(u, 2), roi=round(100 * u / risk, 1) if xs else None, n=len(xs))
    months = sorted({x['date'][:7] for x in gd})
    stamp = now.astimezone(ET).strftime('%a %b %-d, %-I:%M %p ET')
    summary = dict(updated=stamp, record=rs(gd), by_month={m: rs([x for x in gd if x['date'][:7] == m]) for m in months},
                   by_stat={s: rs([x for x in gd if x['stat'] == s]) for s in sorted({x['stat'] for x in gd})},
                   by_src={z: rs([x for x in gd if x['src'] == z]) for z in sorted({x['src'] for x in gd})},
                   v1=dict(rs(old), open=sum(not r['result'] for r in log if r['rule'] == 'v1')), sportsline=sl_status, sl_today=sl_n,
                   open=sum(not r['result'] for r in new), voids=sum(r['result'] == 'Void' for r in new),
                   analysts=sorted([dict(name=v['name'], w=v['w'], l=v['l'], p=v['p'], units=round(v['u'], 1)) for u, v in rec.items() if u in ok],
                                   key=lambda x: -x['units']),
                   analysts_rule=f'Up in units on {MIN}+ graded NBA prop picks (Action Network, 2023-24 on, 1 unit risked at the posted price).',
                   sl_analysts=[dict(name=v['name'], w=v['w'], l=v['l'], p=v['p'], units=v['u']) for v in sorted(slrec.values(), key=lambda v: -v['u']) if v['w'] + v['l'] >= MIN])
    json.dump(dict(updated=stamp, date=str(today), games=board), open(os.path.join(OUT, 'board.json'), 'w'), indent=0)
    json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), indent=0)
    print(f"{stamp}: history {len(hist)} picks, {len(ok)} profitable analysts, {sum(len(g['props']) for g in board)} props on today's board, "
          f"{sum(p['status'] == 'paper' for g in board for p in g['props'])} paper plays; record {summary['record']}; SportsLine: {sl_status}, {sl_n} matched")


if __name__ == '__main__':
    main(*sys.argv[1:4])
