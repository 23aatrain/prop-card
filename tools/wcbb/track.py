"""WCBB totals paper tracker (Aidan, Dec 17 2026). PAPER ONLY: no bets, no alerts.

The men's totals model v2 refit on women's games (coef.json) predicts how far DraftKings' OPENING total (ESPN's free odds feed) is off.
Pick = 2+ points off the opener, day 30 of the season on, both teams 8+ games in, and the model already has both teams' latest game.
Blind backtest (each season predicted from earlier ones only, 2024-25 to Dec 16 2026): 506-344 (59.5%) at the opener, 489-361 (57.5%) a
point worse, 486-364 (57.2%) at the close.

Every pick is logged once at the opener. Graded three ways: at the first number at one of his books within a point of the opener, seen after
the pick was logged ('got'; no grade if there never was one), at the opener, and at the close. 1 unit each.
usage: python3 tools/wcbb/track.py run <paper.json> wcbb-data/model.json  |  --test"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
EDGE, SLIP, MAXP = 2.0, 1.0, -120
C = json.load(open(os.path.join(HERE, 'coef.json')))
NAMES = json.load(open(os.path.join(HERE, 'an_names.json')))     # Action Network's team name -> ESPN team id, from 18,600 games matched on date and score
L = 'womens-college-basketball'
OD = f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/{L}/events/{{0}}/competitions/{{0}}/odds'
SUM = f'https://site.api.espn.com/apis/site/v2/sports/basketball/{L}/scoreboard?dates={{}}&groups=50&limit=400'
MINE = ('FanDuel', 'BetMGM', 'Caesars', 'Fanatics', 'Novig')
P = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))


def predict(v2, opn):
    """points the final total should land over (+) or under (-) the opener"""
    x = dict(v2, diff=v2['raw_total'] - opn, open=opn); p = C['intercept']
    for f, c, mu, sd, md in zip(C['features'], C['coef'], C['mu'], C['sd'], C['median']): p += c * ((x[f] if x.get(f) is not None else md) - mu) / sd
    return p


def num(x):
    try: return float(str(x).replace('+', ''))
    except Exception: return None


def am(d, *p):
    for k in p: d = (d or {}).get(k) if isinstance(d, dict) else None
    return num(d.get('american') if isinstance(d, dict) else d)


def espn_total(j):
    it = [i for i in (j or {}).get('items') or [] if 'live' not in ((i.get('provider') or {}).get('name') or '').lower()]
    if not it: return None
    o = next((i for i in it if (i.get('provider') or {}).get('name') == 'DraftKings'), it[0])
    return dict(open=am(o, 'open', 'total'), close=am(o, 'close', 'total'), now=num(o.get('overUnder')), bk=(o.get('provider') or {}).get('name', ''))


def payout(od): return od / 100 if od > 0 else 100 / -od
def cost(od): return 1 / (1 + payout(od))
def units(r, od): return 1.0 if r == 'W' else -round(1 / payout(od), 3) if r == 'L' else 0.0     # sized to win 1 unit (Aidan, Dec 22 2026)


def best(offers, side, opn, pred):
    """his best playable number: within SLIP of the opener, MAXP or cheaper; a better number beats a better price at about 3% a point"""
    s = 1 if side == 'over' else -1
    X = [o for o in offers or [] if o['sd'] == side and s * (o['l'] - opn) <= SLIP and cost(o['od']) <= cost(MAXP) + 1e-9]
    return min(X, key=lambda o: s * o['l'] * .03 + cost(o['od'])) if X else None


def grade(p, line, final): d = (final - line) * (1 if p['s'] == 'over' else -1); return 'W' if d > 0 else 'L' if d < 0 else 'P'


def step(S, D, now, lines, offers, finals):
    """one pass. lines: {id: espn_total}, offers: {id: [{'bk','sd','l','od'}]}, finals: {id: total points}"""
    K = S.setdefault('picks', {}); up = {g['id']: g for g in D.get('games') or []}; n = dict(ready=0, lined=0, wait=0)
    for i, g in up.items():
        if P(g['t']) <= now or not g['ok']: continue
        o = lines.get(i); n['ready'] += 1
        if not o or o['open'] is None: continue
        n['lined'] += 1
        if i in K: continue
        if not g['fresh']: n['wait'] += 1; continue
        e = predict(g['v2'], o['open'])
        if abs(e) < EDGE: continue
        K[i] = dict(id=i, t=g['t'], h=g['h'], a=g['a'], hn=g['hn'], an=g['an'], neu=g['neu'], s='over' if e > 0 else 'under', op=o['open'], m=round(o['open'] + e, 1), e=round(abs(e), 1), at=now.isoformat(timespec='seconds'), seen=o['now'])
    for i, p in K.items():
        if 'r_op' in p: continue
        if P(p['t']) > now:
            if i in up: p['t'] = up[i]['t']
            o = lines.get(i)
            if o and o['now'] is not None: p['last'] = o['now']
            b = best(offers.get(i), p['s'], p['op'], p['m']); p['now'] = b
            if b and 'got' not in p: p['got'] = b
        elif i in finals:
            o = lines.get(i) or {}; c = o.get('close') if o.get('close') is not None else p.get('last')
            p['fin'] = finals[i]; p['r_op'] = grade(p, p['op'], finals[i]); p.pop('now', None)
            if c is not None: p['cl'] = c; p['r_cl'] = grade(p, c, finals[i]); p['clv'] = round((c - p['op']) * (1 if p['s'] == 'over' else -1), 1)
            if p.get('got'): p['r'] = grade(p, p['got']['l'], finals[i]); p['u'] = units(p['r'], p['got']['od'])
        elif now - P(p['t']) > timedelta(days=4): p['r_op'] = 'V'          # never finished: void
    for p in K.values():
        if p.get('r') and p.get('got'): p['u'] = units(p['r'], p['got']['od'])       # older picks follow the same sizing
    def rec(k, u):
        X = [p for p in K.values() if p.get(k) in ('W', 'L', 'P')]; w, l = sum(p[k] == 'W' for p in X), sum(p[k] == 'L' for p in X)
        return dict(w=w, l=l, p=len(X) - w - l, u=round(sum(p['u'] for p in X) if u else w - 1.1 * l, 2))
    v = [p['clv'] for p in K.values() if 'clv' in p]
    S.update(updated=now.isoformat(timespec='seconds'), model=D.get('built'), n=n, rec=dict(got=rec('r', True), op=rec('r_op', False), cl=rec('r_cl', False), clv=round(sum(v) / len(v), 2) if v else None))
    return S


def load_offers(D, now, err):
    """prices at his books: Action Network (FanDuel, BetMGM, Caesars, Fanatics) and Novig, through the Arb Finder's readers"""
    import arb_scan as A
    A.LEAGUES['ncaaw'] = ('NCAAWB', ''); A.LABEL['ncaaw'] = 'WCBB'; A.DAYS = 4
    G, e = A.load_an('ncaaw', now); err += e
    if not G: err.append('sportsbook prices'); return {}
    for code in ('NCAAWB', 'NCAAW', 'WNCAAB', 'NCAAWBB'):
        A.LEAGUES['ncaaw'] = (code, '')
        try: ev = A.novig_list('ncaaw')
        except Exception: ev = []
        if ev:
            ids = A.match_novig(G, ev); print('novig league', code, len(ev), 'events,', len(ids), 'matched')
            for gid, n in ids.items():
                try: G[gid]['offers'] += A.novig_offers(G[gid], A.novig_book(n))
                except Exception as x: print('novig', gid, x)
            break
    else: print('no Novig WCBB list found')
    out = {}
    for g in D.get('games') or []:
        if P(g['t']) <= now: continue
        for q in G.values():
            if abs((q['st'] - P(g['t'])).total_seconds()) > 6 * 3600: continue
            if {NAMES.get(q['ta'].get('location')), NAMES.get(q['tb'].get('location'))} == {g['h'], g['a']}:
                out[g['id']] = [dict(bk=o['bk'], sd='over' if o['sd'] == 'a' else 'under', l=o['ln'], od=o['am'] if 'am' in o else round(100 * (1 - o['c']) / o['c']) if o['c'] < .5 else round(-100 * o['c'] / (1 - o['c']))) for o in q['offers'] if o['mk'] == 'tot' and o['bk'] in MINE]
                break
    print('books:', len(G), 'games on the board,', len(out), 'matched,', sum(bool(v) for v in out.values()), 'with totals')
    if len(G) >= 10 and len(out) < .5 * min(len(G), sum(P(g['t']) > now for g in D['games'])): err.append('some sportsbook prices')
    return out


def run(path, model):
    from arb_scan import get
    S, D, now, err = json.load(open(path)), json.load(open(model)), datetime.now(timezone.utc), []
    K = S.get('picks') or {}; pend = [p for p in K.values() if 'r_op' not in p]
    ids = {g['id'] for g in D['games'] if P(g['t']) > now and g['ok']} | {p['id'] for p in pend}
    def one(i):
        try: return i, espn_total(get(OD.format(i)))
        except Exception as e: return i, None if getattr(e, 'code', 0) in (400, 404) else 'ERR'
    with ThreadPoolExecutor(12) as ex: R = dict(ex.map(one, sorted(ids)))
    if any(v == 'ERR' for v in R.values()): err.append('some opening lines')
    lines = {i: v for i, v in R.items() if v and v != 'ERR'}
    try: offers = load_offers(D, now, err)
    except Exception as e: print('offers failed', repr(e)); offers = {}; err.append('sportsbook prices')
    finals = {}
    for d in sorted({(P(p['t']) - timedelta(hours=5)).strftime('%Y%m%d') for p in pend if P(p['t']) <= now}):
        try:
            for e in get(SUM.format(d)).get('events') or []:
                t = e['status']['type']
                if t.get('completed') and str(t.get('name')).startswith('STATUS_FINAL'): finals[str(e['id'])] = sum(int(c['score']) for c in e['competitions'][0]['competitors'])
        except Exception as x: print('scores failed', d, x); err.append('scores')
    step(S, D, now, lines, offers, finals); S['err'] = sorted(set(err)); json.dump(S, open(path, 'w'), separators=(',', ':'))
    print('lines', len(lines), '| picks', len(S['picks']), '| open', sum('r_op' not in p for p in S['picks'].values()), '|', S['n'], S['rec'], S['err'])


def test():
    now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc); t = '2026-12-19T00:00Z'
    v = dict(zip(C['features'], C['median'])); v.pop('diff'); v.pop('open'); G = lambda i, raw, **k: dict(dict(id=i, t=t, h='1', a='2', hn='H', an='A', neu=False, ok=True, fresh=True, v2=dict(v, raw_total=raw)), **k)
    D = dict(built='x', games=[G('1', 150), G('2', 120), G('3', 131), G('4', 150, fresh=False), G('5', 150, ok=False), G('6', 150)])
    ln = lambda op, nw, cl=None: dict(open=op, now=nw, close=cl, bk='DraftKings'); lines = {i: ln(130., 130.) for i in '12345'}
    of = lambda l, od, bk='FanDuel': [dict(bk=bk, sd=s, l=l, od=od) for s in ('over', 'under')]
    S = step({}, D, now, lines, {'1': of(131.5, -110), '2': of(131.5, -110) + of(130.5, -105, 'BetMGM') + of(133., -140)}, {}); K = S['picks']
    assert set(K) == {'1', '2'} and K['1']['s'] == 'over' and K['2']['s'] == 'under', K
    assert 'got' not in K['1'] and K['2']['got']['l'] == 131.5 and S['n'] == dict(ready=5, lined=4, wait=1), (K, S['n'])
    step(S, D, now + timedelta(hours=1), {'1': ln(130., 129.5)}, {'1': of(130.5, -112)}, {}); assert K['1']['got']['l'] == 130.5 and K['1']['last'] == 129.5
    step(S, D, now + timedelta(hours=2), {}, {'1': of(129., -110)}, {}); assert K['1']['got']['l'] == 130.5 and K['1']['now']['l'] == 129.      # first playable number stays
    step(S, D, now + timedelta(hours=16), {'1': ln(130., 133., 132.5), '2': ln(130., 128.)}, {}, {'1': 131, '2': 131})
    a, b = K['1'], K['2']; assert (a['r'], a['r_op'], a['r_cl'], a['clv']) == ('W', 'W', 'L', 2.5) and (b['r'], b['r_op'], b['cl'], b['clv']) == ('W', 'L', 130., 0.), (a, b)
    assert S['rec']['got']['w'] == 2 and S['rec']['op'] == dict(w=1, l=1, p=0, u=-.1), S['rec']
    n = len(K); step(S, D, now + timedelta(hours=17), lines, {}, {'1': 999}); assert len(K) == n and K['1']['fin'] == 131                        # never regraded, nothing logged after tip
    print('tracker self-check passed')


if __name__ == '__main__':
    test() if sys.argv[1] == '--test' else run(*sys.argv[2:4])
