"""Slow-book paper log for college basketball and the NBA. SILENT: nothing is ever posted (Aidan, Dec 21 2026: "Ok" to adding CBB and
NBA as silent paper logs, the way tools/cfb_slow_books.py does bowls).

Reads the spreads tools/arb_scan.py already collects every ~3 minutes (arb-data branch), so no book is asked twice. A signal = the
market moved 1.5+ points inside 6 hours and one of his books is still 1+ point better than the middle of the OTHER books on the side the
money went to, at -120 or better, in two scans in a row. One log line per game, side and book, taken at the SECOND sighting; "last" keeps
running while the number is still up, so the log also shows how long gaps stay open.
Grading: closing line value (logged line vs the market at the last scan before tip) and the result. The record is kept by sport and book.
The bar for turning on Discord: 50+ signals that beat the close on average, for that sport and book. An old Action Network feed can look
like it beat the close, so sportsbooks also need a check in the app; Novig and Kalshi are read directly.
BetMGM's NBA spreads are left out (the feed often has them wrong). Massachusetts teams aren't in the scanner's data.

usage: python3 tools/slow_books_paper.py ARB_JSON STATE_JSON   |  --test
"""
import json, os, statistics, sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arb_scan as A
import cfb_slow_books as C

SKIP = {('nba', 'BetMGM')}
STALE = timedelta(minutes=20)


def game(gid, x):
    return {'id': gid, 'lg': x['lg'], 'st': A.parse_t(x['st']), 'ta': {'full_name': x['a']}, 'tb': {'full_name': x['b']},
            'offers': [{'bk': b, 'mk': 'sp', 'sd': sd, 'ln': ln, 'c': c, 'am': am} for b, sd, ln, c, am in x['o'] if (x['lg'], b) not in SKIP]}


def step(st, spreads, now):
    """One scan: update the market history and log signals seen in two scans in a row."""
    log = {x['k']: x for x in st['log']}; pend = {}
    for gid, x in spreads.items():
        g = game(gid, x)
        if g['st'] <= now: continue
        mains = C.main_lines(g); C.note_feeds(st['feeds'].setdefault(x['lg'], {}), gid, {b: v for b, v in mains.items() if b not in A.FEE}, now)
        if len(mains) < C.MIN_OTHERS: continue
        cur = statistics.median(mains.values()); h = st['hist'].setdefault(gid, []); move, frm = C.biggest_move(h, cur, now)
        if not h or h[-1][1] != cur: h.append([A.iso(now), cur])
        st['close'][gid] = [cur, x['st']]
        if abs(move) < C.MOVE: continue
        sd, slow = C.slow_offers(g, mains, move, st['feeds'][x['lg']], now)
        for s in slow:
            k = f'{gid}|{sd}|{s["bk"]}'; e = log.get(k)
            if e:
                if s['ln'] >= e['line']: e['last'] = A.iso(now)
            elif k in st['pend']:
                log[k] = {'k': k, 'gid': gid, 'lg': x['lg'], 'bk': s['bk'], 'sd': sd, 'side': x['a'] if sd == 'a' else x['b'], 'opp': x['b'] if sd == 'a' else x['a'], 'st': x['st'],
                          'line': s['ln'], 'am': s['am'], 'gap': s['gap'], 'frm': frm, 'mkt': cur, 'first': st['pend'][k], 'at': A.iso(now), 'last': A.iso(now)}
            else: pend[k] = A.iso(now)
    st['pend'] = pend; st['log'] = list(log.values())
    for x in st['log']:
        if x.get('clv') is None and A.parse_t(x['st']) <= now and x['gid'] in st['close']:
            c = st['close'][x['gid']][0]; x['close'] = c if x['sd'] == 'b' else -c; x['clv'] = round(x['line'] - x['close'], 2)


def grade(st, now):
    todo = [x for x in st['log'] if not x.get('result') and timedelta(hours=2) < now - A.parse_t(x['st']) < timedelta(days=7)]
    for lg, day in {(x['lg'], A.parse_t(x['st']).astimezone(A.ET).strftime('%Y%m%d')) for x in todo}:
        j = A.get(f'{A.AN}/{lg}?bookIds=15&date={day}&periods=event' + ('&division=D1' if lg == 'ncaab' else ''))
        G = {f'{lg}:{g["id"]}': g for g in j.get('games') or []}
        for x in todo:
            g = G.get(x['gid']); b = (g or {}).get('boxscore') or {}
            if not g or g.get('status') != 'complete' or b.get('total_home_points') is None or b.get('total_away_points') is None: continue
            m = b['total_home_points'] - b['total_away_points']; m = m if x['sd'] == 'b' else -m
            x['margin'] = m; x['result'] = 'W' if m + x['line'] > 0 else 'L' if m + x['line'] < 0 else 'P'


def record(log):
    out = {}
    for x in log:
        if x.get('clv') is None: continue
        r = out.setdefault(x['lg'], {}).setdefault(x['bk'], {'n': 0, 'beat': 0, 'clv': 0, 'w': 0, 'l': 0, 'p': 0, 'min': 0})
        r['n'] += 1; r['beat'] += x['clv'] > 0; r['clv'] += x['clv']; r['min'] += (A.parse_t(x['last']) - A.parse_t(x['first'])).total_seconds() / 60
        if x.get('result'): r[x['result'].lower()] += 1
    for b in out.values():
        for r in b.values(): r['clv'] = round(r['clv'] / r['n'], 2); r['min'] = round(r['min'] / r['n'])
    return out


def run(arb, path):
    j = json.load(open(arb)); st = json.load(open(path)); now = A.now_utc()
    for k, v in (('hist', {}), ('feeds', {}), ('log', []), ('close', {}), ('pend', {})): st.setdefault(k, v)
    at = j.get('spreadsAt'); note = 'ok'
    if not at: note = 'waiting for the scanner to share spreads'
    elif at == st.get('scan'): note = 'no new scan'
    elif now - A.parse_t(at) > STALE: note = f'scan is old ({at})'; st['pend'] = {}
    else: step(st, j.get('spreads') or {}, A.parse_t(at)); st['scan'] = at; st['scans'] = st.get('scans', 0) + 1; st.setdefault('start', at)
    try: grade(st, now)
    except Exception as e: note += f'; grading: {e}'
    old = {g for g, v in st['close'].items() if A.parse_t(v[1]) < now - timedelta(days=1)}
    for g in old: st['close'].pop(g, None); st['hist'].pop(g, None); [f['last'].pop(g, None) for b in st['feeds'].values() for f in b.values()]
    n = {lg: sum(x['lg'] == lg for x in (j.get('spreads') or {}).values()) for lg in ('ncaab', 'nba')}
    st.update(updated=A.iso(now), note=note, games=n, record=record(st['log']))
    json.dump(st, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f'{A.iso(now)}: {note}; games {n}, pending {len(st["pend"])}, logged {len(st["log"])}')


def test():
    now = A.now_utc(); tip = now + timedelta(hours=5)
    def sp(lines, lg='ncaab', t=tip): return {'x:1': {'lg': lg, 'st': A.iso(t), 'a': 'Duke', 'b': 'Kansas', 'o': [r for b, v in lines.items() for r in ([b, 'b', v, .5238, -110], [b, 'a', -v, .5238, -110])]}}
    B = ['DraftKings', 'bet365', 'BetRivers', 'Caesars', 'FanDuel', 'BetMGM']; m = timedelta(minutes=3)
    st = {'hist': {}, 'feeds': {}, 'log': [], 'close': {}, 'pend': {}}
    step(st, sp({b: -3 for b in B}), now); assert not st['pend']
    L = {**{b: -5 for b in B}, 'FanDuel': -3}
    step(st, sp(L), now + m); assert len(st['pend']) == 1 and not st['log']                      # one sighting isn't enough
    step(st, sp(L), now + 2 * m); assert len(st['log']) == 1; e = st['log'][0]; assert (e['bk'], e['line'], e['mkt'], e['side']) == ('FanDuel', -3, -5, 'Kansas')
    step(st, sp(L), now + 3 * m); assert len(st['log']) == 1 and e['last'] > e['at']
    step(st, sp({b: -6 for b in B}), now + 4 * m); step(st, {}, tip + m); e = st['log'][0]; assert e['close'] == -6 and e['clv'] == 3, e
    assert record(st['log'])['ncaab']['FanDuel']['beat'] == 1
    s2 = {'hist': {}, 'feeds': {}, 'log': [], 'close': {}, 'pend': {}}; L2 = {**{b: -5 for b in B}, 'BetMGM': -3}
    for i, l in enumerate(({b: -3 for b in B}, L2, L2)): step(s2, sp(l, 'nba'), now + i * m)
    assert not s2['log']                                                                       # BetMGM NBA is left out
    g = {'id': 'nba:9', 'lg': 'nba', 'st': tip, 'ta': {'full_name': 'A'}, 'tb': {'full_name': 'B'}, 'offers': [A.offer_us('FanDuel', 'sp', 'b', -3.0, -110), A.offer_ex('Novig', 'sp', 'a', 3.5, .5), A.offer_ex('Novig', 'sp', 'a', 9.5, .9)]}
    z = A.share_spreads({1: g})['nba:9']; assert len(z['o']) == 2 and game('nba:9', z)['offers'][1]['bk'] == 'Novig'
    print('all checks passed')


if __name__ == '__main__':
    test() if '--test' in sys.argv else run(*sys.argv[1:3])
