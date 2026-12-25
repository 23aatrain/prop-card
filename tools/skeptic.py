#!/usr/bin/env python3
"""Skeptic check, PAPER TEST (Aidan, Dec 25 2026: add a check that argues against every bet before it counts, "do it for all bets").

Looks at every play his boards log (NFL pre-game board, NBA, NHL, CBB, WCBB paper trackers) and every bet on his own cards (NFL, CFB, CBB, UFC),
and gives each one a verdict: KEEP (no objection), RECHECK (a soft objection) or DROP (a hard one). NOTHING CHANGES on any board, card or
alert: the point is to see whether the plays it would drop really do worse. Results are the ones each tracker already grades.

Two verdicts are kept per play. "first" is frozen the first time the check sees the play (what he could act on when it shows up) and is the one
the record uses. "last" keeps updating until the start. All limits below were set before any results were looked at; don't tune them on the
same plays they are scored on.
Look-back plays (lb) were already finished when this test started: they're scored from what their tracker saved, and kept apart.
Units only, never dollars, and no analyst names (the page only gets a count).

usage: python3 tools/skeptic.py STATE.json DATADIR      DATADIR has one folder per data branch (nba-halves-data, ...)
       python3 tools/skeptic.py STATE.json DATADIR --nfl-history   (once: replay old versions of the NFL board from git)
       python3 tools/skeptic.py --test"""
import csv, io, json, os, re, subprocess, sys, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo('America/New_York')
UTC = timezone.utc
FEEDS = 'https://raw.githubusercontent.com/23aatrain/prop-card/bet-feeds-data/'
STATS = 'https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{y}.csv'
GAMES = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'

# ---- limits (fixed Dec 25 2026, before scoring) ----
LIMIT = -150          # his price limit
THIN = 0.02           # model chance minus break-even below this = thin edge
BIG = 0.12            # ... and above this = the model probably misses something
BIGPTS = {'total': 10, 'spread': 7}   # same idea for models that work in points
MOVE_PTS, MOVE_IMP = 1.0, 0.03        # market moved against the pick: points, or implied chance at the same line
LONG = 300            # +300 or longer
FEWPICKS = 100        # a lone analyst with a shorter record than this
OLD = timedelta(hours=12)

CHECKS = {'price': 'No price to bet, or an old one', 'limit': 'Worse than -150', 'noedge': 'No edge at the price', 'thin': 'Edge under 2 points',
          'gap': 'Model far from the market', 'move': 'Line moved against it', 'news': 'Injury news', 'data': 'Thin data', 'clash': 'Another model or analyst disagrees',
          'filler': 'Parlay legs not shown to be linked', 'nowhy': 'No edge written down', 'gone': 'No longer a play on the board'}


def ts(s):
    if not s: return None
    try: d = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError: return None
    return d if d.tzinfo else d.replace(tzinfo=ET)


def num(x):
    try: return float(str(x).replace('−', '-').replace('+', ''))
    except (TypeError, ValueError): return None


def imp(o): return -o / (100 - o) if o < 0 else 100 / (o + 100)
def risk(o): o = o or -110; return -o / 100 if o < 0 else 100 / o
def units(r, o): return 1.0 if r == 'W' else round(-risk(o), 3) if r == 'L' else 0.0   # every paper bet is sized to win 1 unit
def res(x): return {'w': 'W', 'l': 'L', 'p': 'P', 'v': 'V'}.get(str(x or '')[:1].lower())
def fl(x): return f'{x:g}'
def sg(x): return f'{x:+g}'


def norm(x):
    x = unicodedata.normalize('NFKD', str(x or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', re.sub(r'\b(jr|sr|ii|iii|iv|v)\b', '', re.sub(r"[.'`]", '', x)))


def against(p):
    """(points, implied chance) the market has moved against this pick since it was logged; positive = against."""
    a, b, pts = p.get('line'), p.get('cur'), 0.0
    if a is not None and b is not None:
        pts = (a - b) if p.get('dir') == 'over' else (b - a)   # over: line fell; under or spread side: number rose
    o, c, im = p.get('odds'), p.get('cur_odds'), 0.0
    if o and c and (a is None or b is None or a == b): im = imp(o) - imp(c)
    return round(pts, 2), round(im, 4)


def check(p, now):
    """[[check, 'D' or 'R', text]] for one play."""
    F, add = [], lambda c, s, t: F.append([c, s, t])
    o, k = p.get('odds'), p.get('kind')
    if p.get('need_price', True) and o is None: add('price', 'R', 'No price saved with it')
    elif p.get('seen') and now - p['seen'] > OLD: add('price', 'R', f"Price is {int((now - p['seen']).total_seconds() // 3600)} hours old")
    if o is not None and o < LIMIT and k != 'parlay': add('limit', 'D', f'{sg(o)} is worse than -150')
    if p.get('worst') is not None and o is not None and imp(o) > imp(p['worst']) + 1e-9: add('limit', 'D', f"{sg(o)} is past its worst playable price, {sg(p['worst'])}")
    e = p.get('edge')
    if e is not None:
        if e <= 0: add('noedge', 'D', f'Model edge is {100 * e:.1f}% at this price')
        elif e < THIN: add('thin', 'R', f'Edge is only {100 * e:.1f}%')
        elif e > BIG: add('gap', 'R', f'Model is {100 * e:.0f} points above the break-even chance')
    g = p.get('gap')
    if g is not None and abs(g) >= BIGPTS['total' if p.get('dir') else 'spread']: add('gap', 'R', f'Model is {abs(g):g} points off the line')
    pts, im = against(p)
    lim = max(MOVE_PTS, .05 * (p.get('line') or 0)) if k == 'prop' else MOVE_PTS
    if pts >= lim: add('move', 'D', f"Line went from {fl(p['line'])} to {fl(p['cur'])}, against it")
    elif im >= MOVE_IMP: add('move', 'D', f"Price went from {sg(o)} to {sg(p['cur_odds'])}, against it")
    for sev, t in p.get('news') or []: add('news', sev, t)
    for t in p.get('data') or []: add('data', 'R', t)
    if o is not None and o >= LONG and k != 'parlay': add('data', 'R', f'Long shot at {sg(o)}')
    for t in p.get('clash') or []: add('clash', 'R', t)
    if k == 'parlay' and not re.search(r'correlat|tend to hit together', p.get('why') or '', re.I): add('filler', 'R', 'Parlay with no reason its legs hit together')
    if p.get('mine') and k != 'parlay' and e is None and g is None and not p.get('why'): add('nowhy', 'R', 'No model edge or reason saved with it')
    if p.get('gone'): add('gone', 'D', 'The board stopped listing it before the start')
    return F


def verdict(F): return 'DROP' if any(f[1] == 'D' for f in F) else 'RECHECK' if F else 'KEEP'


# ---------------- reading the boards ----------------
class Src:
    def __init__(self, data, now): self.d, self.now, self.err = data, now, []

    def j(self, *path):
        try: return json.load(open(os.path.join(*path), encoding='utf-8'))
        except Exception as e: self.err.append(f'{path[-2] if len(path) > 1 else ""}/{path[-1]}: {type(e).__name__}'); return None

    def web(self, url):
        for i in range(3):
            try: return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'prop-card skeptic'}), timeout=40).read().decode('utf-8-sig')
            except Exception as e: err = e
        self.err.append(f'{url.split("/")[-1]}: {type(err).__name__}'); return ''

    def rows(self, text): return list(csv.DictReader(io.StringIO(text)))


NFLSTAT = [(r'tackle', 'tkl'), (r'pass\w* att', 'pass_att'), (r'completion', 'pass_cmp'), (r'pass\w* td|passing touch', 'pass_tds'), (r'intercept', 'pass_int'), (r'rush\w* att|carries', 'rush_att'),
           (r'rush\w* ?(\+|and|&) ?rec', 'rr_yds'), (r'pass\w* ?(\+|and|&) ?rush', 'pr_yds'), (r'longest rec', 'long_rec'), (r'longest rush', 'long_rush'), (r'longest', 'long_cmp'), (r'pass', 'pass_yds'), (r'rush', 'rush_yds'),
           (r'reception', 'rec'), (r'rec', 'rec_yds'), (r'sack', 'sacks')]


def nflstat(s): return next((c for rx, c in NFLSTAT if re.search(rx, str(s).lower())), str(s).lower())


def nfl_board(d, now):
    """(plays, ids of games on this version of the board)."""
    import nfl_bet_alerts as N
    out, games, seen = [], set(), ts(d.get('updated'))
    for g in d.get('games') or []:
        st = ts(g.get('start'))
        if not st: continue
        games.add(str(g['id'])); base = dict(sport='nfl', src='NFL pre-game board', t=st, game=g['game'], seen=seen, gid=str(g['id']), away=g.get('away'), home=g.get('home'))
        for p in g.get('props') or []:
            if not N.prop_ok(p): continue
            b, inj, news, data = p.get('best') or {}, str(p.get('injury') or ''), [], []
            if re.search(r'\b(out|doubtful|ir)\b', inj, re.I): news.append(['D', f"{p['player']}: {inj[:80]}"])
            elif inj.strip(): news.append(['R', f"{p['player']}: {inj[:80]}"])
            rel = [x for x in (g.get('split') or []) if norm(p['player']) and norm(p['player']) in norm(json.dumps(x))]
            out.append(dict(base, k=f"nflp|{g['id']}|{norm(p['player'])}|{nflstat(p['stat'])}|{p['side']}", kind='prop', pick=f"{p['player']} ({p.get('team', '')}) {p['side']} {fl(num(b.get('line')) or 0)} {p['stat']}",
                            player=p['player'], stat=nflstat(p['stat']), side=p['side'], dir=p['side'].lower(), line=num(b.get('line')), odds=num(b.get('odds')), bk=b.get('book'), p=b.get('p'), edge=b.get('edge'),
                            news=news, data=data, clash=['Analysts are split on it'] if rel else []))
        for l in g.get('lines') or []:
            if not N.good_x(l): continue
            gr = l['grade']; mk = l.get('market'); m = re.search(r'by ([\d.]+) points', gr.get('note') or '')
            clash = []
            if any(x.get('market') == mk and x.get('side') != l.get('side') and not x.get('model_pick') for x in g['lines']) or any(mk and mk in json.dumps(x).lower() for x in g.get('split') or []): clash.append('An analyst is on the other side')
            out.append(dict(base, k=f"nfll|{g['id']}|{mk}|{l.get('side')}", kind='ml' if mk == 'moneyline' else 'spread', pick=l.get('play'), side=l.get('side'), line=None if mk == 'moneyline' else num(l.get('value')),
                            odds=num(gr.get('odds') or l.get('odds')), p=gr.get('p'), edge=gr.get('edge'), gap=num(m.group(1)) if m and mk == 'spread' else None, clash=clash,
                            news=[['R', g['qb_note'][:120]]] if g.get('qb_note') else []))
        for o in g.get('other_props') or []:
            if not N.good_x(o): continue
            gr, b = o['grade'], o.get('bet') or {}
            out.append(dict(base, k=f"nflo|{g['id']}|{o.get('play')}", kind='prop', pick=o.get('play'), player=re.sub(r'\s+\d.*', '', o.get('play') or ''), stat=nflstat(b.get('stat')), side=b.get('side') or 'Over',
                            dir=str(b.get('side') or 'over').lower(), line=num(b.get('line')), odds=num(gr.get('odds') or o.get('odds')), p=gr.get('p'), edge=gr.get('edge')))
    ded = {}
    for p in out: ded.setdefault(p['k'], p)
    return list(ded.values()), games


def injuries(S, lg):
    j = S.j(ROOT, f'{lg}-data', 'injuries', 'latest.json') or {}
    who, out = {}, {}
    for r in j.get('rows') or []:
        who[norm(r.get('name'))] = r.get('status') or ''
        if re.match(r'out|injured|suspen|doubt', r.get('status') or '', re.I): out.setdefault(r.get('team'), set()).add(r['name'])
    return who, out


def collect(S):
    """Every play, open or finished, in one shape. r = result once its own tracker has graded it."""
    now, out = S.now, []
    add = lambda **x: out.append(x)
    d = S.j(ROOT, 'nfl-data', 'pregame.json'); games = set()
    if d:
        P, games = nfl_board(d, now); out += P
    for lg, name in (('nba', 'NBA potential bets'), ('nhl', 'NHL potential bets')):
        _, gone = injuries(S, lg)
        for b in S.j(ROOT, f'{lg}-data', 'bets.json') or []:
            side = b['side']; tm = b['h'] if side == 'home' else b['a'] if side == 'away' else None; tot = b['k'] == 'total'
            pick = f"{side.title()} {fl(b['line'])}" if tot else f"{tm} ML" if b['k'] == 'ml' else f"{tm} {sg(b['line'])}"
            ml = b['k'] == 'ml'
            add(k=f"{lg}|{b['gid']}|{b['k']}", sport=lg, src=name, kind=b['k'], t=ts(b['t']), at=ts(b['logged']), game=f"{b['a']} @ {b['h']}", pick=pick, dir=side if tot else None, line=b.get('line'), odds=b.get('odds'), bk=b.get('bk'),
                need_price=False, cur=None if ml else b.get('close'), cur_odds=b.get('close') if ml else None, edge=b['edge'] if ml else None, p=imp(b['odds']) + b['edge'] if ml and b.get('odds') else None, gap=None if ml else b['edge'], backs=tm,
                outs=sorted(gone.get(tm) or []), r=b.get('res'), close=b.get('close'))
    h = S.j(S.d, 'nba-halves-data', 'halves.json') or {}
    for i, b in ((h.get('v2') or {}).get('tot') or {}).items():
        add(k=f'nbat2|{i}', sport='nba', src='NBA totals model v2', kind='total', t=ts(b['t']), at=ts(b.get('at')), game=f"{b['a']} @ {b['h']}", pick=f"{b['s'].title()} {fl(b['l'])}" if b.get('l') is not None else f"{b['s'].title()} {fl(b['op'])}",
            dir=b['s'], line=b.get('l') if b.get('l') is not None else b['op'], odds=b.get('od'), bk=b.get('bk'), gap=b['e'], cur=b.get('cl') if b.get('cl') is not None else (b.get('now') or {}).get('l'), r=res(((b.get('r') or {}).get('got') or [None])[0]))
    for i, b in ((h.get('v2') or {}).get('half') or {}).items():
        if b.get('l') is None: continue
        add(k=f'nbah2|{i}', sport='nba', src='NBA second-half totals v2', kind='half', t=ts(b['t']), game=f"{b['a']} @ {b['h']}", pick=f"2H {b['s'].title()} {fl(b['l'])}", dir=b['s'], line=b['l'], odds=b.get('od'), bk=b.get('bk'), gap=b['e'],
            cur=(b.get('now') or {}).get('l'), r=res(((b.get('r') or {}).get('got') or [None])[0]))
    for i, b in (h.get('games') or {}).items():
        if b.get('l') is None: continue
        add(k=f'nbaflip|{i}', sport='nba', src='NBA half totals (basket choice)', kind='half', t=ts(b['t']), game=f"{b['a']} @ {b['h']}", pick=f"2H Over {fl(b['l'])}", dir='over', line=b['l'], odds=b.get('od'), bk=b.get('bk'),
            cur=(b.get('now') or {}).get('mid') or (b.get('now') or {}).get('l'), r=res(b.get('r')))
    for folder, lg, name in (('nba-1h-data', 'nba', 'NBA first-half Unders'), ('cbb-halves-data', 'cbb', 'CBB first-half Unders')):
        for i, b in ((S.j(S.d, folder, 'halves.json') or {}).get('games') or {}).items():
            if b.get('l') is None: continue
            add(k=f'{lg}1h|{i}', sport=lg, src=name, kind='half', t=ts(b['t']), game=f"{b['a']} @ {b['h']}", pick=f"1H Under {fl(b['l'])}", dir='under', line=b['l'], odds=b.get('od'), bk=b.get('bk'),
                cur=b.get('cl') if b.get('cl') is not None else (b.get('now') or {}).get('mid') or (b.get('now') or {}).get('l'), clash=['The totals model does not like the Under'] if b.get('ag') == 0 else [], r=res(b.get('r')))
    who, _ = injuries(S, 'nba')
    recs = {}
    for a in (S.j(ROOT, 'nba-data', 'props', 'summary.json') or {}).get('analysts') or []: recs[a['name']] = a['w'] + a['l']
    try: paper = list(csv.DictReader(open(os.path.join(ROOT, 'nba-data', 'props', 'paper.csv'), encoding='utf-8')))
    except Exception as e: paper = []; S.err.append(f'paper.csv: {e}')
    v2 = {b['key'] for b in paper if b['rule'] != 'v1'}
    for b in paper:
        if b['rule'] == 'v1' and b['key'] in v2: continue   # the same prop logged by the old and the new rule: the new one counts
        o, p, e = num(b['odds']), num(b['p']), [x.strip() for x in b['experts'].split(',') if x.strip()]
        st, news = who.get(norm(b['player'])), []
        if st and ts(b['start']) > now: news.append(['D' if re.match(r'out|doubt|injured|suspen', st, re.I) else 'R', f"{b['player']} is listed {st.lower()}"])
        at = None
        try: at = datetime.strptime(f"{b['date'][:4]} {b['logged']}", '%Y %b %d %I:%M %p').replace(tzinfo=ET)
        except ValueError: pass
        add(k='nbap|' + b['key'], sport='nba', src='NBA props', kind='prop', t=ts(b['start']), at=at, game=b['game'], pick=f"{b['player']} ({b['team'].split()[-1]}) {b['side']} {b['line']} {b['stat']}", dir=b['side'].lower(), line=num(b['line']), odds=o,
            bk=b.get('book'), p=p, edge=p - imp(o) if p is not None and o else None, cur=num(b.get('close_line')), cur_odds=num(b.get('close_odds')), news=news,
            data=['One analyst with a short record'] if len(e) == 1 and e[0] in recs and recs[e[0]] < FEWPICKS else [], r=res(b['result']))
    for b in (S.j(ROOT, 'cbb-data', 'paper_totals.json') or {}).get('bets') or []:
        add(k='cbbt|' + b['key'], sport='cbb', src='CBB totals model v2', kind='total', t=ts(b['start']), at=ts(b.get('logged')), game=f"{b['away']} @ {b['home']}", pick=f"{b['side']} {fl(b['line'])}", dir=b['side'].lower(), line=b['line'], odds=b.get('odds'),
            bk=b.get('book'), need_price=False, gap=b['edge'], cur=b.get('close'), r=res(b.get('result')))
    for b in (S.j(ROOT, 'cbb-data', 'paper_spreads.json') or {}).get('bets') or []:
        add(k='cbbs|' + b['key'], sport='cbb', src='CBB spreads', kind='spread', t=ts(b['start']), at=ts(b.get('at')), game=f"{b['away']} @ {b['home']}", pick=f"{b['side']} {sg(b['line'])}", line=b['line'], odds=b.get('odds'), bk=b.get('book'), gap=b.get('edge'),
            cur=b.get('close'), clash=['The older ratings model disagrees'] if b.get('agree') == 0 else [], r=res(b.get('result')))
    w = S.j(S.d, 'wcbb-paper-data', 'paper.json') or {}
    for kind, P in (('total', w.get('picks')), ('spread', (w.get('spreads') or {}).get('picks'))):
        for i, b in (P or {}).items():
            got = b.get('got') or {}; ln = got.get('l', b.get('op')); tot = kind == 'total'; side = b.get('s')
            if ln is None: continue
            nm = b.get('hn') if side == 'home' else b.get('an') if side == 'away' else str(side)
            add(k=f'wcbb|{kind}|{i}', sport='wcbb', src=f'WCBB {kind}s', kind=kind, t=ts(b['t']), at=ts(b.get('at')), game=f"{b['an']} @ {b['hn']}", pick=f'{str(side).title()} {fl(ln)}' if tot else f'{nm} {sg(ln)}', dir=side if tot else None, line=ln, odds=got.get('od'),
                bk=got.get('bk'), gap=b.get('e'), cur=b.get('cl') if b.get('cl') is not None else b.get('last'), r=res(b.get('r')))
    out += mine(S)
    return [p for p in out if p.get('t')], games


def clock(day, k):
    """Start time from a card's date (YYYYMMDD or YYYY-MM-DD) and kickoff ('8:00 PM' or a day fraction), or None."""
    day = re.sub(r'\D', '', str(day or ''))
    if len(day) != 8: return None
    b = datetime.strptime(day, '%Y%m%d').replace(tzinfo=ET); f = num(k)
    if f is not None and 0 <= f < 1: return b + timedelta(minutes=round(f * 1440))
    m = re.search(r'(\d{1,2}):(\d\d)\s*([AP])M', str(k or ''), re.I)
    return b + timedelta(hours=int(m[1]) % 12 + (12 if m[3].upper() == 'P' else 0), minutes=int(m[2])) if m else b + timedelta(hours=12)


def mine(S):
    """The bets he actually placed, from his card feeds. Finished ones move to a history file, so results are read from both."""
    out = []
    F = {f: S.rows(S.web(FEEDS + f)) for f in ('nfl.csv', 'nfl-history.csv', 'cfb.csv', 'cbb.csv', 'ufc.csv', 'ufc-history.csv')}
    try: hist = list(csv.DictReader(open(os.path.join(ROOT, 'cbb-data', 'bet_history.csv'), encoding='utf-8')))
    except Exception: hist = []
    done = set()
    def put(k, **x):
        if k in done: return
        done.add(k); out.append(dict(k=k, mine=True, src='My bets', **x))
    for b in F['nfl.csv']:
        if not b.get('player'): continue
        o, p = num(b['odds']), num(str(b.get('model') or '').rstrip('%')); p = p / 100 if p else None
        put(f"my|nfl|{b['date']}|{norm(b['player'])}|{b['stat'].lower()}|{b['side']}", sport='nfl', kind='prop', t=clock(b['date'], b['kick']), game=b['game'], pick=f"{b['player']} ({b['team']}) {b['side']} {b['line']} {b['stat']}", dir=b['side'].lower(),
            line=num(b['line']), odds=o, bk=b['book'], worst=num(b.get('worst')), p=p, edge=p - imp(o) if p and o else None, r=res(b['result']))
    for b in F['nfl-history.csv']:
        put(f"my|nfl|{b['date']}|{norm(b['player'])}|{b['stat'].lower()}|{b['side']}", sport='nfl', kind='prop', t=clock(b['date'], ''), game=b['game'], pick=f"{b['player']} ({b['team']}) {b['side']} {b['line']} {b['stat']}", dir=b['side'].lower(),
            line=num(b['line']), odds=num(b['odds']), bk=b['book'], r=res(b['result']), noscore=True)   # no model number saved in the history file
    for sp, R in (('cfb', F['cfb.csv']), ('cbb', F['cbb.csv']), ('cbb', hist)):
        for b in R:
            if not b.get('bet') or not b.get('date'): continue
            ty = str(b.get('type') or '').lower(); why = b.get('why') or ''
            m = re.search(r'edge (?:of )?([\d.]+) pts', why); ov = re.search(r'\b(over|under)\b', b['bet'], re.I)
            kind = 'parlay' if 'parlay' in ty else 'ml' if 'money' in ty or b['bet'].endswith(' ML') else 'total' if ov else 'spread'
            put(f"my|{sp}|{b['date']}|{b['matchup']}|{b['bet']}", sport=sp, kind=kind, t=clock(b['date'], b.get('kickoff')), game=b['matchup'], pick=b['bet'], dir=ov[1].lower() if ov and kind == 'total' else None, line=num(b.get('line')), odds=num(b['odds']),
                bk=b.get('book'), why=why, gap=num(m[1]) if m else None, cur=num(b.get('close_line')), r=res(b.get('result')))
    for b in F['ufc.csv'] + [dict(x, _h=1) for x in F['ufc-history.csv']]:
        if not b.get('bet') or not b.get('date'): continue
        put(f"my|ufc|{b['date']}|{b['bet']}", sport='ufc', kind='parlay' if 'parlay' in (str(b.get('type')) + b['bet']).lower() else 'ml', t=clock(b['date'], b.get('time')), game=b.get('fight') or b.get('event'), pick=b['bet'], odds=num(b['odds']), bk=b.get('book'),
            why=b.get('why') or '', r=res(b.get('result')), noscore=bool(b.get('_h')))
    return out


# ---------------- state ----------------
KEEPF = ('sport', 'src', 'kind', 'game', 'pick', 'dir', 'line', 'odds', 'bk', 'p', 'mine', 'player', 'stat', 'side', 'gid', 'away', 'home')


def iso(t): return t.astimezone(UTC).strftime('%Y-%m-%dT%H:%MZ')


def step(st, plays, games, now, launch):
    P = st['plays']; seen = set()
    for p in plays:
        k, e = p['k'], P.get(p['k']); seen.add(k)
        if p.get('noscore') and not e: continue
        if not e:
            if p['t'] <= now and not p.get('r'): continue   # already started, never seen before the start: can't be checked fairly
            lb = p['t'] <= now
            if lb and p['t'] > launch: continue             # finished between two runs: missed, so it isn't scored
            first = dict(p) if not lb else dict(p, cur=None, cur_odds=None, news=None)   # a look-back's first verdict can't know the later line
            F = check(first, p.get('at') or p.get('seen') or p['t'] if lb else now)
            e = P[k] = {f: p[f] for f in KEEPF if p.get(f) not in (None, '')}
            e.update(t=iso(p['t']), first=[verdict(F), F, iso((p.get('at') or p['t']) if lb else now)], **({'lb': 1} if lb else {}), **({'outs': p['outs']} if 'outs' in p and not lb else {}))
            if lb: G = check(dict(p, news=None, seen=None), p['t']); e['last'] = [verdict(G), G, e['t']]
        if p['t'] > now: e['t'] = iso(p['t'])               # games move
        if p['t'] > now and not e.get('r'):
            q = dict(p, line=e.get('line'), odds=e.get('odds'), cur=p.get('cur') if p.get('cur') is not None else p.get('line'), cur_odds=p.get('cur_odds') if p.get('cur_odds') is not None else p.get('odds'))
            if 'outs' in p and 'outs' in e:
                new = [x for x in p['outs'] if x not in e['outs']]
                if new: q['news'] = (q.get('news') or []) + [['R', f"{', '.join(new[:3])} ({p.get('backs')}) ruled out since it was logged"]]
            F = check(q, now); e['last'] = [verdict(F), F, iso(now)]
        if p.get('r') and e.get('r') != p['r'] and p['t'] <= now:
            e['r'] = p['r']; e['u'] = units(p['r'], e.get('odds'))
    for k, e in P.items():   # NFL board plays that disappeared while their game is still listed
        if k.startswith(('nflp|', 'nfll|', 'nflo|')) and k not in seen and e.get('gid') in games and ts(e['t']) > now and not e.get('r'):
            F = [['gone', 'D', CHECKS['gone']]]; e['last'] = ['DROP', F, iso(now)]


def grade_nfl(st, S, now):
    todo = [e for k, e in st['plays'].items() if k.startswith(('nflp|', 'nfll|', 'nflo|')) and not e.get('r') and now - ts(e['t']) > timedelta(hours=4)]
    if not todo: return
    act, there = {}, set()   # final stats from nflverse (updated the morning after each game)
    for yr in sorted({(lambda d: d.year if d.month > 3 else d.year - 1)(ts(e['t']).astimezone(ET)) for e in todo if e['kind'] == 'prop'}):
        for r in S.rows(S.web(STATS.format(y=yr))):
            g = r['game_id'].split('_'); n = lambda c: num(r.get(c)) or 0
            there.add((g[2], g[3], int(g[1]) + 100 * yr)); v = {c: n(f) for c, f in dict(rec='receptions', rec_yds='receiving_yards', rush_yds='rushing_yards', rush_att='carries', pass_yds='passing_yards',
                pass_att='attempts', pass_cmp='completions', pass_tds='passing_tds', pass_int='passing_interceptions', sacks='def_sacks').items()}
            v.update(rr_yds=v['rec_yds'] + v['rush_yds'], pr_yds=v['pass_yds'] + v['rush_yds'], tkl=n('def_tackles_solo') + n('def_tackle_assists') + n('def_tackles_with_assist'))   # same count as nfl_prop_log.py
            act.setdefault((norm(r['player_display_name']), g[2], g[3]), []).append(v)
    fin = {}
    if any(e['kind'] != 'prop' for e in todo):
        for r in S.rows(S.web(GAMES)):
            if r.get('home_score') not in ('', 'NA', None) and num(r['home_score']) is not None: fin[(r['away_team'], r['home_team'], r['gameday'])] = (num(r['away_score']), num(r['home_score']))
    for e in todo:
        t = ts(e['t'])
        if e['kind'] == 'prop':
            g = act.get((norm(e.get('player')), e.get('away'), e.get('home')))   # teams meet once at each site a season
            if e.get('line') is None: continue
            if g: v = g[-1].get(e.get('stat'))
            elif any(x[:2] == (e.get('away'), e.get('home')) for x in there) and now - t > timedelta(days=3): v = 'V'   # didn't play
            else: v = None
            if v is None: continue
            r = 'V' if v == 'V' else 'P' if v == e['line'] else 'W' if (v > e['line']) == (e['dir'] == 'over') else 'L'
        else:
            f = fin.get((e.get('away'), e.get('home'), t.astimezone(ET).strftime('%Y-%m-%d')))
            if not f or e.get('side') not in (e.get('away'), e.get('home')): continue
            m = (f[1] - f[0]) * (1 if e['side'] == e['home'] else -1) + (e.get('line') or 0)
            r = 'W' if m > 0 else 'L' if m < 0 else 'P'
        e['r'] = r; e['u'] = units(r, e.get('odds'))


def nfl_history(st, S):
    """Replay every old version of the NFL board, in order, as if the check had been running then."""
    L = subprocess.run(['git', '-C', ROOT, 'log', '--reverse', '--format=%H %cI', '--', 'nfl-data/pregame.json'], capture_output=True, text=True, check=True).stdout.split('\n')
    old = {'plays': {}}
    for l in filter(None, L):
        h, t = l.split(); now = ts(t)
        try: d = json.loads(subprocess.run(['git', '-C', ROOT, 'show', f'{h}:nfl-data/pregame.json'], capture_output=True, text=True, check=True).stdout)
        except Exception as e: print('skip', h[:7], e); continue
        P, games = nfl_board(d, now); step(old, P, games, now, now)
    n = 0
    for k, e in old['plays'].items():
        if ts(e['t']) <= S.now and k not in st['plays']: e['lb'] = 1; st['plays'][k] = e; n += 1
    print(n, 'past NFL board plays replayed from', len(L) - 1, 'versions')


def main(path, data, hist=False):
    now = datetime.now(UTC); S = Src(data, now)
    st = json.load(open(path)) if os.path.exists(path) else {}
    st.setdefault('plays', {}); st.setdefault('start', iso(now))
    if hist: nfl_history(st, S)
    plays, games = collect(S)
    step(st, plays, games, now, ts(st['start'])); grade_nfl(st, S, now)
    st.update(updated=iso(now), checks=CHECKS, errors=S.err[:10])
    json.dump(st, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
    V = {}
    for e in st['plays'].values():
        key = ('look-back' if e.get('lb') else 'live', 'mine' if e.get('mine') else 'boards', e['first'][0]); a = V.setdefault(key, [0, 0, 0, 0.0]); r = e.get('r')
        if r == 'W': a[0] += 1
        elif r == 'L': a[1] += 1
        elif not r: a[2] += 1
        a[3] += e.get('u') or 0
    for k in sorted(V): print(*k, f'{V[k][0]}-{V[k][1]}, {V[k][2]} open, {V[k][3]:+.2f}u')
    if S.err: print('problems:', S.err)


def test():
    now = datetime(2026, 12, 26, tzinfo=UTC)
    v = lambda **x: verdict(check(x, now)); c = lambda **x: [f[0] for f in check(x, now)]
    assert v(odds=-110, edge=.05) == 'KEEP'
    assert v(odds=-160, edge=.05) == 'DROP' and c(odds=-160, edge=.05) == ['limit']
    assert v(odds=-150, edge=.05) == 'KEEP'
    assert v(odds=-110, edge=-.01) == 'DROP' and v(odds=-110, edge=.01) == 'RECHECK' and c(odds=-110, edge=.2) == ['gap']
    assert c(odds=-110, dir='over', line=150, cur=149) == ['move'] and c(odds=-110, dir='over', line=150, cur=152) == []
    assert c(odds=-110, dir='under', line=150, cur=151.5) == ['move'] and c(odds=-110, dir='under', line=150, cur=148) == []
    assert c(odds=-110, line=3.0, cur=4.0) == ['move'] and c(odds=-110, line=3.0, cur=1.5) == []      # his +3 is now +4 = moved against; +1.5 = with him
    assert c(odds=-110, line=-3.0, cur=-2.0) == ['move'] and c(odds=-110, line=-3.0, cur=-4.5) == []
    assert c(odds=120, cur_odds=145) == ['move'] and c(odds=120, cur_odds=105) == []
    assert v(kind='parlay', odds=250) == 'RECHECK' and v(kind='parlay', odds=250, why='Correlated same-game parlay') == 'KEEP'
    assert c(odds=-115, worst=-110) == ['limit'] and c(odds=-105, worst=-110) == []
    assert units('L', -120) == -1.2 and units('L', 200) == -.5 and units('W', -120) == 1.0
    assert iso(clock('20261219', '0.8125')) == '2026-12-20T00:30Z' and iso(clock('2026-12-25', '4:30 PM')) == '2026-12-25T21:30Z'
    st = {'plays': {}}; t = now + timedelta(hours=5); p = dict(k='nflp|1|x', sport='nfl', src='b', kind='prop', game='A @ B', pick='x', gid='1', t=t, dir='over', line=50.5, odds=-110, edge=.05)
    step(st, [p], {'1'}, now, now); step(st, [dict(p, line=45.5)], {'1'}, now + timedelta(hours=1), now)
    e = st['plays']['nflp|1|x']; assert e['first'][0] == 'KEEP' and e['last'][0] == 'DROP' and e['line'] == 50.5
    step(st, [], {'1'}, now + timedelta(hours=2), now); assert e['last'][1][0][0] == 'gone' and e['first'][0] == 'KEEP'
    step(st, [], {'1'}, now + timedelta(hours=9), now); assert e['last'][2] == iso(now + timedelta(hours=2))   # frozen at the start
    q = dict(p, k='q', t=now - timedelta(hours=1)); step(st, [q], set(), now, now); assert 'q' not in st['plays']   # never seen before the start
    print('self-check ok')


if __name__ == '__main__':
    if '--test' in sys.argv: test()
    else: main(sys.argv[1], sys.argv[2], '--nfl-history' in sys.argv)
