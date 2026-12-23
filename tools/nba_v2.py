"""NBA full-game totals model v2 + NBA Injury watch: PAPER ONLY, no alerts (Aidan, Dec 16 2026: "Anything to add to our NBA full game
over/unders based on our V2 CBB model ... rest ... injuries ... GmSc for nba"; then yes to both as paper tests on Potential bets).

V2 (same idea as tools/totals/v2_coef.json for CBB): a ridge model predicts final total minus DraftKings' OPENING total from the tempo x
efficiency model's total and pace, pace mismatch, 3-point rate and shooting for and against, last-3-game 3-point luck, free-throw rate,
each team's last 3 and 5 games against the closing total, games played and day of season. Pick = EDGE+ points off the opener, December on,
both teams 8+ games. Walk-forward: 533-386 (58.0%) 2014-15 to 2021-22, 333-229 (59.3%) 2023-24 to Dec 15 2026, all at the opener.
Number 1 point worse: 57.0%; 2 worse: 54.3%; at the close: 54.6%. Rest and injuries were tested and left out: no improvement.

V2 ON THE SECOND HALF: the same pick (EDGE+ off the opener) on the pregame second-half line: 200-152 (56.8%, +6.1% at the posted odds)
2024-25 to Dec 15 2026, 178-140 (56.0%) in 2020-21 and 2021-22 on halftime lines. First halves: 177-173, not tracked. The last playable
number before tip counts, as in the backtest, at -115 or better; same signal as the full-game pick, so not a second opinion. Overtime counts.

INJURY WATCH: a team's "missing share" = Game Score per game (Hollinger, per minute x usual minutes) of regulars who sat out its LAST game,
over the same sum for all its regulars. Gap of 30%+ between the teams = the healthier team on the spread. Against the close: 340-263
(56.4%) 2011-12 to 2021-22, 216-165 (56.7%) since 2023-24. Using who really sat that night did worse (49.9% in the older seasons), so
the reason isn't understood.

  python3 tools/nba_v2.py build TB TB0 SCH PB HIST.csv OUT.json     daily, in nba-grades.yml: features and v2 intercept parts per game
  track(V, games, now)                                              called by tools/nba_halves.py on every pass: lines, picks, grades
  python3 tools/nba_v2.py --test
Openers: DraftKings from ESPN's odds feed, the same source as the backtest. Prices: the best one at Aidan's books (arb_scan.MINE: FanDuel,
BetMGM, Caesars, Fanatics, Novig, Kalshi; fees in), Dec 16 2026: "It doesn't have to be draftkings because we have access to other books".
Only profitable spots are tracked ("only track full game and half bets for situations that we've found profitable"): a v2 pick is logged
only while one of his books is within SLIP points of the opener; if none is, it waits, and is never logged if none gets there.
"""
import sys, os, json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ET = ZoneInfo('America/New_York')
ODDS = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{0}/competitions/{0}/odds'
EDGE, SLIP, GAP = 3.0, 1.0, 0.30
iso = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')
parse_t = lambda s: datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)


# ---------- features (daily job; needs pandas) ----------
def features(g, box, close, pl, prior, day, pairs):
    """Feature dicts for `pairs` [(home, away)] played on `day`, from games before it. g: nba_model.load_games; box: {(gid, team):
    (3PA, 3PM, FGA, FTA)}; close: {gid: closing total}; pl: {team: missing share after its last game before `day`}."""
    import numpy as np, pandas as pd, nba_model as M
    teams = sorted(set(g.home) & set(g.away)); ti = {t: i for i, t in enumerate(teams)}
    rat = M.solve(g, teams, pd.Timestamp(day).tz_localize('America/New_York'), prior)
    past = g[g.date < day]; d0 = g.date.min(); log = {t: [] for t in teams}
    for r in past.itertuples():
        for t, u in ((r.home, r.away), (r.away, r.home)):
            b, e = box.get((r.gid, t)), box.get((r.gid, u))
            if t in log and b and e and b[0] > 0: log[t].append((b + e[:2], r.hp + r.ap - close.get(r.gid, np.nan)))
    out = []
    for h, a in pairs:
        if h not in ti or a not in ti: continue
        _, tt, ps = M.predict(rat, ti, h, a); f = dict(p_tot=tt, p_poss=ps, pace_gap=abs(rat['Pace'][ti[h]] - rat['Pace'][ti[a]]), dn=(day - d0).days)
        s = {}
        for k, t in (('h', h), ('a', a)):
            L = log[t]; q = np.array([z[0] for z in L], float); x = s[k] = dict(gp=len(L))
            if not L: continue
            k3 = q[-3:]; x['tpr'] = q[:, 0].sum() / q[:, 2].sum(); x['ftr'] = q[:, 3].sum() / q[:, 2].sum(); x['tp'] = q[:, 1].sum() / q[:, 0].sum()
            x['otp'] = q[:, 5].sum() / q[:, 4].sum(); x['luck3'] = k3[:, 1].sum() / max(1, k3[:, 0].sum()) - x['tp']
            for n in (3, 5):
                v = [z[1] for z in L[-n:] if z[1] == z[1]]; x[f'res{n}'] = float(np.mean(v)) if v else None
        for c in ('tp', 'otp', 'tpr', 'ftr', 'res3', 'res5'):
            v = [s[k].get(c) for k in 'ha']; f[c + '_sum'] = None if None in v else v[0] + v[1]
        f.update(luck3_h=s['h'].get('luck3'), luck3_a=s['a'].get('luck3'), gp_min=min(s['h']['gp'], s['a']['gp']), sh=pl.get(h), sa=pl.get(a))
        out.append((h, a, {k: (None if v is None or v != v else round(float(v), 5)) for k, v in f.items()}))
    return out


def boxes(path):
    import pandas as pd
    tb = pd.read_parquet(path); tb = tb[tb.season_type == 2]; n = lambda c: pd.to_numeric(tb[c], errors='coerce').fillna(0)
    return {(int(i), t): (p, q, r, s) for i, t, p, q, r, s in zip(tb.game_id, tb.team_abbreviation, n('three_point_field_goals_attempted'),
            n('three_point_field_goals_made'), n('field_goals_attempted'), n('free_throws_attempted'))}


def missing_now(pb):
    """{team: (share of Game Score missing from its last game, [names])} after the latest game in the player box scores."""
    import nba_absences as A
    A.absences(A.load_players(pb), 0.2); out = {}
    for t, L in A.absences.regulars_now.items():
        v = lambda r: r[2] + .2 * r[1]; tot = sum(map(v, L))
        if tot > 20: out[t] = (sum(v(r) for r in L if not r[4]) / tot, [r[3] for r in sorted(L, key=v, reverse=True) if not r[4]])
    return out


def build(tb, tb0, sch, pb, hist, out):
    import pandas as pd, nba_model as M
    g = M.load_games(tb); g = g[g.stype == 2]; g0 = M.load_games(tb0); g0 = g0[g0.stype == 2]
    t0 = sorted(set(g0.home) & set(g0.away)); teams = sorted(set(g.home) & set(g.away))
    prior = M.season_prior(M.solve(g0, t0, pd.Timestamp(g0.date.max()).tz_localize('America/New_York') + pd.Timedelta(days=1)), t0, teams)
    h = pd.read_csv(hist); cl = h.tot_close.fillna(h.tot_now); close = {int(i): float(c) for i, c in zip(h.gid, cl) if c == c}
    miss = missing_now(pb); s = pd.read_parquet(sch); s = s[(s.season_type == 2)].copy(); s['dt'] = pd.to_datetime(s.date, utc=True); s['day'] = s.dt.dt.tz_convert('America/New_York').dt.date
    have = set(g.gid); now = pd.Timestamp.now(tz='UTC'); s['off'] = s.status_type_name.astype(str).str.contains('POSTPONED|CANCEL') if 'status_type_name' in s else False
    up = s[(s.dt > now) & (s.dt < now + pd.Timedelta(days=3)) & ~s.off]; pend = s[~s.id.astype(int).isin(have) & ~s.off]; rows = []
    for day, d in up.groupby('day'):
        F = {(x, y): f for x, y, f in features(g, boxes(tb), close, {t: v[0] for t, v in miss.items()}, prior, day, list(zip(d.home_abbreviation, d.away_abbreviation)))}
        for r in d.itertuples():
            f = F.get((r.home_abbreviation, r.away_abbreviation))
            if not f: continue
            # fresh = every earlier game of both teams is already in the numbers (the backtest always knew last night's games)
            w = pend[(pend.day < day) & (pend.home_abbreviation.isin([r.home_abbreviation, r.away_abbreviation]) | pend.away_abbreviation.isin([r.home_abbreviation, r.away_abbreviation]))]
            rows.append(dict(id=str(r.id), t=iso(r.dt), h=r.home_abbreviation, a=r.away_abbreviation, fresh=len(w) == 0, f=f, mh=miss.get(r.home_abbreviation, (0, []))[1], ma=miss.get(r.away_abbreviation, (0, []))[1]))
    nc = sum(int(i) in close for i in g.gid)
    json.dump(dict(built=iso(now), games=rows, closes=[nc, len(g)]), open(out, 'w'), separators=(',', ':'))
    print(f'NBA v2: {len(rows)} games ahead, {sum(r["fresh"] for r in rows)} ready; closing totals for {nc} of {len(g)} games')


# ---------- live part (no pandas) ----------
def predict(f, opn, C):
    x = dict(f, diff=f['p_tot'] - opn, line=opn)
    return C['b0'] + sum(b * ((x[k] if x.get(k) is not None else md) - mu) / sd for k, b, mu, sd, md in zip(C['features'], C['coef'], C['mu'], C['sd'], C['median']))


def num(x):
    try: return float(str(x).replace('+', ''))
    except Exception: return None


def line(j):
    it = (j or {}).get('items') or []
    if not it: return None
    it = next((i for i in it if (i.get('provider') or {}).get('name') == 'DraftKings'), it[0]); h, a = it.get('homeTeamOdds') or {}, it.get('awayTeamOdds') or {}
    def d(o, *p):
        for k in p: o = (o or {}).get(k) if isinstance(o, dict) else None
        return num(o.get('american') if isinstance(o, dict) else o)
    return dict(book=(it.get('provider') or {}).get('name'), op=d(it, 'open', 'total'), tot=num(it.get('overUnder')), ov=num(it.get('overOdds')), un=num(it.get('underOdds')),
                sp=num(it.get('spread')), sh=d(h, 'spreadOdds'), sa=d(a, 'spreadOdds'))


def fetch(ids):
    def one(i):
        try:
            with urllib.request.urlopen(urllib.request.Request(ODDS.format(i), headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as r: return i, line(json.load(r))
        except Exception: return i, None
    with ThreadPoolExecutor(6) as ex: return dict(ex.map(one, ids))


PP = dict(tot=.022, sp=.033)                  # win chance per point, to weigh half a point against a better price


def american(c):
    """Cost per 1 paid out -> American odds."""
    return int(round(-100 * c / (1 - c))) if c >= .5 else int(round(100 * (1 - c) / c))


def best(offers, mk, sd, want, limit=None):
    """Best offer for one side: want +1 = higher lines are better (unders, spreads), -1 = lower (overs). limit: worst line allowed."""
    X = [o for o in offers or [] if o['mk'] == mk and o['sd'] == sd and (limit is None or want * (o['ln'] - limit) >= 0) and .35 < o['c'] < .60]
    if not X: return None
    o = max(X, key=lambda o: want * o['ln'] * PP[mk] - o['c'])
    return dict(l=o['ln'], bk=o['bk'], od=american(o['c']))


def shop(now):
    """{(away, home, ET date): offers at his books} for NBA games, through the Arb Finder's readers and its bad-price checks."""
    import arb_scan as A, nba_halves as H
    G, _ = A.load_an('nba', now); bad = []
    try:
        ids = A.match_novig(G, A.novig_list('nba'))
        def one(i):
            try: return i, A.novig_offers(G[i], A.novig_book(ids[i]))
            except Exception as e: bad.append(e); return i, []
        with ThreadPoolExecutor(6) as ex:
            for i, o in ex.map(one, ids): G[i]['offers'] += o
    except Exception as e: bad.append(e)
    try:
        acc = {}
        for k in ('GAME', 'SPREAD', 'TOTAL'): A.kalshi_rows(A.kalshi_series('nba', k), k, acc)
        for g in G.values():
            m = A.match_kalshi(g, acc)
            if m: g['offers'] += A.kalshi_offers(g, acc[m])
    except Exception as e: bad.append(e)
    out = {}; code = lambda t: H.ALIAS.get(str(t.get('abbr')).upper(), str(t.get('abbr')).upper())
    for g in G.values():
        A.drop_outliers(g); out[(code(g['ta']), code(g['tb']), g['st'].astimezone(ET).date().isoformat())] = [o for o in g['offers'] if o['bk'] in A.MINE]
    if bad: print('some prices missing:', repr(bad[0])[:160])
    return out


def units(r, od=None):
    """Sized to win 1 unit (Aidan, Dec 22 2026): win +1, loss minus the risk."""
    o = od or -110
    return 1.0 if r == 'W' else 0.0 if r == 'P' else -round(100 / o if o > 0 else -o / 100, 3)


def res(d, od=None):
    r = 'P' if d == 0 else 'W' if d > 0 else 'L'
    return [r, units(r, od)]


def half_prices(days):
    import nba_halves as H
    return {k: v[1] for k, v in H.board(days).items()}


def track(V, games, now, data=None, C=None, odds=fetch, prices=shop, halves=half_prices):
    """Log paper picks and grade them. V: saved state; games: ESPN scoreboard rows (nba_halves.read_board)."""
    data = data or json.load(open(os.path.join(HERE, '..', 'nba-data', 'v2.json'))); C = C or json.load(open(os.path.join(HERE, 'nba_v2_coef.json')))
    T, W, B, K = V.setdefault('tot', {}), V.setdefault('inj', {}), V.setdefault('board', {}), V.setdefault('half', {})
    up = [g for g in data['games'] if now < parse_t(g['t']) < now + timedelta(hours=36)]
    started = {g['id'] for g in games if g['state'] != 'pre'}; off = {g['id'] for g in games if g['off']}
    if up and (not V.get('odds_at') or now - parse_t(V['odds_at']) >= timedelta(minutes=9)):
        O = odds([g['id'] for g in up if g['id'] not in started]); V['odds_at'] = iso(now); V['no_odds'] = sum(v is None for v in O.values())
        cand, hc = [], []
        for g in up:
            i, L, f = g['id'], O.get(g['id']), g['f']
            if not L or i in started: continue
            if i in T and L['tot']: T[i]['cl'] = L['tot']
            if i in W and L['sp'] is not None: W[i]['cl'] = L['sp'] if W[i]['side'] == 'h' else -L['sp']
            if L['op'] and f['gp_min'] >= 8 and parse_t(g['t']).astimezone(ET).month not in (10, 11):
                e = predict(f, L['op'], C); s = 1 if e > 0 else -1
                if g['fresh'] and (i in K or abs(e) >= EDGE): hc.append((g, dict(h=g['h'], a=g['a'], t=g['t'], s='over' if s > 0 else 'under', e=round(e, 1), op=L['op'], m=round(L['op'] + e, 1))))
                if i in T: cand.append((g, 'tot', 1 if T[i]['s'] == 'over' else -1, None))
                elif abs(e) >= EDGE: cand.append((g, 'tot', s, dict(h=g['h'], a=g['a'], t=g['t'], s='over' if s > 0 else 'under', op=L['op'], m=round(L['op'] + e, 1), e=round(e, 1), worst=L['op'] + s * SLIP, cl=L['tot'] or L['op'])))
            if f.get('sh') is not None and f.get('sa') is not None and f['gp_min'] >= 5:
                d = f['sa'] - f['sh']; hm = d > 0
                if i in W: cand.append((g, 'sp', 1 if W[i]['side'] == 'h' else -1, None))
                elif abs(d) >= GAP: cand.append((g, 'sp', 1 if hm else -1, dict(h=g['h'], a=g['a'], t=g['t'], side='h' if hm else 'a', gap=round(abs(d), 3), out=g['ma' if hm else 'mh'][:5], **({} if L['sp'] is None else dict(cl=L['sp'] if hm else -L['sp'])))))
        B.clear()
        if cand:
            P = prices(now)
            for g, k, s, new in cand:
                i = g['id']; of = P.get((g['a'], g['h'], parse_t(g['t']).astimezone(ET).date().isoformat()))
                if k == 'tot': X = T; w = (new or T[i])['worst']; q = best(of, 'tot', 'a' if s > 0 else 'b', -s); ok = best(of, 'tot', 'a' if s > 0 else 'b', -s, w)
                else: X = W; q = ok = best(of, 'sp', 'b' if s > 0 else 'a', 1)
                if new is None: X[i]['now'] = q
                elif g['fresh'] and ok: X[i] = dict(new, got=ok['l'], l=ok['l'], bk=ok['bk'], od=ok['od'], now=q, at=iso(now))
                else: B[f'{i}:{k}'] = dict(new, k=k, now=q, why='games' if not g['fresh'] else 'price')       # qualifies, not logged yet
        if hc:
            import nba_halves as H
            try: M = halves(sorted({parse_t(g['t']).astimezone(ET).date() for g, _ in hc})); V.pop('half_err', None)
            except Exception as e: M = {}; V['half_err'] = repr(e)[:120]
            for g, new in hc:
                x = K.setdefault(g['id'], new); q = H.best_half(M.get((g['a'], g['h'])), x['s'])
                if q: x['now'] = q
                if q and q['ok']: x.update(l=q['l'], od=q['od'], bk=q['bk'])
    fin = {g['id']: g['fs'] for g in games if g.get('fs')}; h2 = {g['id']: g['h2'] for g in games if g.get('h2') is not None}
    for i, x in list(K.items()):
        if i in started and 'l' not in x: del K[i]                                        # tipped with no playable number: not tracked
        elif i in h2 and 'r' not in x: x['fin'] = h2[i]; x['r'] = dict(got=res((x['fin'] - x['l']) * (1 if x['s'] == 'over' else -1), x['od']))
    for i, p in T.items():
        if i in fin and 'fin' not in p:
            x = sum(fin[i]); s = 1 if p['s'] == 'over' else -1; p['fin'] = x
            p['r'] = dict(op=res(s * (x - p['op'])), got=res(s * (x - p['got']), p.get('od')), cl=res(s * (x - p.get('cl', p['got']))))
    for i, p in W.items():
        if i in fin and 'fin' not in p:
            h, a = fin[i]; m = h - a if p['side'] == 'h' else a - h; p['fin'] = f'{a}-{h}'; p['r'] = dict(got=res(m + p['l'], p.get('od')), cl=res(m + p.get('cl', p['l'])))
    for X in (T, W, B, K):
        for i in [i for i in X if i.split(':')[0] in off or (X is B and parse_t(X[i]['t']) < now)]: del X[i]
    for p in (p for X in (T, W, K) for p in X.values() if 'r' in p):                          # older bets follow the same sizing
        for k, v in p['r'].items(): v[1] = units(v[0], p.get('od') if k == 'got' else None)
    tally = lambda X, k: (lambda r: dict(w=sum(x[0] == 'W' for x in r), l=sum(x[0] == 'L' for x in r), p=sum(x[0] == 'P' for x in r), u=round(sum(x[1] for x in r), 2)))([p['r'][k] for p in X.values() if 'r' in p])
    V['rec'] = dict(op=tally(T, 'op'), got=tally(T, 'got'), cl=tally(T, 'cl'), half=tally(K, 'got'), inj=tally(W, 'got'), injcl=tally(W, 'cl')); V['built'], V['closes'] = data['built'], data.get('closes')


def test():
    C = dict(features=['diff', 'line'], coef=[2.0, 0.0], mu=[0, 230], sd=[2.0, 10], median=[0, 230], b0=0.5)
    assert predict(dict(p_tot=234), 230, C) == 4.5 and res(1)[1] == 1 and res(-.5) == ['L', -1.1] and res(-1, 125)[1] == -.8 and res(0)[0] == 'P'
    now = datetime(2026, 12, 18, 15, tzinfo=timezone.utc); t = '2026-12-19T00:00:00Z'
    G = lambda i, fresh=True, p=234, gp=20, sh=.05, sa=.45: dict(id=i, t=t, h='BOS', a='NY', fresh=fresh, f=dict(p_tot=p, gp_min=gp, sh=sh, sa=sa), mh=[], ma=['X'])
    O = lambda ids: {i: dict(op=230.0, tot=231.5, ov=-105, un=-115, sp=-4.5, sh=-110, sa=-110) for i in ids}; pre = lambda i: dict(id=i, state='pre', off=False)
    off_ = lambda over, under: [dict(bk='FanDuel', mk='tot', sd='a', ln=over, c=.524), dict(bk='Novig', mk='tot', sd='a', ln=over, c=.51), dict(bk='BetMGM', mk='tot', sd='b', ln=under, c=.524),
                                dict(bk='Caesars', mk='sp', sd='b', ln=-4.5, c=.524), dict(bk='Fanatics', mk='sp', sd='b', ln=-4.0, c=.524), dict(bk='Novig', mk='sp', sd='a', ln=4.5, c=.505)]
    S = lambda over=231.0, under=231.5: (lambda now: {('NY', 'BOS', '2026-12-18'): off_(over, under)})
    import functools; global track; _t = track; hb = {'v': {}}; track = functools.partial(_t, halves=lambda d: hb['v'])
    V = {}; D = dict(built='x', games=[G('1'), G('2', fresh=False), G('3', p=230), G('4', gp=3), G('5', p=224, sh=.5, sa=.1)]); track(V, [pre(i) for i in '12345'], now, D, C, O, S())
    assert set(V['tot']) == {'1', '5'} and V['tot']['1']['s'] == 'over' and V['tot']['1']['bk'] == 'Novig' and V['tot']['1']['got'] == 231 and V['tot']['5']['worst'] == 229 and V['tot']['5']['bk'] == 'BetMGM'
    assert set(V['inj']) == {'1', '3', '5'} and V['inj']['1']['l'] == -4.0 and V['inj']['1']['bk'] == 'Fanatics' and V['inj']['5']['side'] == 'a' and V['inj']['5']['l'] == 4.5 and V['inj']['5']['od'] == -102
    assert set(V['board']) == {'2:tot', '2:sp'} and V['board']['2:tot']['why'] == 'games'
    V3 = {}; track(V3, [pre('1')], now, dict(built='x', games=[G('1', sa=.1)]), C, O, S(over=232.5)); assert not V3['tot'] and V3['board']['1:tot']['why'] == 'price'      # every book moved too far: not tracked
    track(V3, [pre('1')], now + timedelta(minutes=10), dict(built='x', games=[G('1', sa=.1)]), C, O, S(over=230.5)); assert V3['tot']['1']['got'] == 230.5 and not V3['board']
    n = json.dumps(V['tot']); track(V, [pre('1')], now + timedelta(minutes=3), D, C, lambda i: 1 / 0); assert json.dumps(V['tot']) == n          # lines at most every 9 minutes
    track(V, [dict(id='1', state='post', off=False, fs=(118, 113)), dict(id='3', state='pre', off=True)], now + timedelta(hours=12), D, C, O, S())
    r = V['tot']['1']['r']; assert r['op'][0] == 'W' and r['got'][0] == 'P' and r['cl'][0] == 'L' and V['inj']['1']['r']['got'][0] == 'W' and '3' not in V['inj'] and not V['board']
    V2 = {}; D2 = dict(built='x', games=[dict(G('9'), t='2026-11-19T00:00:00Z')]); track(V2, [], datetime(2026, 11, 18, 15, tzinfo=timezone.utc), D2, C, O, lambda now: {('NY', 'BOS', '2026-11-18'): off_(231, 231)}); assert not V2['tot'] and '9' in V2['inj']
    ln = lambda v, o: {('NY', 'BOS'): {'69': {'secondhalf': dict(total=[dict(side=s, value=v, odds=o, is_live=False) for s in ('over', 'under')])}}}
    V4 = {}; D4 = dict(built='x', games=[G('1'), G('2', fresh=False), G('3', p=230), G('5', p=224)]); hb['v'] = ln(113.5, -112); track(V4, [], now, D4, C, O, S(over=240)); assert set(V4['half']) == {'1', '5'} and V4['half']['1']['l'] == 113.5 and V4['half']['5']['s'] == 'under' and '1' not in V4['tot']
    hb['v'] = ln(114.5, -130); track(V4, [], now + timedelta(minutes=10), D4, C, O, S(over=240)); assert V4['half']['1']['l'] == 113.5 and V4['half']['1']['now']['l'] == 114.5
    track(V4, [dict(id='1', state='post', off=False, fs=(118, 113), h2=120)], now + timedelta(hours=12), D4, C, O, S()); assert V4['half']['1']['r']['got'][0] == 'W' and V4['rec']['half']['w'] == 1
    hb['v'] = {}; V5 = {}; track(V5, [], now, D4, C, O, S()); track(V5, [dict(id='1', state='in', off=False)], now + timedelta(hours=10), D4, C, O, S()); assert '1' not in V5['half']
    track = _t
    print('nba_v2: all checks passed')


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    if sys.argv[1] == '--test': test()
    elif sys.argv[1] == 'build': build(*sys.argv[2:8])
