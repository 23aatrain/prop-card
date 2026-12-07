"""Novig Maker Lab feed (Dec 7 2026). Read-only public Novig and ESPN data; no account, no orders.

Each run (every ~3 minutes, from .github/workflows/novig-maker.yml) it:
  1. Reads Novig's book for NFL, CFB, NBA, NHL and men's CBB games starting in the next 30 hours: moneyline plus every
     two-sided full-game spread and total, keeping the price to take each side ("ask").
  2. Keeps the last price seen before each game starts as the closing price ("close").
  3. Runs the automatic worst-case paper test: the first time a game is inside 24 hours of its start, it rests pretend
     maker orders 1, 2 and 3 cents better than the midpoint (fair) on both sides of the moneyline, main spread and main
     total. An order counts as filled only if Novig's take price for that side later drops to the order's price or lower
     before the game starts (the market moved through it). Novig's public feed doesn't show trades, so fills from
     ordinary takers with no price move are invisible: this is the worst case for a maker.
  4. Adds final scores from ESPN so orders can be graded on results as well as against the close.

Usage: python3 tools/novig_maker.py STATE_JSON   (reads and rewrites it; maker.json on the maker-data branch)
The Maker Lab page (maker.html) reads that file and also grades the real orders Aidan logs on it.
"""
import json, math, re, sys, time, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

NOVIG = 'https://api.novig.us/nbx/v1'
LEAGUES = {'nfl': 'NFL', 'ncaaf': 'NCAAF', 'nba': 'NBA', 'nhl': 'NHL', 'ncaab': 'NCAAB'}
ESPN = {'nfl': 'football/nfl', 'ncaaf': 'football/college-football', 'nba': 'basketball/nba',
        'nhl': 'hockey/nhl', 'ncaab': 'basketball/mens-college-basketball'}
ESPN_GROUPS = {'ncaaf': '80', 'ncaab': '50'}
GAME_HOURS = {'nfl': 3.2, 'ncaaf': 3.4, 'nba': 2.3, 'nhl': 2.4, 'ncaab': 2.0}   # don't look for a final before this
LOOKAHEAD = timedelta(hours=30)     # read books for games starting within this
PAPER_WINDOW = timedelta(hours=24)  # paper orders go up the first time a game is this close to its start
OFFSETS = (1, 2, 3)                 # cents better than fair
MAX_SPREAD = 0.10                   # skip paper orders on books wider than this (ask A + ask B - 1)
KEEP_DAYS = 60
ET = timezone(timedelta(hours=-5))


def now_utc():
    return datetime.now(timezone.utc)


def iso(d):
    return d.strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_t(s):
    return datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)


def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (novig-maker-lab)', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception:
            if i == 2: raise
            time.sleep(2 + 2 * i)


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('&', ' and ')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', re.sub(r"['’.]", '', s))).strip()


def name_score(names_a, names_b):
    """Best match between two lists of team names/abbreviations: 3 exact, 2 one name starts the other, 1 shared word."""
    best = 0
    A = [norm(x) for x in names_a if x]; B = [norm(x) for x in names_b if x]
    for a in A:
        for b in B:
            if not a or not b: continue
            if a == b: return 3
            if b.startswith(a + ' ') or a.startswith(b + ' '): best = max(best, 2)
            elif len(a) > 3 and len(b) > 3 and set(a.split()) & set(b.split()) - {'state', 'st', 'university', 'college'}: best = max(best, 1)
    return best


def team_names(t):
    t = t or {}
    return [t.get(k) for k in ('displayName', 'name', 'shortName', 'symbol', 'abbreviation', 'location', 'shortDisplayName') if t.get(k)]


def num(x):
    try:
        v = float(x)
        return v if 0 < v < 1 else None
    except (TypeError, ValueError):
        return None


def fair(ask_s, ask_o):
    """Midpoint for one side: halfway between its best bid (1 - other side's ask) and its ask."""
    return (1 + ask_s - ask_o) / 2


def read_book(ev):
    """{key: {'t', 'ln', 'a', 'b'}}: a = away / over, b = home / under. Spread key is the home line."""
    eid = ev['eventId']
    m = get(f'{NOVIG}/event-details/{eid}/markets')
    s = get(f'{NOVIG}/event-details/{eid}/markets/state')
    flat = []
    for mk in m.get('markets') or []:
        for o in mk.get('outcomes') or []:
            flat.append({'type': mk.get('type'), 'desc': o.get('description') or '', 'comp': o.get('competitorId') or mk.get('competitorId')})
    avail = ((s.get('outcomes') or {}).get('available')) or []
    if len(avail) != len(flat):
        raise ValueError('price list did not line up')
    comps = m.get('competitors') or {}
    away, home = ev.get('awayTeam') or {}, ev.get('homeTeam') or {}

    def side(cid):
        if not cid: return None
        if away.get('id') and cid == away.get('id'): return 'a'
        if home.get('id') and cid == home.get('id'): return 'b'
        c = comps.get(cid) or {}
        sa, sb = name_score(team_names(c), team_names(away)), name_score(team_names(c), team_names(home))
        if sa == sb: return None
        return 'a' if sa > sb else 'b'

    book = {}
    for f, a in zip(flat, avail):
        ask = num(a)
        if ask is None: continue
        t = f['type']
        if t == 'MONEY':
            sd = side(f['comp'])
            if sd: book.setdefault('ml', {'t': 'ml', 'ln': None})[sd] = ask
        elif t == 'TOTAL':
            mm = re.match(r'^\s*(over|under)\s+(\d+(?:\.\d+)?)', f['desc'], re.I)
            if not mm: continue
            ln = float(mm.group(2))
            book.setdefault(f'tot:{ln:g}', {'t': 'tot', 'ln': ln})['a' if mm.group(1).lower() == 'over' else 'b'] = ask
        elif t == 'SPREAD':
            mm = re.search(r'([+-]?\d+(?:\.\d+)?)\s*$', f['desc'])
            sd = side(f['comp'])
            if not mm or not sd: continue
            ln = float(mm.group(1)); hl = ln if sd == 'b' else -ln
            book.setdefault(f'sp:{hl:g}', {'t': 'sp', 'ln': hl})[sd] = ask
    return {k: v for k, v in book.items() if v.get('a') is not None and v.get('b') is not None}


def main_keys(book):
    out = {}
    for t in ('sp', 'tot'):
        rows = [(k, v) for k, v in book.items() if v['t'] == t]
        if rows: out[t] = min(rows, key=lambda kv: abs(fair(kv[1]['a'], kv[1]['b']) - 0.5))[0]
    if 'ml' in book: out['ml'] = 'ml'
    return out


def outcome(key, side, res):
    """'W', 'L' or 'P' for side 'a'/'b' of a market, from a final score {'a': away pts, 'h': home pts}."""
    a, h = res['a'], res['h']
    if key == 'ml':
        d = a - h
    elif key.startswith('sp:'):
        d = -((h - a) + float(key[3:]))         # >0 away covers
    else:
        d = (a + h) - float(key[4:])            # >0 over
    if d == 0: return 'P'
    won_a = d > 0
    return 'W' if (won_a == (side == 'a')) else 'L'


def espn_board(lg, day, cache):
    k = (lg, day)
    if k not in cache:
        url = f'https://site.api.espn.com/apis/site/v2/sports/{ESPN[lg]}/scoreboard?dates={day}&limit=500'
        if lg in ESPN_GROUPS: url += '&groups=' + ESPN_GROUPS[lg]
        try: cache[k] = get(url).get('events') or []
        except Exception: cache[k] = []
    return cache[k]


def find_result(g, cache):
    st = parse_t(g['start'])
    best, bs = None, 0
    for day in {(st.astimezone(ET)).strftime('%Y%m%d'), (st.astimezone(ET) - timedelta(days=1)).strftime('%Y%m%d')}:
        for ev in espn_board(g['lg'], day, cache):
            try:
                if abs((parse_t(ev['date']) - st).total_seconds()) > 4 * 3600: continue
                comp = ev['competitions'][0]
                ca = next(c for c in comp['competitors'] if c['homeAway'] == 'away')
                ch = next(c for c in comp['competitors'] if c['homeAway'] == 'home')
            except Exception:
                continue
            sa, sh = name_score(g['an'], team_names(ca['team'])), name_score(g['hn'], team_names(ch['team']))
            if sa and sh and sa + sh > bs:
                best, bs = (comp, ca, ch), sa + sh
    if not best: return None
    comp, ca, ch = best
    if not ((comp.get('status') or {}).get('type') or {}).get('completed'): return None
    try: return {'a': int(float(ca['score'])), 'h': int(float(ch['score']))}
    except (KeyError, TypeError, ValueError): return None


def run(path):
    try:
        with open(path) as f: st = json.load(f)
    except Exception:
        st = {}
    games, paper = st.get('games') or {}, st.get('paper') or []
    now = now_utc()
    errs = []

    # 1. today's lists
    todo = []
    for lg, code in LEAGUES.items():
        try:
            j = get(f'{NOVIG}/events/league-list?league={code}')
            lst = j if isinstance(j, list) else (j.get('events') or [])
        except Exception as e:
            errs.append(f'{lg} list: {e}'); continue
        for ev in lst:
            try:
                eid, start = ev['eventId'], parse_t(ev['scheduledStart'])
            except Exception:
                continue
            if not (now < start <= now + LOOKAHEAD): continue
            g = games.setdefault(eid, {'lg': lg, 'placed': []})
            g.update({'start': iso(start), 'away': (ev.get('awayTeam') or {}).get('displayName') or '?',
                      'home': (ev.get('homeTeam') or {}).get('displayName') or '?',
                      'an': team_names(ev.get('awayTeam')), 'hn': team_names(ev.get('homeTeam'))})
            todo.append(ev)

    # 2. books, closes and paper orders (games that haven't started)
    def fetch(ev):
        try: return ev['eventId'], read_book(ev), None
        except Exception as e: return ev['eventId'], None, str(e)

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(fetch, todo))
    open_paper = {}
    for p in paper:
        if p.get('f') is None and p.get('c') is None: open_paper.setdefault(p['e'], []).append(p)
    for eid, book, err in results:
        if err:
            if len(errs) < 12: errs.append(f'{eid}: {err}')
            continue
        g = games[eid]
        if not book: continue
        g['book'] = book
        g['close'] = {k: {'a': v['a'], 'b': v['b']} for k, v in book.items()}
        g['closeAt'] = iso(now)
        g['main'] = main_keys(book)
        # fills: take price for the order's side at or under its price
        for p in open_paper.get(eid, []):
            v = book.get(p['k'])
            if v and v[p['s']] <= p['p'] + 1e-9: p['f'] = iso(now)
        # place the paper orders once, inside 24 hours
        if parse_t(g['start']) - now <= PAPER_WINDOW and not g['placed']:
            for t, key in g['main'].items():
                v = book[key]
                if v['a'] + v['b'] - 1 > MAX_SPREAD: continue
                for sd, ot in (('a', 'b'), ('b', 'a')):
                    fv = fair(v[sd], v[ot])
                    for d in OFFSETS:
                        price = math.floor((fv - d / 100) * 100 + 1e-9) / 100
                        if price < 0.03 or price >= v[sd] - 1e-9: continue   # would cross: that's a take, not a make
                        paper.append({'e': eid, 'lg': g['lg'], 't': t, 'k': key, 's': sd, 'd': d, 'p': round(price, 2),
                                      'fair0': round(fv, 4), 'at': iso(now), 'f': None, 'c': None})
            g['placed'] = sorted(g['main'].values())

    # 3. games that have started: freeze the close, grade paper orders against it, then look for finals
    cache = {}
    for eid, g in list(games.items()):
        start = parse_t(g['start'])
        if now < start: continue
        g.pop('book', None)
        if not g.get('frozen'):
            g['frozen'] = True
            for p in paper:
                if p['e'] != eid or p.get('c') is not None: continue
                cv = (g.get('close') or {}).get(p['k'])
                if not cv: p['c'] = -1; continue                 # line was gone at the close
                ot = 'b' if p['s'] == 'a' else 'a'
                p['c'] = round(fair(cv[p['s']], cv[ot]), 4)
                p['top'] = p['p'] >= round(1 - cv[ot], 4) - 1e-9   # our bid was at least the best bid at the close
        if not g.get('res') and now >= start + timedelta(hours=GAME_HOURS[g['lg']]) and now <= start + timedelta(days=2):
            r = find_result(g, cache)
            if r:
                g['res'] = r
                for p in paper:
                    if p['e'] == eid and p.get('r') is None: p['r'] = outcome(p['k'], p['s'], r)

    # 4. prune
    cutoff = now - timedelta(days=KEEP_DAYS)
    games = {k: v for k, v in games.items() if parse_t(v['start']) > cutoff}
    for g in games.values():
        if g.get('res'):
            g.pop('an', None); g.pop('hn', None)
    paper = [p for p in paper if p['e'] in games or p.get('r') is not None]

    out = {'updated': iso(now), 'errors': errs, 'games': games, 'paper': paper}
    with open(path, 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    print(f'{iso(now)}: {len(todo)} books read, {len(games)} games, {len(paper)} paper orders, {len(errs)} errors')
    for e in errs[:5]: print('  ', e)


if __name__ == '__main__':
    run(sys.argv[1] if len(sys.argv) > 1 else 'maker.json')
