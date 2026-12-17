"""Value Finder: top-down betting on paper (Dec 17 2026, Aidan: "see if we can add any of the advice").

Uses the prices tools/arb_scan.py has already read (no extra requests). For every price at one of his books:
  1. Devig: every OTHER source that quotes both sides of the same line is turned into a fair chance (power method, which takes more
     margin off longshots than an even split does).
  2. Fair price, two ways: the exchanges (Novig/Kalshi, tight markets only) and the middle of the sportsbooks. The LOWER one is used,
     so a bet has to look good against both. Needs an exchange and at least two sportsbooks besides the one being bet.
  3. Edge = fair chance / cost - 1, after Novig and Kalshi fees. Seen on two scans in a row (~3 minutes apart) = logged on paper.
  4. Closing line value: the fair chance (exchanges and books averaged) keeps updating until the game starts; the last one is the close.
One paper bet per game and market, at the price seen on the second scan. Percent only, never dollars. Places nothing.
"""
import re
from datetime import datetime, timedelta, timezone

EDGE_AT = 1.5        # % edge needed
EDGE_MAX = 8.0       # % : above this it's almost always an old or wrong price, so it's left out
FAIR_RANGE = (.2, .8)
EX_WIDTH = 1.05      # an exchange only counts when its two asks add to this or less
MIN_BOOKS = 2
CLOSE_WITHIN = timedelta(minutes=20)   # the last reading has to be this near the start to count as the close
KEEP = 5000
EX = ('Novig', 'Kalshi')


def iso(d): return d.strftime('%Y-%m-%dT%H:%M:%SZ')
def parse_t(s): return datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)


def devig(x, y):
    """Fair chance of side x from the two raw chances: the power k where x^k + y^k = 1."""
    if x + y <= 1: return x / (x + y)
    lo, hi = 1.0, 5.0
    for _ in range(50):
        k = (lo + hi) / 2
        if x ** k + y ** k > 1: lo = k
        else: hi = k
    return x ** hi


def raw(o): return o['p'] if 'p' in o else o['c']      # an exchange's price before its fee
def line_key(o): return (o['mk'], None if o['ln'] is None else o['ln'] if o['mk'] == 'tot' or o['sd'] == 'a' else -o['ln'])
def median(v): v = sorted(v); n = len(v); return (v[(n - 1) // 2] + v[n // 2]) / 2


def fair_lines(g):
    """{(market, line from the away/over side): {source: fair chance of the away/over side}}"""
    q = {}
    for o in g['offers']:
        d = q.setdefault(line_key(o), {}).setdefault(o['bk'], {})
        if o['sd'] not in d or raw(o) < d[o['sd']]: d[o['sd']] = raw(o)
    out = {}
    for lk, src in q.items():
        for bk, d in src.items():
            if len(d) < 2 or d['a'] + d['b'] < .985 or (bk in EX and d['a'] + d['b'] > EX_WIDTH): continue
            out.setdefault(lk, {})[bk] = devig(d['a'], d['b'])
    return out


def fair_for(fl, lk, sd, skip=None):
    """(low, middle, sources) for one side without the skipped book, or None when there isn't enough to judge by."""
    f = {b: (p if sd == 'a' else 1 - p) for b, p in (fl.get(lk) or {}).items() if b != skip}
    ex = [p for b, p in f.items() if b in EX]; bk = [p for b, p in f.items() if b not in EX]
    if not ex or len(bk) < MIN_BOOKS: return None
    e, m = sum(ex) / len(ex), median(bk)
    return min(e, m), (e + m) / 2, len(f)


def find(games, mine, bet_text, american, name, at):
    """The best value price per game and market, at his books."""
    out = {}
    for g in games.values():
        fl = fair_lines(g)
        for o in g['offers']:
            if o['bk'] not in mine: continue
            lk = line_key(o); f = fair_for(fl, lk, o['sd'], o['bk'])
            if not f or not FAIR_RANGE[0] <= f[0] <= FAIR_RANGE[1]: continue
            e = (f[0] / o['c'] - 1) * 100
            if not EDGE_AT <= e <= EDGE_MAX: continue
            mkt = f'{g["id"]}|{o["mk"]}'
            if mkt in out and out[mkt]['e'] >= e: continue
            r = {'k': f'{mkt}|{o["sd"]}|{"" if o["ln"] is None else format(o["ln"], "g")}|{o["bk"]}', 'lg': g['lg'], 'game': name(g), 'st': iso(g['st']), 'mk': o['mk'],
                 'sd': o['sd'], 'ln': o['ln'], 'bk': o['bk'], 'bet': bet_text(g, o), 'am': o.get('am', american(o['c'])), 'c': round(o['c'], 5),
                 'f': round(f[0], 4), 'fam': american(f[0]), 'e': round(e, 2), 'src': f[2],
                 'qk': round(25 * max(0, (f[0] - o['c']) / (1 - o['c'])), 2), 'at': iso(at)}     # quarter Kelly, % of bankroll
            if 'p' in o: r['p'] = o['p']
            out[mkt] = r
    return sorted(out.values(), key=lambda r: -r['e'])


def market(k): return '|'.join(k.split('|')[:2])


def update(st, games, rows, now):
    """st = {'start', 'seen', 'now', 'log'}. A bet is logged the second scan in a row it shows up; then its close is tracked."""
    log = st.get('log') or []; have = {market(e['k']) for e in log}; seen = {}; live = []
    for r in rows:
        was = (st.get('seen') or {}).get(r['k'])
        ok = bool(was) and now - parse_t(was) <= timedelta(minutes=15)
        seen[r['k']] = iso(now)
        if not ok: continue
        live.append(r)
        if market(r['k']) not in have:
            log.append({**{x: r[x] for x in ('k', 'lg', 'game', 'st', 'mk', 'sd', 'ln', 'bk', 'bet', 'am', 'c', 'f', 'e')}, 'at': iso(now)}); have.add(market(r['k']))
    for e in log:
        if 'clv' in e or e.get('nc'): continue
        g = games.get(e['k'].split('|')[0])
        if g:
            e['st'] = iso(g['st'])                                         # a moved start time
            f = fair_for(fair_lines(g), line_key(e), e['sd'])
            if f: e['cf'], e['ca'] = round(f[1], 4), iso(now)
        elif now >= parse_t(e['st']):
            if e.get('ca') and parse_t(e['st']) - parse_t(e['ca']) <= CLOSE_WITHIN: e['clv'] = round((e['cf'] / e['c'] - 1) * 100, 2)
            elif now - parse_t(e['st']) > timedelta(hours=1): e['nc'] = 1    # no price on this exact line near the start
    return {'start': st.get('start') or iso(now), 'edge': EDGE_AT, 'seen': seen, 'now': live, 'log': log[-KEEP:]}


def test():
    import arb_scan as A
    assert abs(devig(.5238, .5238) - .5) < 1e-6
    p, q = devig(.80, .25), devig(.25, .80); assert abs(p + q - 1) < 1e-6 and q < .25 / 1.05 and p > .80 / 1.05      # longshot loses more
    n = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc); T = lambda a, b, i: {'id': i, 'location': a, 'display_name': b, 'full_name': f'{a} {b}', 'abbr': b[:3]}
    def game(fd=-110, shift=0):
        us = lambda bk, a, b: [A.offer_us(bk, 'tot', 'a', 220.5, a), A.offer_us(bk, 'tot', 'b', 220.5, b)]
        return {'id': 'nba:1', 'lg': 'nba', 'st': n + timedelta(hours=1), 'ta': T('Utah', 'Jazz', 1), 'tb': T('Miami', 'Heat', 2),
                'offers': us('Caesars', -125, 105) + us('DraftKings', -125, 105) + us('FanDuel', fd, -110) + [A.offer_ex('Novig', 'tot', 'a', 220.5, .56 + shift), A.offer_ex('Novig', 'tot', 'b', 220.5, .46 - shift)]}
    F = lambda g, at=n: find({g['id']: g}, A.MINE, A.bet_text, A.american, lambda g: 'Jazz @ Heat', at)
    assert F(game(-125)) == [] and F({**game(100), 'offers': game(100)['offers'][:-2]}) == []      # fair price; no exchange to check it against
    r = F(game(100))[0]; assert r['bk'] == 'FanDuel' and r['bet'] == 'Over 220.5' and r['am'] == 100
    low = min(devig(.56, .46), devig(125 / 225, 100 / 205)); assert abs(r['e'] - (low / .5 - 1) * 100) < .01 and abs(r['qk'] - 25 * (2 * low - 1)) < .01
    assert F(game(130)) == []                                                                       # too good to be true
    g = game(100); s = update({}, {g['id']: g}, F(g), n); assert not s['log'] and not s['now']
    s = update(s, {g['id']: g}, F(g), n + timedelta(minutes=3)); assert len(s['log']) == 1 and len(s['now']) == 1
    s = update(s, {g['id']: g}, F(g), n + timedelta(minutes=6)); assert len(s['log']) == 1
    g2 = game(-135, .04); s = update(s, {g['id']: g2}, F(g2), n + timedelta(minutes=55)); assert 'clv' not in s['log'][0]
    s = update(s, {}, [], n + timedelta(minutes=62)); e = s['log'][0]; assert e['clv'] > 10 and abs(e['clv'] - (e['cf'] / .5 - 1) * 100) < .02
    z = update({'log': [{**e, 'ca': iso(n)}]}, {}, [], n + timedelta(hours=3)); assert z['log'][0]['clv'] == e['clv']
    e2 = {k: v for k, v in e.items() if k != 'clv'}; e2['ca'] = iso(n); z = update({'log': [e2]}, {}, [], n + timedelta(hours=3)); assert z['log'][0]['nc'] == 1 and 'clv' not in z['log'][0]
    sp = A.offer_us('FanDuel', 'sp', 'b', -3.5, -110); assert line_key(sp) == ('sp', 3.5) == line_key(A.offer_us('FanDuel', 'sp', 'a', 3.5, -110))
    print('value finder: all checks passed')


if __name__ == '__main__': test()
