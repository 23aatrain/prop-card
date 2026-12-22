"""Arb Finder scanner (Dec 15 2026, Aidan: "can we build an arbitrage bot?" -> alert-only scanner + two-week paper log).

Compares full-game moneylines, spreads and totals for NFL, CFB, CBB, NBA and NHL games that haven't started, across the
sportsbooks on Action Network's public feed, Novig and Kalshi. An arb = one side at one book and the other side at a
different book, where the two together cost less than the payout AFTER exchange fees. Read-only public prices: no account, no orders.

Each run (every ~3 minutes, from .github/workflows/arb-finder.yml):
  1. Reads every price and works out the best two-book pair per market (same line, or lines that can't both lose).
  2. Anything positive is read AGAIN about 40 seconds later, straight from the source. Only what survives counts.
  3. Survivors go in the paper log (first seen, last seen, margin when confirmed, best margin). 1%+ on his own books -> Discord.
Margin = guaranteed profit as % of the total staked on both sides. Units/percent only: never dollar amounts.

Usage: python3 tools/arb_scan.py STATE_JSON      (env DISCORD_WEBHOOK_ARB or DISCORD_WEBHOOK; DRY_RUN=1 prints instead)
       python3 tools/arb_scan.py --test          (offline checks of the math and matching)
"""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard'
NOVIG = 'https://api.novig.us/nbx/v1'
KALSHI = 'https://external-api.kalshi.com/trade-api/v2'
BOOKS = {'69': 'FanDuel', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '68': 'DraftKings', '79': 'bet365', '71': 'BetRivers', '2724': 'Hard Rock'}
MINE = {'FanDuel', 'BetMGM', 'Caesars', 'Fanatics', 'Novig', 'Kalshi'}     # alerts only fire when both sides are at one of these
LEAGUES = {'nfl': ('NFL', 'KXNFL'), 'ncaaf': ('NCAAF', 'KXNCAAF'), 'nba': ('NBA', 'KXNBA'), 'nhl': ('NHL', 'KXNHL'), 'ncaab': ('NCAAB', 'KXNCAAMB')}
LABEL = {'nfl': 'NFL', 'ncaaf': 'CFB', 'nba': 'NBA', 'nhl': 'NHL', 'ncaab': 'CBB'}
SKIP = {('nhl', 'BetMGM')}   # moneylines and spreads only. Dec 15 2026 (Aidan caught it on FLA @ BOS): the feed keeps swapping BetMGM's
#   two NHL prices between the teams, on and off, so a close game can look like an arb when it isn't
HOLD = timedelta(hours=6)    # any book caught with a moneyline on the wrong team sits out that league's moneylines and spreads this long
FEE = {'Novig': 0.03, 'Kalshi': 0.07}   # taker fee = k x P x (1-P) per $1 contract. Novig: pre-game game lines, from Dec 1 2026
DAYS = 4                 # today + 3
ALERTS_ON = False        # Dec 15 2026: Aidan paused the Arb Finder's Discord posts "for now". True turns them back on
ALERT_AT = 1.0           # %
TOO_GOOD = 6.0           # % : almost always a wrong/old price or a mismatched game, so it's shown as "check" and never alerted or logged
RECHECK_WAIT = 40        # seconds
GAP = timedelta(minutes=20)        # a market that comes back after this long is a new opportunity
MIN_LEAD = timedelta(minutes=3)    # ignore games about to start
ML_DISAGREE = 0.20       # a source whose moneyline is this far from the others is on the wrong game or is stale
TEST_DAYS = 14
MA_TEAMS = {'bostoncollege', 'bostonuniversity', 'bostonu', 'harvard', 'northeastern', 'massachusetts', 'umass', 'umasslowell',
            'massachusettslowell', 'masslowell', 'holycross', 'merrimack', 'stonehill'}   # he can only bet these at Novig: no arb possible


def now_utc(): return datetime.now(timezone.utc)
def iso(d): return d.strftime('%Y-%m-%dT%H:%M:%SZ')
def parse_t(s): return datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (arb-finder)', 'Accept': 'application/json', 'Cache-Control': 'no-cache'})
            with urllib.request.urlopen(req, timeout=40) as r: return json.load(r)
        except Exception:
            if i == tries - 1: raise
            time.sleep(2 + 2 * i)


# ---------- names ----------
def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('&', ' and ')
    s = re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', re.sub(r"['’.]", '', s))).strip()
    return re.sub(r'(?<=.) st$', ' state', s)


ALIAS = {'connecticut': 'uconn', 'southern mississippi': 'southern miss', 'mississippi': 'ole miss', 'massachusetts': 'umass',
         'app state': 'appalachian state', 'louisiana monroe': 'ul monroe', 'miami oh': 'miami ohio', 'miami fl': 'miami'}


def names_of(t):
    return {norm(t.get(k)) for k in ('display_name', 'full_name', 'location', 'short_name', 'nickname') if t.get(k)} - {''}


def score(t, name, sym):
    """How well an outside name/symbol fits an Action Network team: exact beats a long prefix beats a short one; 0 = no."""
    n, s, names = norm(name), norm(sym), names_of(t)
    exact_name = n in names or ALIAS.get(n) in names
    if exact_name: return 1000
    best = 0
    for x in names:
        if len(n) > 3 and len(x) > 3 and (x.startswith(n + ' ') or n.startswith(x + ' ')): best = max(best, min(len(x), len(n)))
    if s and s == norm(t.get('abbr')): best = max(best, 500)
    return best


def side_of(g, name, sym):
    """'a' (away) or 'b' (home) for an outside team, None when unclear."""
    sa, sb = score(g['ta'], name, sym), score(g['tb'], name, sym)
    return None if sa == sb else ('a' if sa > sb else 'b')


def is_ma(t):
    fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
    return any(re.sub(r'[^a-z0-9]', '', str(n or '').lower()) in MA_TEAMS
               for n in (t.get('location'), dn, fn[:-len(dn)] if dn and fn.endswith(dn) else ''))


# ---------- prices. An offer: {'bk','mk','sd','ln','c'(cost per 1 paid out, fees in),'am' or 'p'} ----------
# mk: 'ml' | 'sp' | 'tot'.  sd: 'a' = away / over, 'b' = home / under.  ln = that side's own line.
def offer_us(bk, mk, sd, ln, odds):
    o = float(odds); dec = 1 + o / 100 if o > 0 else 1 + 100 / abs(o)
    return {'bk': bk, 'mk': mk, 'sd': sd, 'ln': ln, 'c': 1 / dec, 'am': int(round(o))}


def offer_ex(bk, mk, sd, ln, p):
    try: p = float(p)
    except (TypeError, ValueError): return None
    if not 0.02 < p < 0.98: return None
    return {'bk': bk, 'mk': mk, 'sd': sd, 'ln': ln, 'c': p + FEE[bk] * p * (1 - p), 'p': round(p, 4)}


def an_offers(g):
    out = []
    for bid, name in BOOKS.items():
        ev = ((g.get('markets') or {}).get(bid) or {}).get('event') or {}
        for mk, key in (('ml', 'moneyline'), ('sp', 'spread'), ('tot', 'total')):
            if mk != 'tot' and (g.get('lg'), name) in SKIP: continue
            for x in ev.get(key) or []:
                if x.get('is_live') or x.get('odds') is None or abs(x['odds']) < 100: continue
                if mk == 'tot': sd = {'over': 'a', 'under': 'b'}.get(x.get('side'))
                else: sd = 'a' if x.get('team_id') == g['away_team_id'] else 'b' if x.get('team_id') == g['home_team_id'] else None
                if not sd or (mk != 'ml' and x.get('value') is None): continue
                out.append(offer_us(name, mk, sd, None if mk == 'ml' else float(x['value']), x['odds']))
    return out


def load_an(lg, now):
    games, errs = {}, []
    for d in range(DAYS):
        day = (now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d')
        try: j = get(f'{AN}/{lg}?bookIds={",".join(BOOKS)}&date={day}&periods=event' + ('&division=D1' if lg == 'ncaab' else ''))
        except Exception as e: errs.append(f'{LABEL[lg]} sportsbooks {day}: {e}'); continue
        for g in j.get('games') or []:
            try:
                st = parse_t(g['start_time'])
                ta = next(t for t in g['teams'] if t['id'] == g['away_team_id']); tb = next(t for t in g['teams'] if t['id'] == g['home_team_id'])
            except Exception: continue
            if st <= now + MIN_LEAD or g.get('status') in ('complete', 'inprogress', 'cancelled', 'postponed'): continue
            if lg in ('ncaab', 'ncaaf') and (is_ma(ta) or is_ma(tb)): continue
            games[f'{lg}:{g["id"]}'] = {'id': f'{lg}:{g["id"]}', 'lg': lg, 'st': st, 'ta': ta, 'tb': tb, 'offers': an_offers(dict(g, lg=lg))}
    return games, errs


def novig_book(eid):
    m = get(f'{NOVIG}/event-details/{eid}/markets'); s = get(f'{NOVIG}/event-details/{eid}/markets/state')
    flat = [(mk.get('type'), o.get('description') or '', o.get('competitorId')) for mk in m.get('markets') or [] for o in mk.get('outcomes') or []]
    avail = (s.get('outcomes') or {}).get('available') or []
    if len(avail) != len(flat): raise ValueError('Novig price list did not line up')
    return flat, avail, m.get('competitors') or {}


def novig_offers(g, book):
    flat, avail, comps = book; out = []
    for (typ, desc, cid), ask in zip(flat, avail):
        if typ == 'TOTAL':
            mm = re.match(r'^\s*(over|under)\s+(\d+(?:\.\d+)?)', desc, re.I)
            if mm: out.append(offer_ex('Novig', 'tot', 'a' if mm.group(1).lower() == 'over' else 'b', float(mm.group(2)), ask))
        elif typ in ('MONEY', 'SPREAD'):
            c = comps.get(cid)
            sd = c and side_of(g, c.get('name') or c.get('displayName'), c.get('symbol') or c.get('shortName'))
            if not sd: continue
            if typ == 'MONEY': out.append(offer_ex('Novig', 'ml', sd, None, ask)); continue
            mm = re.search(r'([+-]?\d+(?:\.\d+)?)\s*$', desc)
            if mm: out.append(offer_ex('Novig', 'sp', sd, float(mm.group(1)), ask))
    return [o for o in out if o]


def novig_list(lg):
    j = get(f'{NOVIG}/events/league-list?league={LEAGUES[lg][0]}')
    return j if isinstance(j, list) else (j.get('events') or [])


def match_novig(games, evs):
    """{game id: Novig event id}: both teams must fit, the right way round, within 90 minutes of the same start."""
    out, used = {}, {}
    for gid, g in games.items():
        best, bs = None, 0
        for e in evs:
            try:
                if abs((parse_t(e['scheduledStart']) - g['st']).total_seconds()) > 5400: continue
            except Exception: continue
            A, H = e.get('awayTeam') or {}, e.get('homeTeam') or {}
            sa, sh = score(g['ta'], A.get('displayName'), A.get('symbol')), score(g['tb'], H.get('displayName'), H.get('symbol'))
            if sa and sh and sa + sh > bs: best, bs = e['eventId'], sa + sh
        if best and bs > used.get(best, (0,))[0]:
            if best in used: out.pop(used[best][1], None)
            used[best] = (bs, gid); out[gid] = best
    return out


def kalshi_series(lg, kind):
    evs, cur = [], None
    while True:
        p = {'series_ticker': LEAGUES[lg][1] + kind, 'status': 'open', 'limit': 200, 'with_nested_markets': 'true'}
        if cur: p['cursor'] = cur
        d = get(f'{KALSHI}/events?' + urllib.parse.urlencode(p)); evs += d.get('events') or []; cur = d.get('cursor')
        if not cur: return evs


def kalshi_rows(evs, kind, acc):
    """Adds to {event suffix: {'teams': {code: name}, 'rows': [(kind, code, name, strike, yes ask, no ask)]}}"""
    for ev in evs:
        suf = ev['event_ticker'].split('-', 1)[1]; k = acc.setdefault(suf, {'teams': {}, 'rows': []})
        for m in ev.get('markets') or []:
            if m.get('status') not in (None, 'active', 'open'): continue
            code, ya, na, sub = m['ticker'].rsplit('-', 1)[1], m.get('yes_ask_dollars'), m.get('no_ask_dollars'), m.get('yes_sub_title') or ''
            if kind == 'GAME':
                if code == 'TIE': continue
                k['teams'][code] = sub; k['rows'].append((kind, code, sub, None, ya, na))
            elif kind == 'TOTAL':
                if m.get('floor_strike') is not None: k['rows'].append((kind, None, None, float(m['floor_strike']), ya, na))
            else:
                mt = next((x for x in (re.match(r'^(.*?) wins by over ([\d.]+)', t or '') for t in (sub, m.get('title'))) if x), None)
                if mt: k['rows'].append((kind, re.sub(r'\d+$', '', code), mt.group(1).strip(), float(mt.group(2)), ya, na))
    return acc


def match_kalshi(g, acc):
    day = g['st'].astimezone(ET).strftime('%y%b%d').upper(); best, bs = None, 0
    for suf, k in acc.items():
        if not suf.startswith(day) or len(k['teams']) != 2: continue
        (c1, n1), (c2, n2) = k['teams'].items(); s1, s2 = side_of(g, n1, c1), side_of(g, n2, c2)
        if not s1 or not s2 or s1 == s2: continue
        t = {'a': g['ta'], 'b': g['tb']}; sc = min(score(t[s1], n1, c1), score(t[s2], n2, c2))
        if sc > bs: best, bs = suf, sc
    return best


def kalshi_offers(g, k):
    out = []; other = {'a': 'b', 'b': 'a'}
    for kind, code, name, strike, ya, na in k['rows']:
        if kind == 'TOTAL':
            out += [offer_ex('Kalshi', 'tot', 'a', strike, ya), offer_ex('Kalshi', 'tot', 'b', strike, na)]; continue
        sd = side_of(g, name, code)
        if not sd: continue
        if kind == 'GAME':
            out.append(offer_ex('Kalshi', 'ml', sd, None, ya))
            if g['lg'] != 'nfl': out.append(offer_ex('Kalshi', 'ml', other[sd], None, na))   # an NFL tie: "No" isn't a moneyline bet
        else: out += [offer_ex('Kalshi', 'sp', sd, -strike, ya), offer_ex('Kalshi', 'sp', other[sd], strike, na)]
    return [o for o in out if o]


# ---------- arbs ----------
def drop_outliers(g):
    """Leaves out a source whose moneyline disagrees badly with the rest (wrong game or an old price). Returns names dropped."""
    fair = {}
    for bk in {o['bk'] for o in g['offers']}:
        a = [o['c'] for o in g['offers'] if o['bk'] == bk and o['mk'] == 'ml' and o['sd'] == 'a']; b = [o['c'] for o in g['offers'] if o['bk'] == bk and o['mk'] == 'ml' and o['sd'] == 'b']
        if a and b: fair[bk] = min(a) / (min(a) + min(b))
    bad = []
    if len(fair) >= 3:
        v = sorted(fair.values()); med = v[len(v) // 2]; bad = [bk for bk, x in fair.items() if abs(x - med) > ML_DISAGREE]
        g['offers'] = [o for o in g['offers'] if o['bk'] not in bad]
    return bad + drop_bad_quotes(g)


def hold_swapped(games, held, now):
    """Finds books whose moneyline has the two teams' prices the wrong way round (favorite shown as the underdog, by a clear gap,
    against the middle of at least two other sources). Returns {'lg|book': held until} and the games that showed it."""
    held = {k: v for k, v in held.items() if parse_t(v) > now}; seen = []
    for g in games.values():
        fair = {}
        for bk in {o['bk'] for o in g['offers'] if o['mk'] == 'ml'}:
            a, b = ([o['c'] for o in g['offers'] if o['bk'] == bk and o['mk'] == 'ml' and o['sd'] == sd] for sd in 'ab')
            if a and b: fair[bk] = min(a) / (min(a) + min(b))
        for bk, x in fair.items():
            o = sorted(v for k, v in fair.items() if k != bk)
            if bk in FEE or len(o) < 2: continue
            med = (o[(len(o) - 1) // 2] + o[len(o) // 2]) / 2
            if abs(med - .5) > .035 and (x - .5) * (med - .5) < 0 and abs(x - med) > .07:
                held[f'{g["lg"]}|{bk}'] = iso(now + HOLD); seen.append(f'{LABEL[g["lg"]]} {bk}: {tname(g["ta"])} @ {tname(g["tb"])}')
    return held, seen


def apply_hold(g, held):
    g['offers'] = [o for o in g['offers'] if o['mk'] == 'tot' or f'{g["lg"]}|{o["bk"]}' not in held]


def drop_bad_quotes(g):
    """Wrong-market quotes the feeds let through (a first-quarter total or a 60-minute NHL line listed as the full game's, a dead
    Kalshi strike). 1) A book whose own two sides cost under 98.5% of the payout isn't quoting a two-way market: drop that market.
    2) A quote that is "too good" against two or more other books is the wrong one: drop it (a sportsbook's whole market, one exchange strike).
    Between the two, 3) a main line nowhere near the others' goes."""
    out = []
    for bk in {o['bk'] for o in g['offers']} & set(BOOKS.values()):
        for mk in ('ml', 'sp', 'tot'):
            own = [o for o in g['offers'] if o['bk'] == bk and o['mk'] == mk]
            if any(a['sd'] == 'a' and b['sd'] == 'b' and safe(mk, a, b) and a['c'] + b['c'] < .985 for a in own for b in own):
                g['offers'] = [o for o in g['offers'] if not (o['bk'] == bk and o['mk'] == mk)]; out.append(f'{bk} {mk}')
    # 3) A main spread or total far from everyone else's (a quarter line, or the favorite on the wrong side): drop that book's market.
    for mk in ('sp', 'tot'):
        if mk == 'sp' and g['lg'] == 'nhl': continue             # puck lines are always 1.5, either way round
        main = {}
        for bk in {o['bk'] for o in g['offers'] if o['mk'] == mk}:
            o = min((o for o in g['offers'] if o['mk'] == mk and o['bk'] == bk), key=lambda o: abs(o['c'] - .515))
            main[bk] = o['ln'] if mk == 'tot' or o['sd'] == 'a' else -o['ln']
        if len(main) < 2: continue
        v = sorted(main.values()); med = v[len(v) // 2] if len(v) > 2 else sum(v) / 2; lim = max(1.01, .1 * med) if mk == 'tot' else 6
        if len(v) == 2: lim /= 2
        off = [bk for bk, x in main.items() if abs(x - med) > lim]
        g['offers'] = [o for o in g['offers'] if not (o['mk'] == mk and o['bk'] in off)]; out += [f'{bk} {mk} {main[bk]:g}' for bk in sorted(off)]
    for mk in ('ml', 'sp', 'tot'):
        for _ in range(40):
            of = [o for o in g['offers'] if o['mk'] == mk]; hits = {}
            for a in of:
                for b in of:
                    if a['sd'] == 'a' and b['sd'] == 'b' and a['bk'] != b['bk'] and safe(mk, a, b) and margin(a, b) > TOO_GOOD:
                        hits.setdefault(id(a), (a, set()))[1].add(b['bk']); hits.setdefault(id(b), (b, set()))[1].add(a['bk'])
            if not hits: break
            rank = sorted(hits.values(), key=lambda h: -len(h[1])); w, n = rank[0][0], len(rank[0][1])
            if n < 2: break                                     # one book against one book: can't tell which is wrong, so it shows as "check"
            if w['bk'] in FEE: g['offers'] = [o for o in g['offers'] if o is not w]
            else: g['offers'] = [o for o in g['offers'] if not (o['bk'] == w['bk'] and o['mk'] == mk)]
            out.append(f'{w["bk"]} {mk}' + ('' if w['ln'] is None else f' {w["ln"]:g}'))
    return out


def safe(mk, a, b):
    """True when the two sides can't both lose: over at or below the under's number; spread lines adding to 0 or more."""
    if mk == 'ml': return True
    if mk == 'tot': return a['ln'] <= b['ln'] + 1e-9
    return a['ln'] + b['ln'] >= -1e-9


def margin(a, b): return (1 / (a['c'] + b['c']) - 1) * 100


def book_pair(x, y): return '~'.join(sorted((x, y)))
def scope(a, b): return 'm' if a['bk'] in MINE and b['bk'] in MINE else 'x'   # 'm' = both sides at his own books
def market_of(k): return k.rsplit('|', 1)[0]                                  # 'nba:1|tot|FanDuel~Novig' -> 'nba:1|tot'


def best_pairs(g):
    """{(market, 'BookA~BookB'): best pair at those two books}. Every two-book combination is kept (Dec 16 2026), so the page can work
    out the best pair for whichever sportsbooks the visitor picks."""
    out = {}
    for mk in ('ml', 'sp', 'tot'):
        A = [o for o in g['offers'] if o['mk'] == mk and o['sd'] == 'a']; B = [o for o in g['offers'] if o['mk'] == mk and o['sd'] == 'b']
        for a in A:
            for b in B:
                if a['bk'] == b['bk'] or not safe(mk, a, b): continue
                bp = book_pair(a['bk'], b['bk']); mg = margin(a, b)
                if (mk, bp) not in out or mg > out[mk, bp]['m']: out[mk, bp] = {'m': mg, 'a': a, 'b': b}
    return out


def tname(t): return t.get('display_name') or t.get('full_name') or t.get('abbr') or '?'
def long_name(g, t): return (t.get('location') or tname(t)) if g['lg'] in ('ncaab', 'ncaaf') else (t.get('full_name') or tname(t))
def num(x): return f'{x:g}'


def bet_text(g, o):
    if o['mk'] == 'tot': return ('Over ' if o['sd'] == 'a' else 'Under ') + num(o['ln'])
    t = long_name(g, g['ta'] if o['sd'] == 'a' else g['tb'])
    return t + (' ML' if o['mk'] == 'ml' else ' PK' if o['ln'] == 0 else f' {o["ln"]:+g}')


def american(c): return round(-100 * c / (1 - c)) if c >= .5 else round(100 * (1 - c) / c)


def row(g, mk, bp, p, at):
    tot = p['a']['c'] + p['b']['c']
    def leg(o):
        d = {'bk': o['bk'], 'bet': bet_text(g, o), 'c': round(o['c'], 5), 'sh': round(o['c'] / tot, 4)}
        if 'am' in o: d['am'] = o['am']
        else: d['p'] = o['p']; d['am'] = american(o['c'])
        return d
    gap = 0 if mk == 'ml' else (p['b']['ln'] - p['a']['ln'] if mk == 'tot' else p['a']['ln'] + p['b']['ln'])
    return {'k': f'{g["id"]}|{mk}|{bp}', 'lg': g['lg'], 'game': f'{long_name(g, g["ta"])} @ {long_name(g, g["tb"])}', 'st': iso(g['st']), 'mk': mk,
            'sc': scope(p['a'], p['b']), 'm': round(p['m'], 2), 'a': leg(p['a']), 'b': leg(p['b']), 'mid': round(gap, 1), 'at': iso(at)}


def pairs_for(games, at):
    return [row(g, mk, bp, p, at) for g in games.values() for (mk, bp), p in best_pairs(g).items()]


# ---------- Discord ----------
def post(hook, text):
    if hook == 'dry': print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    for _ in range(3):
        try:
            urllib.request.urlopen(urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'arb-finder (prop-card, 1.0)'}), timeout=30).read(); return True
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(float(json.loads(e.read() or b'{}').get('retry_after', 2)) + .5); continue
            print('discord error', e.code); return False
        except Exception as e: print('discord error', type(e).__name__); time.sleep(2)
    return False


def price_txt(l):
    am = f'{l["am"]:+d}'
    return f'{l["p"] * 100:.4g}¢ ({am} after fees)' if 'p' in l else am


def alert_text(r):
    when = parse_t(r['st']).astimezone(ET).strftime('%a %-I:%M %p ET')
    t = f'⚖️ **ARB +{r["m"]:.2f}%** · {LABEL[r["lg"]]} · {r["game"]} · {when}\n'
    for l in (r['a'], r['b']): t += f'• **{l["bet"]}** at **{l["bk"]}** {price_txt(l)}: {l["sh"]:.3f}u of every 1u total\n'
    if r['mid'] > 0: t += f'Lines are {num(r["mid"])} apart, so a result in between wins both.\n'
    return t + 'Seen twice, about 40 seconds apart. Open both bets and check the prices and limits before placing either one.\nhttps://23aatrain.github.io/prop-card/arb.html'


# ---------- spreads for the slow-book paper log ----------
def share_spreads(games):
    """Dec 21 2026: CBB and NBA spreads for tools/slow_books_paper.py, so it doesn't read every book a second time. Offers are
    [book, side, line, cost after fees, American odds]; exchanges keep only the strikes near even money."""
    out = {}
    for g in games.values():
        if g['lg'] not in ('ncaab', 'nba'): continue
        of = [[o['bk'], o['sd'], o['ln'], round(o['c'], 4), o.get('am', american(o['c']))] for o in g['offers'] if o['mk'] == 'sp' and (o['bk'] not in FEE or .38 < o['c'] < .62)]
        if of: out[g['id']] = {'lg': g['lg'], 'st': iso(g['st']), 'a': long_name(g, g['ta']), 'b': long_name(g, g['tb']), 'o': of}
    return out


# ---------- one scan ----------
def recheck(games, hot, ids, now, held):
    """Fresh prices, from every source, for only the games with something positive."""
    out, lgs = {}, {games[g]['lg'] for g in hot}; errs = []
    for lg in lgs:
        fresh, e = load_an(lg, now); errs += e
        mine = {g: fresh[g] for g in hot if g in fresh}
        acc = {}
        try:
            for kind in ('GAME', 'SPREAD', 'TOTAL'): kalshi_rows(kalshi_series(lg, kind), kind, acc)
        except Exception as ex: errs.append(f'{LABEL[lg]} Kalshi recheck: {ex}'); acc = {}
        for gid, g in mine.items():
            if gid in ids:
                try: g['offers'] += novig_offers(g, novig_book(ids[gid]))
                except Exception: pass
            s = match_kalshi(g, acc)
            if s: g['offers'] += kalshi_offers(g, acc[s])
            out[gid] = g
    held.update(hold_swapped(out, held, now)[0])
    for g in out.values(): apply_hold(g, held); drop_outliers(g)
    return out, errs


def slim(l): return {k: l[k] for k in ('bk', 'bet', 'am')}


def to_pairs(log):
    """Log lines from before Dec 16 2026 were one per market for his books ('|m') or with other books ('|x'): re-key them by their two books."""
    for e in log:
        if e['k'].endswith(('|m', '|x')): e['k'] = f'{market_of(e["k"])}|{book_pair(e["a"]["bk"], e["b"]["bk"])}'; e['a'], e['b'] = slim(e['a']), slim(e['b'])
    return log


def split_trusted(rows):
    """(arbs, too good). When a pair is too good, one of its two prices is wrong, so nothing else using either book on that market counts."""
    check = [r for r in rows if r['m'] > TOO_GOOD]; bad = {(market_of(r['k']), r[s]['bk']) for r in check for s in 'ab'}
    return [r for r in rows if r['m'] <= TOO_GOOD and not {(market_of(r['k']), r[s]['bk']) for s in 'ab'} & bad], check


def closest(rows, skip, per=12):
    """The best few for each pair of books, so the page's top 12 is right for any choice of books. Only what the page shows."""
    out, n = [], {}
    for r in sorted((r for r in rows if r['k'] not in skip and r['m'] <= TOO_GOOD), key=lambda r: -r['m']):
        bp = r['k'].rsplit('|', 1)[1]; n[bp] = n.get(bp, 0) + 1
        if n[bp] <= per: out.append({**{k: r[k] for k in ('k', 'lg', 'game', 'st', 'sc', 'm')}, 'a': slim(r['a']), 'b': slim(r['b'])})
    return out


def update_log(log, confirmed, now):
    """One line per market and pair of books; the page merges the pairs of one market into one opportunity. Same again inside 20 minutes = the same line."""
    live = {}
    for e in log:
        if e.get('open'): live[e['k']] = e
    for r in confirmed:
        e = live.pop(r['k'], None)
        if e: e.update(last=iso(now), n=e['n'] + 1, pk=max(e['pk'], r['m']), now=r['m']); e.pop('miss', None); continue
        old = next((x for x in reversed(log) if x['k'] == r['k'] and now - parse_t(x['last']) <= GAP), None)
        if old: old.update(open=True, last=iso(now), n=old['n'] + 1, pk=max(old['pk'], r['m']), now=r['m']); continue
        log.append({'k': r['k'], 'lg': r['lg'], 'game': r['game'], 'st': r['st'], 'mk': r['mk'], 'sc': r['sc'], 'first': iso(now), 'last': iso(now),
                    'n': 1, 'm': r['m'], 'pk': r['m'], 'now': r['m'], 'a': slim(r['a']), 'b': slim(r['b']), 'mid': r['mid'], 'open': True})
    for e in live.values(): e['open'] = False; e.pop('now', None)
    return log


def run(path):
    try: st = json.load(open(path))
    except Exception: st = {}
    now = now_utc(); errs, games, ids, n = [], {}, {}, {'books': 0, 'novig': 0, 'kalshi': 0}
    with ThreadPoolExecutor(max_workers=6) as ex:
        an = {lg: ex.submit(load_an, lg, now) for lg in LEAGUES}; nl = {lg: ex.submit(novig_list, lg) for lg in LEAGUES}
        ks = {(lg, k): ex.submit(kalshi_series, lg, k) for lg in LEAGUES for k in ('GAME', 'SPREAD', 'TOTAL')}
        for lg in LEAGUES:
            try: gs, e = an[lg].result()
            except Exception as x: gs, e = {}, [f'{LABEL[lg]} sportsbooks: {x}']
            errs += e; n['books'] += sum(bool(g['offers']) for g in gs.values()); acc = {}
            try: ids.update(match_novig(gs, nl[lg].result()))
            except Exception as x: errs.append(f'{LABEL[lg]} Novig: {x}')
            for k in ('GAME', 'SPREAD', 'TOTAL'):
                try: kalshi_rows(ks[lg, k].result(), k, acc)
                except Exception as x: errs.append(f'{LABEL[lg]} Kalshi {k.lower()}: {x}')
            for g in gs.values():
                s = match_kalshi(g, acc)
                if s:
                    o = kalshi_offers(g, acc[s]); g['offers'] += o; n['kalshi'] += bool(o)
            games.update(gs)
        bks = {gid: ex.submit(novig_book, e) for gid, e in ids.items()}; bad = 0
        for gid, f in bks.items():
            try: o = novig_offers(games[gid], f.result()); games[gid]['offers'] += o; n['novig'] += bool(o)
            except Exception: bad += 1
        if bad: errs.append(f'Novig: {bad} games could not be read')
    held, swapped = hold_swapped(games, st.get('hold') or {}, now)
    for g in games.values(): apply_hold(g, held)
    dropped = [f'{games[i]["lg"]} {tname(games[i]["ta"])} @ {tname(games[i]["tb"])}: {", ".join(b)}' for i in games for b in [drop_outliers(games[i])] if b]
    try: spreads = share_spreads(games)
    except Exception as x: spreads = {}; errs.append(f'spreads: {x}')
    scanned = iso(now)
    rows = pairs_for(games, now); hot = {r['k'].split('|')[0] for r in rows if r['m'] > 0}
    confirmed, check, skip = [], [], set()
    if hot:
        time.sleep(0 if os.environ.get('DRY_RUN') else RECHECK_WAIT)
        t2 = now_utc(); fresh, e = recheck(games, hot, ids, t2, held); errs += e
        first = {r['k'] for r in rows if r['m'] > 0}
        again = pairs_for(fresh, t2); rows = [r for r in rows if r['k'].split('|')[0] not in hot] + again
        seen2 = [r for r in again if r['m'] > 0 and r['k'] in first]
        confirmed, check = split_trusted(seen2); skip = {r['k'] for r in seen2}
    now = now_utc()
    if not st.get('start') and n['books'] and (n['novig'] or n['kalshi']): st['start'] = iso(now)
    old = [e for e in st.get('log') or [] if e['mk'] == 'tot' or not {(e['lg'], e['a']['bk']), (e['lg'], e['b']['bk'])} & SKIP]
    pairs_since = st.get('pairsSince') or iso(now)
    log = update_log(to_pairs(old), confirmed, now)
    log = [e for e in log if parse_t(e['first']) > now - timedelta(days=60)][-15000:]

    hook = '' if not ALERTS_ON else 'dry' if os.environ.get('DRY_RUN') else (os.environ.get('DISCORD_WEBHOOK_ARB') or os.environ.get('DISCORD_WEBHOOK') or '').strip()
    sent = {k: v for k, v in (st.get('sent') or {}).items() if parse_t(v['st']) > now}; posted = 0
    for r in sorted(confirmed, key=lambda r: -r['m']):
        if r['sc'] != 'm' or r['m'] < ALERT_AT or parse_t(r['st']) < now + MIN_LEAD: continue
        mkt = market_of(r['k']); s = sent.get(mkt)      # one alert per market: the best pair comes first
        if s and r['m'] < s['m'] + 1 and now - parse_t(s['at']) < timedelta(hours=3): continue   # again only if it's a point better, or 3 hours on
        if hook and post(hook, alert_text(r)): sent[mkt] = {'m': r['m'], 'at': iso(now), 'st': r['st']}; posted += 1
    near = closest(rows, skip)
    out = {'updated': iso(now), 'hold': held, 'swapped': swapped, 'start': st.get('start'), 'days': TEST_DAYS, 'scans': (st.get('scans') or 0) + 1, 'games': len(games), 'read': n,
           'books': [*BOOKS.values(), *FEE], 'pairsSince': pairs_since, 'pairs': len({market_of(r['k']) for r in rows if r['sc'] == 'm'}), 'errors': errs[:12], 'dropped': dropped[:12], 'alerts': bool(hook), 'sentN': (st.get('sentN') or 0) + posted,
           'arbs': sorted(confirmed, key=lambda r: -r['m']), 'check': check, 'near': near, 'log': log, 'sent': sent, 'spreadsAt': scanned, 'spreads': spreads}
    json.dump(out, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f'{iso(now)}: {len(games)} games (books {n["books"]}, Novig {n["novig"]}, Kalshi {n["kalshi"]}), {len(rows)} pairs, {len(hot)} rechecked, '
          f'{len(confirmed)} arbs, {len(check)} too good, {posted} alerts, {len(errs)} errors, swapped {swapped}; best {near[0]["m"] if near else None}')
    for e in errs[:6] + dropped[:6]: print('  ', e)


def test():
    T = lambda loc, nick, ab, i: {'id': i, 'location': loc, 'display_name': nick, 'full_name': f'{loc} {nick}', 'abbr': ab}
    g = {'id': 'nba:1', 'lg': 'nba', 'st': parse_t('2026-12-18T00:30:00Z'), 'ta': T('Los Angeles', 'Lakers', 'LAL', 1), 'tb': T('Los Angeles', 'Clippers', 'LAC', 2), 'offers': []}
    assert side_of(g, 'Los Angeles C', 'LAC') == 'b' and side_of(g, 'Los Angeles L', 'LAL') == 'a' and side_of(g, 'Los Angeles', None) is None
    a, b = offer_us('FanDuel', 'tot', 'a', 220.5, -110), offer_ex('Novig', 'tot', 'b', 220.5, .46)
    assert abs(a['c'] - 110 / 210) < 1e-9 and abs(b['c'] - (.46 + .03 * .46 * .54)) < 1e-9
    g['offers'] = [a, b]; p = best_pairs(g)['tot', 'FanDuel~Novig']; r = row(g, 'tot', 'FanDuel~Novig', p, now_utc()); assert r['sc'] == 'm' and market_of(r['k']) == 'nba:1|tot'
    # stake the shares, and both results must return the same amount: 1u x (1 + margin)
    for o, l in ((a, r['a']), (b, r['b'])): assert abs(l['sh'] / o['c'] - (1 + p['m'] / 100)) < 2e-4
    O = lambda mk, sd, ln: offer_us('FanDuel', mk, sd, ln, -110)
    assert safe('tot', O('tot', 'a', 44.5), O('tot', 'b', 45.5)) and not safe('tot', O('tot', 'a', 45.5), O('tot', 'b', 44.5))
    assert safe('sp', O('sp', 'a', 4.5), O('sp', 'b', -3.5)) and not safe('sp', O('sp', 'a', 2.5), O('sp', 'b', -3.5))
    # brute force: every score, the pair never loses both, when safe() says so
    for la in (-3.5, -3, 2.5, 3, 3.5):
        for lb in (-3.5, -3, 2.5, 3, 3.5):
            lose = any((m + la < 0) and (-m + lb < 0) for m in range(-20, 21))
            if safe('sp', O('sp', 'a', la), O('sp', 'b', lb)): assert not lose
    acc = kalshi_rows([{'event_ticker': 'KXNBAGAME-26DEC17LALLAC', 'markets': [{'ticker': 'X-LAL', 'yes_sub_title': 'Los Angeles L', 'yes_ask_dollars': '0.4', 'no_ask_dollars': '0.62'}, {'ticker': 'X-LAC', 'yes_sub_title': 'Los Angeles C', 'yes_ask_dollars': '0.61', 'no_ask_dollars': '0.41'}]}], 'GAME', {})
    kalshi_rows([{'event_ticker': 'KXNBASPREAD-26DEC17LALLAC', 'markets': [{'ticker': 'X-LAC4', 'yes_sub_title': 'Los Angeles C wins by over 3.5 Points', 'yes_ask_dollars': '0.5', 'no_ask_dollars': '0.52'}]}], 'SPREAD', acc)
    ko = kalshi_offers(g, acc[match_kalshi(g, acc)])
    assert {(o['mk'], o['sd'], o['ln'], o['p']) for o in ko} >= {('ml', 'a', None, .4), ('ml', 'b', None, .61), ('sp', 'b', -3.5, .5), ('sp', 'a', 3.5, .52)}, ko
    m = {'id': 'x', 'lg': 'ncaab', 'ta': T('Miami (OH)', 'RedHawks', 'M-OH', 1), 'tb': T('Miami (FL)', 'Hurricanes', 'MIA', 2)}
    assert side_of(m, 'Miami (OH)', None) == 'a' and side_of(m, 'Miami (FL)', None) == 'b'
    assert score(T('Texas', 'Longhorns', 'TEX', 1), 'Texas A&M', 'TXAM') < score(T('Texas A&M', 'Aggies', 'TXAM', 1), 'Texas A&M', 'TXAM')
    assert is_ma(T('Boston College', 'Eagles', 'BC', 1)) and not is_ma(T('Duke', 'Blue Devils', 'DUKE', 1))
    raw = {'away_team_id': 1, 'home_team_id': 2, 'markets': {b: {'event': {'moneyline': [{'team_id': 1, 'odds': -102}]}} for b in ('75', '69')}}
    g2 = lambda **ml: {'id': 'nhl:1', 'lg': 'nhl', 'ta': g['ta'], 'tb': g['tb'], 'offers': [offer_us(b, 'ml', sd, None, v) for b, w in ml.items() for sd, v in zip('ab', w)] + [offer_us('Caesars', 'tot', 'a', 6.5, -110)]}
    h, sw = hold_swapped({1: g2(FanDuel=(-135, 115), Caesars=(118, -138), Fanatics=(-140, 118))}, {}, now_utc()); assert list(h) == ['nhl|Caesars'] and len(sw) == 1
    z = g2(FanDuel=(-105, -115), Caesars=(-102, -118)); apply_hold(z, h); assert {(o['bk'], o['mk']) for o in z['offers']} == {('FanDuel', 'ml'), ('Caesars', 'tot')}
    assert not hold_swapped({1: g2(FanDuel=(-110, -110), Caesars=(-105, -115), Fanatics=(-112, -108))}, {}, now_utc())[0]
    assert [o['bk'] for o in an_offers(dict(raw, lg='nhl'))] == ['FanDuel'] and len(an_offers(dict(raw, lg='nba'))) == 2
    # bad quotes: BetMGM's first-quarter total and 60-minute moneyline go; the good pair underneath survives
    q = [offer_us(b, 'tot', sd, ln, od) for b, ln, od in (('FanDuel', 220.5, -110), ('Caesars', 220.5, -108), ('BetMGM', 55.5, -120)) for sd in 'ab'] + [offer_ex('Novig', 'tot', 'b', 221.5, .46)]
    q += [offer_us('BetMGM', 'ml', 'a', None, 190), offer_us('BetMGM', 'ml', 'b', None, 135), offer_us('FanDuel', 'ml', 'a', None, 125), offer_us('FanDuel', 'ml', 'b', None, -145)]
    z = dict(g, offers=q); d = drop_bad_quotes(z); assert d == ['BetMGM ml', 'BetMGM tot 55.5'], d
    bp = best_pairs(z); top = max((v for k, v in bp.items() if k[0] == 'tot'), key=lambda v: v['m'])
    assert top['a']['bk'] == 'Caesars' and 0 < top['m'] < 3 and not [k for k in bp if k[0] == 'ml'] and len(bp) == 3
    R = lambda k, m: {'k': k, 'm': m, 'a': {'bk': k.split('|')[2].split('~')[0]}, 'b': {'bk': k.split('|')[2].split('~')[1]}}
    ok, ck = split_trusted([R('g|ml|Caesars~Novig', 9), R('g|ml|FanDuel~Novig', 2), R('g|ml|BetMGM~FanDuel', 1), R('g|tot|FanDuel~Novig', 2)])
    assert [x['k'] for x in ok] == ['g|ml|BetMGM~FanDuel', 'g|tot|FanDuel~Novig'] and len(ck) == 1
    assert to_pairs([{'k': 'nba:1|tot|m', 'a': r['a'], 'b': r['b']}])[0]['k'] == r['k']
    n = now_utc(); L = update_log([], [r], n); L = update_log(L, [r], n + timedelta(minutes=3)); assert len(L) == 1 and L[0]['n'] == 2
    L = update_log(L, [], n + timedelta(minutes=6)); assert not L[0]['open']; L = update_log(L, [r], n + timedelta(minutes=9)); assert len(L) == 1 and L[0]['open']
    L = update_log(L, [], n + timedelta(minutes=12)); L = update_log(L, [r], n + timedelta(minutes=60)); assert len(L) == 2
    print(alert_text(r)); print('all checks passed')


if __name__ == '__main__':
    test() if '--test' in sys.argv else run(sys.argv[1] if len(sys.argv) > 1 else 'arb.json')
