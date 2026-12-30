"""Discord alerts for college basketball bets (Aidan, Nov 29-30 2026: "send me an alert via discord if a new bet is profitable";
"bet without the experts for one unit and add another if they agree").

Every 5 minutes: the morning run's model line for every upcoming game (cbb-data/model_lines.json, the 50/50 blend of his model and
T-Rank) is compared with Action Network's opener (book 30) and consensus (book 15) as soon as they post. A model edge = 4+ points off the
opener or 5+ off the consensus, spread under 20 (the CBB Team Grades rule). ONE UNIT ON EVERY BET (Aidan, Dec 15 2026: "Can we
remove adding an extra unit if an analyst agrees, but still take note of it"): profitable CBB analysts (experts.json "cbb": Action Network,
plus SportsLine from his private sheet if SL_URL/SL_KEY are set) on the bet's side or against it are named in the alert and kept up to date in
the state, but never change the stake. One message per bet, no upgrades, only before tip-off. Each alert is
also kept in state.json "alerts" so the morning run can log and grade it. Bets are sized to WIN 1 unit; the alert shows the risk in
units at the best price. Units only on GitHub, no dollar amounts (Aidan, Nov 30 2026).
Run by .github/workflows/cbb-alerts.yml.

Totals (Aidan, Dec 15 2026: "Can I get discord alerts for Total edges: model v2 over/unders"): the picks are totals model v2's (the same
formula and 3-point rule as tools/totals/paper.py and the "Total edges" table on cbb-bets.html): 3+ points off the opening total (book 30),
December on, both teams 8+ games. 1 unit, and only while a book still has the opener's number or better at a price better than -115 (blind
test 2024-25 and 2025-26: 57.7% at the opener, 52.7% at the close). The older totals model's alerts stopped on Dec 4 2026. See totals_alerts().

usage: python3 tools/cbb_bet_alerts.py <state.json in> <state.json out>   (DRY_RUN=1 prints instead of posting)
       python3 tools/cbb_bet_alerts.py --test   posts one labelled test message with a live count of the analyst picks it can see"""
import csv, io, json, math, os, re, sys, time, unicodedata, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = timezone(timedelta(hours=-5))
AN_PICKS = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date={}'
AN_BOARD = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30&division=D1&date={}'   # full slate (the picks feed lists only games with AN picks)
PAGE = 'https://23aatrain.github.io/prop-card/cbb-bets.html'
ALIAS = {'app state': 'appalachian state', 'ul monroe': 'louisiana monroe', 'uconn': 'connecticut', 'umass': 'massachusetts',
         'unc greensboro': 'north carolina greensboro', 'uic': 'illinois chicago', 'ole miss': 'mississippi', 'pitt': 'pittsburgh',
         'uncw': 'north carolina wilmington', 'utsa': 'texas san antonio', 'utep': 'texas el paso', 'fiu': 'florida international'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('&', ' and ')
    s = re.sub(r'\s+', ' ', re.sub(r"[^a-z0-9 ]", ' ', re.sub(r"['’.]", '', s))).strip()
    s = ALIAS.get(s, s)
    return re.sub(r'\bsaint\b', 'st', re.sub(r'\bstate\b', 'st', s)).replace(' ', '')


def same(a, b):
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a == b or a.startswith(b) or b.startswith(a))


def team_is(t, name):
    # exact (normalized) names only, so 'Texas' never matches 'Texas State' or 'Texas Tech'
    x = norm(name)
    if not x or not t: return False
    fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
    school = fn[:-len(dn)] if dn and fn.endswith(dn) else ''
    return any(norm(v) == x for v in (t.get('location'), t.get('display_name'), t.get('full_name'), t.get('abbr'), t.get('short_name'), school))


# MASSACHUSETTS TEAMS: NOVIG ONLY (Aidan, Dec 1 2026: "Include them but I cannot bet them unless it is novig's line"): a game with one of
# the state's Division I teams is still a bet, spread or total, but only at Novig's line and price; no Novig price, no alert.
MA_TEAMS = {'bostoncollege', 'bostonuniversity', 'bostonu', 'harvard', 'northeastern', 'massachusetts', 'umass', 'umasslowell',
            'massachusettslowell', 'masslowell', 'holycross', 'merrimack', 'stonehill'}


def is_ma(*names):
    return any(re.sub(r'[^a-z0-9]', '', str(n or '').lower()) in MA_TEAMS for n in names)


def ma_game(g):
    for t in g.get('teams') or []:
        fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
        if is_ma(t.get('location'), dn, fn[:-len(dn)] if dn and fn.endswith(dn) else ''): return True
    return False


def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (cbb-alerts)'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read())
        except Exception:
            if i == 2: raise
            time.sleep(3)


def post(hook, text):
    if hook == 'dry':
        print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    req = urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'cbb-alerts (prop-card, 1.0)'})
    for i in range(3):
        try:
            urllib.request.urlopen(req, timeout=30).read(); return True
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(float(json.loads(e.read() or b'{}').get('retry_after', 2)) + .5); continue
            print('discord error', e.code); return False
        except Exception as e:
            print('discord error', e); time.sleep(2)
    return False


def expert_names():
    E = json.load(open(os.path.join(ROOT, 'experts.json'))).get('cbb') or {}
    ok = {k: {n for n, v in E.get(k, {}).items() if v.get('ok')} for k in ('an', 'sl')}
    users = {u: n for u, n in E.get('an_users', {}).items()}
    return ok, users


def ekey(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', s.lower())


def fetch_picks(now):
    """Profitable analysts' spread picks for today and tomorrow: (games, picks, sl_status)."""
    ok, users = expert_names()
    sl_status = 'not set up'
    slc = {'rows': 0, 'ncaab_spread': 0, 'kept_expert': 0, 'parsed': 0, 'game_found': 0}
    games, picks = [], []
    tot = []   # profitable analysts' full-game over/under picks: (game id, name, 'over' / 'under')
    px, tpx = {}, {}   # the number and price each analyst took: (game id, name) -> (line, odds); spreads in px, totals in tpx
    num = lambda v: None if v in (None, '') else float(v)
    for d in (0, 1):
        day = (now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d')
        try: j = get(AN_PICKS.format(day))
        except Exception as e: print('AN picks failed', day, e); continue
        for g in j.get('games') or []:
            games.append(g)
            T = {t['id']: t for t in g.get('teams') or []}
            for e in g.get('experts') or []:
                name = (e.get('name') or e.get('username') or '').strip(); u = str(e.get('username') or '').lower()
                k = users.get(u) or ekey(name)
                if k not in ok['an']: continue
                for p in e.get('picks') or []:
                    if (p.get('game_id') == g['id'] and not p.get('is_live') and p.get('type') in ('over', 'under') and p.get('period') in (None, 'game')
                            and not (g.get('start_time') and p.get('created_at') and p['created_at'] > g['start_time'])):
                        tot.append((g['id'], name + ' (AN)', p['type']))
                        tpx[(g['id'], name + ' (AN)')] = (num(p.get('value')), num(p.get('odds')))
                    if p.get('game_id') != g['id'] or p.get('is_live') or not str(p.get('type', '')).startswith('spread_'): continue
                    if p.get('period') and p['period'] != 'game': continue
                    if g.get('start_time') and p.get('created_at') and p['created_at'] > g['start_time']: continue
                    if T.get(p.get('side_id')):
                        picks.append((g['id'], name + ' (AN)', T[p['side_id']])); px[(g['id'], name + ' (AN)')] = (num(p.get('value')), num(p.get('odds')))
        # add the rest of the day's games, so SportsLine picks and model edges on games without AN picks can still be matched
        try:
            have = {g['id'] for g in games}; bj = get(AN_BOARD.format(day)); bg = bj.get('games') or []
            add = [g for g in bg if g.get('id') not in have and g.get('teams')]; games.extend(add)
            print('AN scoreboard', day, len(bg), 'games')
        except Exception as e: print('AN scoreboard failed', day, e)
    sl_url, sl_key = os.environ.get('SL_URL', '').strip(), os.environ.get('SL_KEY', '').strip()
    if sl_url and sl_key:
        try:
            j = get(sl_url + ('&' if '?' in sl_url else '?') + 'action=sl&key=' + urllib.parse.quote(sl_key))
            for p in j.get('picks') or []:
                slc['rows'] += 1
                if p.get('league') != 'ncaab': continue
                if re.sub(r'[^a-z]', '', str(p.get('market') or '').lower()) in ('overunder', 'total', 'totals'):
                    mt = re.match(r'^\s*(over|under)\s+(\d+(?:\.\d+)?)(?:\s+([+-]\d{3,}))?', p.get('pick') or '', re.I)
                    gt = mt and ekey(p.get('expert')) in ok['sl'] and next((g for g in games if any(team_is(t, p.get('away_nick')) for t in g['teams']) and any(team_is(t, p.get('home_nick')) for t in g['teams'])), None)
                    if gt:
                        tot.append((gt['id'], p['expert'] + ' (SL)', mt.group(1).lower())); tpx[(gt['id'], p['expert'] + ' (SL)')] = (num(mt.group(2)), num(mt.group(3)))
                    continue
                if p.get('market') != 'Point Spread': continue
                slc['ncaab_spread'] += 1
                if ekey(p.get('expert')) not in ok['sl']: continue
                slc['kept_expert'] += 1
                m = re.match(r'^(.*?)\s+([+-]\d+(?:\.\d+)?|PK)\s+([+-]\d{3,})$', p.get('pick') or '', re.I)
                if not m: continue
                slc['parsed'] += 1
                g = next((g for g in games if any(team_is(t, p.get('away_nick')) for t in g['teams']) and any(team_is(t, p.get('home_nick')) for t in g['teams'])), None)
                if g: slc['game_found'] += 1
                else: print('SL pick with no game:', p.get('away_nick'), '@', p.get('home_nick'))
                # pick labels are often abbreviated ("Montana St.", "N. Mex. St."): exact name first, then the looser match between this game's two teams
                side = g and (next((t for t in g['teams'] if team_is(t, m.group(1))), None)
                              or next((t for t in g['teams'] if any(same(t.get(k), m.group(1)) for k in ('location', 'short_name', 'abbr', 'full_name'))), None))
                if side:
                    picks.append((g['id'], p['expert'] + ' (SL)', side))
                    px[(g['id'], p['expert'] + ' (SL)')] = (0.0 if m.group(2).upper() == 'PK' else float(m.group(2)), float(m.group(3)))
            sl_status = 'ok'
        except Exception as e: print('SL picks failed', e); sl_status = f'failed ({type(e).__name__})'
    fetch_picks.sl_counts = slc
    fetch_picks.tot = tot
    fetch_picks.px, fetch_picks.tpx = px, tpx
    return games, picks, sl_status


BOOKS = {69: 'FanDuel', 75: 'BetMGM', 49: 'Caesars', 2988: 'Fanatics', 4620: 'theScore Bet'}   # the books on his NFL board (plus Novig and Kalshi below)
AN_LINES = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30,69,75,49,2988,4620&division=D1&periods=event&date={}'
KALSHI_URL = 'https://raw.githubusercontent.com/23aatrain/prop-card/kalshi-data/kalshi.json'   # refreshed every 10 min by kalshi.yml
NOVIG = 'https://api.novig.us/nbx/v1'


def american(p):
    return round(-100 * p / (1 - p)) if p >= 0.5 else round(100 * (1 - p) / p)


def names_of(t):
    fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
    school = fn[:-len(dn)] if dn and fn.endswith(dn) else ''
    return {norm(v) for v in (t.get('location'), dn, fn, t.get('short_name'), school) if v}


def score(t, name, code=None):
    # how well an exchange's team name fits one of the game's two teams (same idea as the Line Shop's nvScore)
    n = norm(re.sub(r'\bSt\.?$', 'State', str(name or '')).replace('St. ', 'State '))
    if (code and norm(t.get('abbr')) == norm(code)) or n in names_of(t) or norm(name) in names_of(t): return 1000
    best = max([min(len(x), len(n)) for x in names_of(t) if x and len(n) > 3 and (x.startswith(n) or n.startswith(x))] or [0])
    return best or (1 if team_is(t, name) else 0)


def team_for(g, name, code=None):
    sc = sorted(((score(t, name, code), i) for i, t in enumerate(g['teams'])), reverse=True)
    return g['teams'][sc[0][1]] if sc and sc[0][0] > 0 and (len(sc) < 2 or sc[0][0] > sc[1][0]) else None


def kalshi_offers(K, g, team):
    t0 = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')); best = None
    for x in (K or {}).get('games') or []:
        if x.get('league') != 'ncaab': continue
        try: dt = abs((datetime.fromisoformat(x['exp'].replace('Z', '+00:00')) - t0).total_seconds())
        except Exception: continue
        if dt > 30 * 3600: continue
        ents = list((x.get('teams') or {}).items()) or list({(r.get('code'), r.get('team')) for r in x.get('spread') or []})
        hit = {id(team_for(g, n, c)) for c, n in ents} - {id(None)}
        if len(hit) == 2 and (best is None or dt < best[0]): best = (dt, x)
    out = []
    for r in (best[1].get('spread') or []) if best else []:   # "X wins by over N": Yes = X -N, No = the other team +N
        mine = team_for(g, r.get('team'), r.get('code')) is team; p = r.get('ya') if mine else r.get('na')
        if p is None or not (0.02 < p < 0.98): continue
        out.append(dict(book='Kalshi', line=-r['strike'] if mine else r['strike'], odds=american(min(0.99, p + 0.07 * p * (1 - p)))))
    return out


def novig_offers(NL, g, team, ml=False):
    t0 = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')); ev = None
    for e in NL or []:
        try: dt = abs((datetime.fromisoformat(str(e.get('scheduledStart')).replace('Z', '+00:00')) - t0).total_seconds())
        except Exception: continue
        if dt > 3 * 3600: continue
        a, h = e.get('awayTeam') or {}, e.get('homeTeam') or {}
        if {id(team_for(g, a.get('displayName'), a.get('symbol'))), id(team_for(g, h.get('displayName'), h.get('symbol')))} - {id(None)} == {id(x) for x in g['teams']}: ev = e; break
    if not ev: return []
    m, st = get(f"{NOVIG}/event-details/{ev['eventId']}/markets"), get(f"{NOVIG}/event-details/{ev['eventId']}/markets/state")
    flat = [(mk.get('type'), o.get('description'), o.get('competitorId')) for mk in m.get('markets') or [] for o in mk.get('outcomes') or []]
    avail = ((st.get('outcomes') or {}).get('available')) or []
    if len(avail) != len(flat): return []
    comps = m.get('competitors') or {}; out = []
    if team in ('over', 'under'):   # game total: outcomes read "Over 150.5" / "Under 150.5"
        for (typ, desc, comp), ask in zip(flat, avail):
            mm = re.match(r'^\s*(over|under)\s+(\d+(?:\.\d+)?)', desc or '', re.I)
            if typ != 'TOTAL' or ask is None or not mm or mm.group(1).lower() != team or not (0 < float(ask) < 1): continue
            out.append(dict(book='Novig', line=float(mm.group(2)), odds=american(float(ask))))
        return out
    for (typ, desc, comp), ask in zip(flat, avail):
        if typ != ('MONEY' if ml else 'SPREAD') or ask is None: continue
        ask = float(ask); c = comps.get(comp) or comps.get(str(comp))
        if not (0 < ask < 1) or not c or team_for(g, c.get('name'), c.get('symbol') or c.get('shortName')) is not team: continue
        if ml: out.append(dict(book='Novig', odds=american(ask))); continue
        mm = re.search(r'([+-]?\d+(?:\.\d+)?)\s*$', desc or '')
        if mm: out.append(dict(book='Novig', line=float(mm.group(1)), odds=american(ask)))
    return out


def spread(g, book, side='home'):
    ev = ((g.get('markets') or {}).get(str(book)) or {}).get('event') or {}
    o = next((o for o in ev.get('spread') or [] if not o.get('is_live') and o.get('side') == side and o.get('value') is not None), None)
    return None if o is None else (float(o['value']), o.get('odds'))


def risk(to_win, odds):
    # stake needed to win `to_win` units at American odds
    return to_win * (abs(odds) / 100 if odds < 0 else 100 / odds)


def second_unit(edge, line, odds, open_line, better=1):
    """THE PROFITABILITY TEST for every unit, first and second (Aidan, Dec 2 2026: "Ok apply both rules", then "Only tell me to bet what
    you think is profitable"), judged at the number he'd get now: edge = model points at that number.
    7+ points: yes at any price (7+ went 199-143, 58.2%, against the close over six seasons, above break-even even at -120).
    Under 7: only 4+ at the opener's number or better (the opener backtest) AND a price better than -115 (5-7 point edges went 52.8%
    against the close, under the 53.5% break-even at -115). Returns (ok, reason when not ok). better=+1: higher line is better for us."""
    if edge >= 7 - 1e-9: return True, ''
    at_open = open_line is not None and (line - open_line) * better >= -1e-9
    if not at_open: return False, f"edge {edge:.1f} at a moved number; a second unit there needs 7+"
    if edge < 4 - 1e-9: return False, f"edge {edge:.1f}; a second unit needs 4+ at the opener"
    # the opener rule is for bets that were 4+ AT THE OPENER: a number that only got better because the market moved away from the
    # model (Dec 2 2026, California +1 after Utah went from +1.5 to -1.5) is a moved-number bet and needs 7+
    if edge - (line - open_line) * better < 4 - 1e-9: return False, f"edge {edge:.1f} only after the market moved against the model; needs 7+"
    if odds is None or implied(odds) >= implied(-115) - 1e-12: return False, f"price {int(odds) if odds is not None else '?':+} with edge {edge:.1f}; at -115 or worse a second unit needs 7+" if odds is not None else "no price; no second unit"
    return True, ''


def implied(odds):
    return -odds / (-odds + 100) if odds < 0 else 100 / (odds + 100)


def eq_line(o):
    # the offer as an equivalent line at -110: each point of spread is worth about 3% of cover chance near the middle in college hoops
    return o['line'] - (implied(o['odds']) - 110 / 210) / 0.03


def best_prices(g, team, side_is_an_home, K, NL):
    """Best price for one side: the best sportsbook number (FanDuel, BetMGM, Caesars, Fanatics, theScore Bet; best line, then price),
    then Novig's and Kalshi's price at that same number (or, if they don't list it, their nearest number). Same-number prices first,
    best price first; prices are only compared at the same number. Offers past -200 or +200 are skipped."""
    offs = [dict(book=nm, line=v[0], odds=v[1]) for b, nm in BOOKS.items() for v in [spread(g, b, 'home' if side_is_an_home else 'away')] if v and v[1] is not None]
    top = max(offs, key=lambda o: (o['line'], o['odds']), default=None)
    out = [top] if top else []
    for f, src in ((novig_offers, NL), (kalshi_offers, K)):
        try: ex = [o for o in f(src, g, team) if -200 <= o['odds'] <= 200]
        except Exception as e: print(f.__name__, 'failed', e); ex = []
        if not ex: continue
        if top is None: out.append(max(ex, key=lambda o: (-abs(o['odds'] + 110), o['line']))); continue
        same = [o for o in ex if abs(o['line'] - top['line']) < 1e-9]
        near = [o for o in ex if abs(o['line'] - top['line']) <= 1.5]
        if same or near: out.append(max(same, key=lambda o: o['odds']) if same else min(near, key=lambda o: (abs(o['line'] - top['line']), -o['odds'])))
    if top:
        same = sorted([o for o in out if abs(o['line'] - top['line']) < 1e-9], key=lambda o: -o['odds'])
        out = same + [o for o in out if abs(o['line'] - top['line']) >= 1e-9]
    return out


def main(sp, op):
    """Every 5 minutes (Aidan, Nov 30 2026: "bet without the experts for one unit and add another if they agree"):
    compare the morning run's model line for every upcoming game (cbb-data/model_lines.json) with Action Network's opener (book 30) and
    consensus (book 15) as soon as they post. Model edge = 4+ off the opener or 5+ off the consensus, spread under 20.
    1 unit on every bet; analysts are only noted (Dec 15 2026). One Discord message per new bet. Units only, no dollars."""
    hook = 'dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()
    try: state = json.load(open(sp))
    except Exception: state = {}
    state.setdefault('sent', {}); state.setdefault('alerts', [])
    now = datetime.now(timezone.utc)
    today = now.astimezone(ET).strftime('%Y-%m-%d')
    wk = (now - timedelta(days=7)).strftime('%Y-%m-%d')
    state['sent'] = {k: v for k, v in state['sent'].items() if (v.get('day') if isinstance(v, dict) else v) >= wk}
    state['alerts'] = [a for a in state['alerts'] if a.get('day', '') >= wk]
    # total bets live in their own list (the morning run reads "alerts" as spread bets); tools/totals/log.py logs and grades them
    state.setdefault('total_alerts', [])
    state['total_alerts'] += [a for a in state['alerts'] if a.get('market') == 'total']
    state['alerts'] = [a for a in state['alerts'] if a.get('market') != 'total']
    state['total_alerts'] = [a for a in state['total_alerts'] if a.get('day', '') >= (now - timedelta(days=21)).strftime('%Y-%m-%d')]
    if not hook:
        json.dump(state, open(op, 'w')); print('DISCORD_WEBHOOK secret is not set'); return
    try: ML = json.load(open(os.path.join(ROOT, 'cbb-data', 'model_lines.json')))
    except Exception:   # a job started before model_lines.json existed doesn't check it out; read it from the repo instead
        try: ML = get('https://raw.githubusercontent.com/23aatrain/prop-card/main/cbb-data/model_lines.json?t=' + str(int(time.time())))
        except Exception as e: print('model lines unavailable', e); ML = []
    ML = [m for m in ML if m.get('start') and datetime.fromisoformat(m['start']) > now]
    try: finals_alerts(state, now, hook)
    except Exception as e: print('finals check failed', repr(e))
    try: injury_alerts(state, now, hook, ML)
    except Exception as e: print('injury check failed', repr(e))
    try: injury_watch(state, now, ML)
    except Exception as e: print('injury watch failed', repr(e))
    if not ML:
        try: totals_alerts(state, now, hook, today, None, None)
        except Exception as e: print('totals check failed', repr(e))
        try: spread_v2_watch(state, now, None, ML, hook)
        except Exception as e: print('spread v2 check failed', repr(e))
        state['updated'] = now.isoformat()
        json.dump(state, open(op, 'w')); print('no upcoming model lines'); return
    games, picks, sl_status = fetch_picks(now)
    board = {}
    for d in (0, 1, 2):
        day = (now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d')
        try:
            for g in get(AN_LINES.format(day)).get('games') or []: board[g['id']] = g
        except Exception as e: print('AN lines failed', day, e)
    sent = 0; found = 0; K = NL = None
    for m in ML:
        g = None; flip = False
        for x in board.values():
            T = {t['id']: t for t in x.get('teams') or []}; h, a = T.get(x.get('home_team_id')), T.get(x.get('away_team_id'))
            if not h or not a: continue
            if team_is(h, m['home']) and team_is(a, m['away']): g = x; break
            if team_is(h, m['away']) and team_is(a, m['home']): g = x; flip = True; break
        if not g or g.get('status') not in (None, 'scheduled'): continue
        if g.get('start_time') and g['start_time'] <= now.strftime('%Y-%m-%dT%H:%M:%S'): continue
        sg = (lambda v: None if v is None else (-v[0] if flip else v[0], v[1]))
        model = -float(m['model_margin'])           # model home line (our home team)
        opn, cur = sg(spread(g, 30)), sg(spread(g, 15))
        kind = ln_ = None
        if opn and abs(opn[0]) < 20 and abs(model - opn[0]) >= 4: kind, ln_ = 'open', opn[0]
        elif cur and abs(cur[0]) < 20 and abs(model - cur[0]) >= 5: kind, ln_ = 'current', cur[0]
        # ANALYSTS ARE A NOTE, NOT A SECOND UNIT (Aidan, Dec 15 2026): no upgrades. A game already alerted only gets its analyst note
        # refreshed (who is with the bet, who is against), so the morning log can compare bets with and without analyst agreement.
        faded = None
        k0 = f"{m['date']}|{m['away']}|{m['home']}"
        if state['sent'].get(k0):
            a0 = next((a for a in reversed(state['alerts']) if a.get('date') == m['date'] and a.get('away') == m['away'] and a.get('home') == m['home']), None)
            on0 = [(n, t) for gid, n, t in picks if gid == g['id']]
            if a0 and on0: a0['with_'] = sorted({n for n, t in on0 if team_is(t, a0['side'])}); a0['against'] = sorted({n for n, t in on0 if not team_is(t, a0['side'])})
            continue
        if not kind: continue
        # NO NOVEMBER BETS (Aidan, Dec 1 2026): 4+ edges vs the opener lost in November in both seasons tested, so games in November
        # (ET date) get no alerts; model lines now use month weights (Torvik heavier in Nov-Dec and March, his model in Jan-Feb).
        if str(m.get('date', ''))[5:7] == '11': continue
        # NO TORVIK, NO BET (Dec 2 2026): without T-Rank the line is his model alone, which lost against openers and closes at every
        # edge size (4+ vs the opener 50.1%, 5+ 47.5%), so it is not a profitable bet
        if m.get('tv_line') is None: continue
        if faded:
            side_home = faded['side'] == m['home']
            if ((ln_ - model) if side_home else (model - ln_)) < 3: continue   # nowhere near a bet at the market number
        else:
            found += 1
            side_home = model < ln_
        side = m['home'] if side_home else m['away']
        if faded:   # only worth pricing if an analyst has now joined with nobody against
            on0 = [t for gid, n, t in picks if gid == g['id']]
            if not (any(team_is(t, side) for t in on0) and not any(not team_is(t, side) for t in on0)): continue
        T = {t['id']: t for t in g['teams']}
        side_team = T[g['away_team_id']] if (side_home == flip) else T[g['home_team_id']]
        if K is None:
            try: K = get(KALSHI_URL + '?t=' + str(int(time.time()) // 60))
            except Exception as e: print('kalshi failed', e); K = {}
        if NL is None:
            try: j = get(f'{NOVIG}/events/league-list?league=NCAAB'); NL = j if isinstance(j, list) else (j.get('events') or [])
            except Exception as e: print('novig failed', e); NL = []
        venues = best_prices(g, side_team, side_home != flip, K, NL)
        ma = is_ma(m.get('home'), m.get('away')) or ma_game(g)
        if ma:   # Massachusetts team: Novig's line only
            try: venues = sorted([o for o in novig_offers(NL, g, side_team) if -200 <= o['odds'] <= 200], key=lambda o: (-o['line'], -o['odds']))
            except Exception as e: print('novig failed', e); venues = []
            if not venues: continue
        bk = next((o for o in venues if o['book'] in BOOKS.values()), None)
        best = (bk['book'], bk['line'], bk['odds']) if bk else None
        if ma and venues: best = (venues[0]['book'], venues[0]['line'], venues[0]['odds'])
        op_s = None if not opn else (opn[0] if side_home else -opn[0])
        o0 = venues[0] if venues else None
        edge_b = None if o0 is None else o0['line'] - (model if side_home else -model)   # model's edge at the best number now
        # ONLY PROFITABLE BETS (Aidan, Dec 2 2026): no alert, first unit or upgrade, unless today's best number passes the test
        # (second_unit); with no price at his books yet, wait (checked again in 5 minutes)
        if o0 is None or abs(o0['line']) >= 20 or not second_unit(edge_b, o0['line'], o0['odds'], op_s)[0]: continue
        if faded: edge_now = edge_b
        on = [(n, t) for gid, n, t in picks if gid == g['id']]
        with_ = sorted({n for n, t in on if team_is(t, side)}); against = sorted({n for n, t in on if not team_is(t, side)})
        L = lambda v: 'PK' if v == 0 else f"{v:+g}"
        units, su_txt = 1, ''
        FP = getattr(fetch_picks, 'px', {}) or {}
        took_txt = lambda n: (lambda xl, xo: '' if xl is None else f" (took {L(xl)}{f' {int(xo):+d}' if xo is not None else ''})")(*FP.get((g['id'], n), (None, None)))
        key = f"{m['date']}|{m['away']}|{m['home']}"
        prev = state['sent'].get(key)
        prev_u = prev.get('units', 0) if isinstance(prev, dict) else (2 if prev else 0)
        if prev_u >= units: continue
        side_line = venues[0]['line'] if faded else (ln_ if side_home else -ln_)
        tip = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')).astimezone(ET).strftime('%a %-I:%M %p ET')
        head = 'UPGRADE: now to win 2 units' if prev_u else f"to win {units} unit{'s' if units > 1 else ''}"
        # where the game is (Aidan, Nov 30 2026: "make sure that the home team is actually home for each bet"); site comes from the
        # morning run's check of ESPN's flags against each team's regular home arenas
        at = ', '.join(x for x in (m.get('venue'), m.get('city')) if x) or 'venue not listed'
        st = m.get('site') or 'home'
        site_txt = {'home': f"At {at}: {m['home']} home court.",
                    'neutral': f"Neutral site: {at}. No home court.",
                    'host': f"Neutral site, but {at} is {m.get('host') or 'one team'}'s regular arena. The model gives no home court; check the crowd.",
                    'away_home': f"CHECK: ESPN lists {m['home']} at home, but {at} is {m['away']}'s arena. The model gives {m['away']} the home court.",
                    'check_home': f"CHECK: ESPN lists {m['home']} at home at {at}, where {m['home']} hasn't played home games before. The model gives {m['home']} full home court.",
                    'unknown': "CHECK: no venue listed for this game."}.get(st, f"At {at}.")
        if flip and not m.get('neutral'):
            site_txt += f" CHECK: Action Network lists {m['away']} as the home team."

        if ma: site_txt += " Massachusetts team: Novig only."
        # an upgrade asks for the ADDED unit only (Aidan, Dec 2 2026: "Both fixes"): he already has the first unit on
        add = units - prev_u if prev_u else units
        if faded:
            fl = faded.get('side_line'); fe = faded.get('edge')
            edge_txt = f"Model {m['home']} {L(round(model * 2) / 2)} vs today's best number {side} {L(venues[0]['line'])}: edge {edge_now:.1f} pts "
            fade_txt = ("The line has moved since the first alert" + (f" ({side} {L(fl)}, edge {fe:g})" if fl is not None and fe is not None else '')
                        + ", but the model still has a bet at today's number.\n")
        else:
            edge_txt = f"Model {m['home']} {L(round(model * 2) / 2)} vs the {'opener' if kind == 'open' else 'current line'} {L(ln_)}: edge {abs(model - ln_):.1f} pts "
            fade_txt = ''
        ms_ = model if side_home else -model
        a_ln = max(op_s, ms_ + 4) if op_s is not None else None; b_ln = ms_ + 7
        rule_txt = ("Only bet it at " + (f"{side} {L(a_ln)} or better at a price better than -115, or " if a_ln is not None and a_ln < b_ln else '')
                    + f"{side} {L(b_ln)} or better at any price: that is where the model has been profitable.\n")
        stake_txt = ((f"Add 1 unit: risk {risk(add, venues[0]['odds']):.2f}u to win {add}u at {venues[0]['book']}'s {int(venues[0]['odds']):+d} (your first unit stays as it is).\n") if prev_u
                     else (f"Risk {risk(units, venues[0]['odds']):.2f}u to win {units}u at {venues[0]['book']}'s {int(venues[0]['odds']):+d}.\n")) if venues else ''
        text = (f"**CBB bet ({head}): {side} {L(side_line)}** ({m['away']} {'vs' if m.get('neutral') else '@'} {m['home']}, {tip})\n"
                + edge_txt
                + f"(mine {L(m['mine_line'])}, TR {L(m['tv_line']) if m.get('tv_line') is not None else '-'}).\n"
                + ((f"Sat out last game (not in the model line since Dec 11 2026; check injury news): "
                    + '; '.join(f"{t}: {', '.join(n)}" for t, n in ((m['away'], m.get('away_out') or []), (m['home'], m.get('home_out') or [])) if n) + ".\n")
                   if (m.get('away_out') or m.get('home_out')) else '')
                + fade_txt + site_txt + "\n"
                + (("Best now: " + ' · '.join(f"{o['book']} {L(o['line'])} ({int(o['odds']):+d})" for o in venues) + f" (on {side}).\n"
                    + stake_txt + rule_txt) if venues else 'No price at your books yet.\n')
                + (f"Profitable analysts with it: {', '.join(n + took_txt(n) for n in with_)}." if with_
                   else 'No profitable analyst on it yet.')
                + (f" Against: {', '.join(against)}." if against else '') + su_txt + f" {PAGE}")
        # NO DISCORD FOR THIS RULE (Aidan, Dec 23 2026: "Only send discord messages for our new model with 4+ and v2"): the only CBB spread picks
        # sent are AAtrain's model picks (rule aat in spread_v2_watch). The bet is still saved in state "alerts", so the morning run logs and grades it as before.
        if SPREAD_BET_DISCORD is False or post(hook, text):
            state['sent'][key] = {'units': units, 'day': today}
            state['alerts'].append(dict(day=today, at=now.isoformat(), date=m['date'], time=m.get('time'), away=m['away'], home=m['home'], neutral=bool(m.get('neutral')),
                                        kind=(faded.get('kind') if faded else kind), side=side, side_line=side_line, book_home_line=ln_, model_home_line=round(model, 2),
                                        edge=round(edge_now if faded else abs(model - ln_), 1), faded=bool(faded),
                                        mine_line=m.get('mine_line'), tv_line=m.get('tv_line'), units=units, upgrade=bool(prev_u),
                                        best_book=best[0] if best else None, best_line=(best[1] if best else None), best_odds=(best[2] if best else None), site=st, venue=at,
                                        venues=[f"{o['book']} {L(o['line'])} ({int(o['odds']):+d})" for o in venues], with_=with_, against=against))
            sent += 1
    try: totals_alerts(state, now, hook, today, board, fetch_picks.tot)
    except Exception as e: print('totals check failed', repr(e))
    try: spread_v2_watch(state, now, board, ML, hook)
    except Exception as e: print('spread v2 check failed', repr(e))
    state['updated'] = now.isoformat()
    json.dump(state, open(op, 'w'))
    print(f'{len(ML)} upcoming model lines; {len(board)} games with lines; {found} model edges; {len(picks)} analyst picks; {sent} new spread bets saved (not sent)')


RAW = 'https://raw.githubusercontent.com/23aatrain/prop-card/main/'
V2_EDGE = 3.0


def total_of(g, book, side):
    ev = ((g.get('markets') or {}).get(str(book)) or {}).get('event') or {}
    o = next((o for o in ev.get('total') or [] if not o.get('is_live') and o.get('side') == side and o.get('value') is not None), None)
    return None if o is None else (float(o['value']), o.get('odds'))


def v2_pred(C, m, opn):
    """Totals model v2: predicted final total minus the opening total (same as v2_pred in tools/totals/paper.py)."""
    x = dict(m.get('v2') or {}); x['diff'] = (x['raw_total'] if x.get('raw_total') is not None else m['total']) - opn; x['open'] = opn
    return C['intercept'] + sum(c * ((x[f] if x.get(f) is not None else md) - mu) / sd
                                for f, c, mu, sd, md in zip(C['features'], C['coef'], C['mu'], C['sd'], C['median']))


def totals_alerts(state, now, hook, today, board, tot_picks):
    """Over/under bets from totals model v2 (Aidan, Dec 15 2026). One alert per game, to win 1 unit, the first time a v2 pick (3+ off the
    opening total) has one of his books or Novig at the opener's number or better at a price better than -115. A pick the tracker
    (cbb-data/paper_totals.json) already logged keeps its logged side, opener and number. Analysts are shown for information only: a second
    unit for them hasn't been tested with v2, so there are no upgrades."""
    v = '?t=' + str(int(time.time()) // 60)
    MT = get(RAW + 'cbb-data/model_totals.json' + v)
    try: C = json.load(open(os.path.join(ROOT, 'tools', 'totals', 'v2_coef.json')))
    except Exception: C = get(RAW + 'tools/totals/v2_coef.json' + v)
    try: LOG = {b['key']: b for b in get(RAW + 'cbb-data/paper_totals.json' + v).get('bets') or [] if not b.get('result')}
    except Exception as e: print('paper totals unavailable', e); LOG = {}
    rows = [m for m in MT.get('games') or [] if m.get('start') and datetime.fromisoformat(m['start'].replace('Z', '+00:00')) > now and str(m.get('date', ''))[5:7] != '11']
    if board is None:
        board = {}
        for d in (0, 1, 2):
            try:
                for g in get(AN_LINES.format((now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d'))).get('games') or []: board[g['id']] = g
            except Exception as e: print('AN lines failed', e)
    if tot_picks is None:
        fetch_picks(now); tot_picks = fetch_picks.tot
    opened = found = moved = sent = 0; NLT = None
    for m in rows:
        g = None
        for x in board.values():
            T = {t['id']: t for t in x.get('teams') or []}; h, a = T.get(x.get('home_team_id')), T.get(x.get('away_team_id'))
            if h and a and ((team_is(h, m['home']) and team_is(a, m['away'])) or (team_is(h, m['away']) and team_is(a, m['home']))): g = x; break
        if not g or g.get('status') not in (None, 'scheduled'): continue
        if g.get('start_time') and g['start_time'] <= now.strftime('%Y-%m-%dT%H:%M:%S'): continue
        gk = f"{m['date']}|{m['away']}|{m['home']}"; key = gk + '|total'
        o30 = total_of(g, 30, 'over'); lg = LOG.get(gk)
        if o30: opened += 1
        if lg: side, opn, mt, edge = lg['side'].lower(), float(lg['line']), float(lg['model_total']), float(lg['edge'])
        else:
            if not o30 or not m.get('ok') or not m.get('v2'): continue
            opn = o30[0]; pr = v2_pred(C, m, opn)
            if abs(pr) < V2_EDGE: continue
            side, mt, edge = ('over' if pr > 0 else 'under'), opn + pr, abs(pr)
        found += 1
        if key in state['sent']: continue
        sg = 1 if side == 'over' else -1
        ma = is_ma(m.get('home'), m.get('away')) or ma_game(g)   # Massachusetts team: Novig's total only
        offs = [] if ma else [dict(book=nm, line=t[0], odds=t[1]) for b, nm in BOOKS.items() for t in [total_of(g, b, side)] if t and t[1] is not None and -200 <= t[1] <= 200]
        offs = [o for i, o in enumerate(offs) if o['book'] not in {z['book'] for z in offs[:i]}]
        n_all = len(offs)
        offs = [o for o in offs if o['book'] != 'Fanatics']   # Fanatics' totals lag in Action Network's feed (Aidan, Dec 1 2026: "Fanatics was lagging")
        rank = lambda o: (o['line'] * sg, -o['odds'])
        try:
            if NLT is None: j = get(f'{NOVIG}/events/league-list?league=NCAAB'); NLT = j if isinstance(j, list) else (j.get('events') or [])
            nv = [o for o in novig_offers(NLT, g, side) if -135 <= o['odds'] <= 135]   # near-even prices only: far-off alternate totals are thin
            if offs and not ma:   # Novig lists many alternate totals: take its price at the best book's number, or its nearest one
                top = min(offs, key=rank)['line']
                nv = sorted((o for o in nv if abs(o['line'] - top) <= 1.5), key=lambda o: (abs(o['line'] - top), -o['odds']))[:1]
            offs += nv
        except Exception as e: print('novig totals failed', e)
        offs = sorted(offs, key=rank)
        # ONLY PROFITABLE BETS: the opener's number or better at a price better than -115
        reach = [o for o in offs if (o['line'] - opn) * sg <= 1e-9 and implied(o['odds']) < implied(-115) - 1e-12]
        # one book still at the old number while the rest (and the consensus) have moved is usually a stale feed, not a bettable line
        cons = total_of(g, 15, side)
        stale = not ma and len(reach) == 1 and n_all >= 3 and not (cons and (cons[0] - opn) * sg <= 0.5 + 1e-9)
        if not reach or stale: moved += 1; continue
        best = reach[0]
        on = [(n, t) for gid, n, t in tot_picks or [] if gid == g['id']]
        with_ = sorted({n for n, t in on if t == side}); against = sorted({n for n, t in on if t != side})
        tip = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')).astimezone(ET).strftime('%a %-I:%M %p ET')
        text = (f"**CBB total (to win 1 unit): {side.capitalize()} {best['line']:g}** ({m['away']} {'vs' if m.get('neutral') else '@'} {m['home']}, {tip})\n"
                f"Totals model v2 {mt:.1f} vs the opener {opn:g}: edge {edge:.1f} pts.\n"
                + 'Best now: ' + ' · '.join(f"{o['book']} {o['line']:g} ({int(o['odds']):+d})" for o in offs[:5]) + ('' if not cons else f" · market {cons[0]:g}") + '.\n'
                f"Risk {risk(1, best['odds']):.2f}u to win 1u at {best['book']}'s {int(best['odds']):+d}.\n"
                f"Only bet it at {opn:g} or {'lower' if side == 'over' else 'higher'} at a price better than -115: past the opener the edge is mostly gone."
                + (' Massachusetts team: Novig only.' if ma else '')
                + (f"\nProfitable analysts with it: {', '.join(with_)}." if with_ else '') + (f"\nAgainst: {', '.join(against)}." if against else '') + f"\n{PAGE}")
        if post(hook, text):
            state['sent'][key] = {'units': 1, 'day': today}
            state.setdefault('total_alerts', []).append(dict(market='total', model='v2', an_id=g['id'], start=g.get('start_time'), day=today, at=now.isoformat(), date=m['date'], away=m['away'], home=m['home'],
                                        neutral=bool(m.get('neutral')), kind='open', side=side.capitalize(), side_line=best['line'], open_total=opn, model_total=round(mt, 1), edge=round(edge, 1),
                                        units=1, upgrade=False, best_book=best['book'], best_line=best['line'], best_odds=best['odds'],
                                        venues=[f"{o['book']} {o['line']:g} ({int(o['odds']):+d})" for o in offs], with_=with_, against=against))
            sent += 1
    state['totals_v2'] = dict(games=len(rows), with_opener=opened, picks=found, not_bettable=moved)   # last check, to see that it runs
    print(f'totals v2: {len(rows)} upcoming games; {opened} with an opener; {found} picks; {moved} not at a bettable number; {sent} alerts sent')


SPREAD_BET_DISCORD = False   # current model's own spread bets: saved and graded, not sent (Dec 23 2026)
SPREAD_CAP = 20         # opening spreads under 20 only (Aidan, Dec 23 2026: "I thought we only bet spreads of less the 20?")
SPREAD_CUR_EDGE = 4.0   # the current model alone: points off the opener, the same 4+ as the old bet rule
AAT_EDGE = 3.0          # AAtrain's model: the current model's points off the opener, on v3's side
AAT_BT = 'backtest 149-97 (60.6%) in 2024-25 and 2025-26 with stand-in ratings for the team-ratings half; 13-5 at the opener Dec 1-22, 2026'


# MONEYLINE INSTEAD OF A SMALL SPREAD (Aidan, Dec 30 2026: "For spread bets of these numbers can you suggest what to look for at the moneyline
# while sending discord messages?"). Share of games the favorite wins by exactly 1, 2 and 3: 27,507 games, 2021-22 to Dec 2026, close spreads
# (closing lines within a point of -1.5 to -3.5; steady from line to line). Information only: the spread is still what is tracked and graded.
WIN_BY, ML_MAX = {1: .029, 2: .041, 3: .043}, 3.5


def ml_cutoff(line, odds):
    """Break-even win rate of the moneyline that is worth the same as this spread and price; None when the spread is 0 or over 3.5."""
    n = abs(line)
    if not 0 < n <= ML_MAX: return None
    push = WIN_BY.get(int(n), 0) if n == int(n) else 0
    gap = sum(v for k, v in WIN_BY.items() if k < n)
    p = implied(odds) * (1 - push)
    return p + push + gap if line < 0 else p - gap


def ml_offers(g, an_side, NL, novig_only):
    """Moneylines for one side at his books (Fanatics left out, its feed lags) and Novig, best price first."""
    tid = g['home_team_id'] if an_side == 'home' else g['away_team_id']; out = []
    for b, nm in ({} if novig_only else BOOKS).items():
        ev = ((g.get('markets') or {}).get(str(b)) or {}).get('event') or {}
        o = next((o for o in ev.get('moneyline') or [] if nm != 'Fanatics' and not o.get('is_live') and abs(o.get('odds') or 0) >= 100
                  and (o.get('team_id') == tid if o.get('team_id') is not None else o.get('side') == an_side)), None)
        if o: out.append(dict(book=nm, odds=o['odds']))
    try: out += novig_offers(NL, g, next(t for t in g['teams'] if t['id'] == tid), ml=True)[:1]
    except Exception as e: print('novig moneyline failed', e)
    return sorted(out, key=lambda o: implied(o['odds']))


def ml_note(g, an_side, side, line, odds, NL, novig_only=False):
    """The moneyline line of a small-spread message ('' when it doesn't apply). A price 8+ points of win rate from the cutoff is left out:
    the feed sometimes puts a moneyline on the wrong team."""
    c = ml_cutoff(line, odds)
    if c is None: return ''
    ok = [o for o in ml_offers(g, an_side, NL, novig_only) if abs(implied(o['odds']) - c) <= .08]
    # rounded toward the bettor, so the number shown is never past break-even
    cut = -int(100 * c / (1 - c)) if c > 100 / 201 else max(100, math.ceil(100 * (1 - c) / c - 1e-9))
    txt = f"Moneyline: take {side} ML instead of the spread at {cut:+d} or better. "
    if not ok: return txt + 'No moneyline price found, check Novig first.\n'
    good = implied(ok[0]['odds']) <= implied(cut) + 1e-12
    return (txt + 'Now: ' + ' · '.join(f"{o['book']} {int(o['odds']):+d}" for o in ok[:4])
            + (f". **ML at {ok[0]['book']} is the better price.**\n" if good else '. The spread is the better price.\n'))


def spread_v2_watch(state, now, board, ML=(), hook=''):
    """CBB SPREAD TRACKERS, PAPER ONLY (Aidan, Dec 23 2026). Four rules, each pick saved once per rule in state "spread_v2" (field "rule") for
    tools/spreads/paper.py to log and grade. All are opening-line rules:
      aat    AAtrain's model ("Can we call this AAtrain's model?"): spread model v3 expects 1+ point of movement toward a side AND the current
             team-ratings model (model_lines.json) is 3+ points off the opener on that side, opening spread under 20. The only CBB spread picks
             sent to Discord, and the list on Future edges.
      v3     every v3 pick, spread under 20
      v2     every pick of the older spread model v2, any spread
      cur4   the current model alone, 4+ off the opener, spread under 20, no November, TeamRankings line present
    A pick counts the first time its rule passes AND one of his books or Novig has the opener's number or better at a price better than -115
    (the bettable-only rule of totals v2; Fanatics left out, its feed lags; Massachusetts teams Novig only)."""
    v = '?t=' + str(int(time.time()) // 60)
    MS = get(RAW + 'cbb-data/model_spreads.json' + v); C2 = get(RAW + 'tools/spreads/v2_coef.json' + v); C3 = get(RAW + 'tools/spreads/v3_coef.json' + v)
    state.setdefault('spread_v2', [])
    state['spread_v2'] = [a for a in state['spread_v2'] if a.get('day', '') >= (now - timedelta(days=21)).strftime('%Y-%m-%d')]
    state['spread_v2'] = [a for a in state['spread_v2'] if a.get('rule', 'v2') in ('aat', 'v3', 'v2', 'cur4')]   # 'both' and 'both4' ended Dec 23 2026
    have = {a['key'] for a in state['spread_v2']}
    gid = lambda m: (m['date'], frozenset((norm(m['home']), norm(m['away']))))
    up = lambda m: bool(m.get('start')) and datetime.fromisoformat(m['start'].replace('Z', '+00:00')) > now
    V = {gid(m): m for m in MS.get('games') or [] if m.get('ok') and up(m)}; K = {gid(m): m for m in ML or [] if up(m)}
    if board is None:
        board = {}
        for d in (0, 1, 2):
            try:
                for g in get(AN_LINES.format((now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d'))).get('games') or []: board[g['id']] = g
            except Exception as e: print('AN lines failed', e)
    opened = 0; found = {}; moved = new = sent = 0; NL = None
    for k in sorted(set(V) | set(K), key=lambda k: (k[0], sorted(k[1]))):
        m = V.get(k) or K[k]; c = K.get(k); g = None; flip = False
        for x in board.values():
            T = {t['id']: t for t in x.get('teams') or []}; h, a = T.get(x.get('home_team_id')), T.get(x.get('away_team_id'))
            if not h or not a: continue
            if team_is(h, m['home']) and team_is(a, m['away']): g = x; break
            if team_is(h, m['away']) and team_is(a, m['home']): g = x; flip = True; break
        if not g or g.get('status') not in (None, 'scheduled'): continue
        if g.get('start_time') and g['start_time'] <= now.strftime('%Y-%m-%dT%H:%M:%S'): continue
        o30, cons = spread(g, 30), spread(g, 15)
        if not o30: continue
        opened += 1; opn = -o30[0] if flip else o30[0]        # our home team's opening line
        cur = None if not cons else (-cons[0] if flip else cons[0])
        if cur is not None and abs(cur - opn) > 12: continue   # a feed error, not a line move
        need = float(MS.get('edge') or 1)                      # points of movement expected toward our home team; under the bar = no pick
        p2, p3 = (v2_spread_pred(c_, m['v2'], opn) if k in V else 0.0 for c_ in (C2, C3))
        if abs(p2) < need: p2 = 0.0
        if abs(p3) < need or abs(opn) >= SPREAD_CAP: p3 = 0.0
        cl = None if c is None else -float(c['model_margin']) * (1 if norm(c['home']) == norm(m['home']) else -1)   # current model's line for our home team
        cd = None if cl is None else opn - cl                  # + = the current model likes our home team at the opener
        rules = []
        if p2: rules.append(('v2', p2 > 0))
        if p3:
            rules.append(('v3', p3 > 0))
            if cd is not None and cd * (1 if p3 > 0 else -1) >= AAT_EDGE and c.get('tv_line') is not None: rules.append(('aat', p3 > 0))
        if cd is not None and abs(cd) >= SPREAD_CUR_EDGE and abs(opn) < SPREAD_CAP and c.get('tv_line') is not None and k[0][5:7] != '11': rules.append(('cur4', cd > 0))
        for r, _ in rules: found[r] = found.get(r, 0) + 1
        gk = f"{m['date']}|{m['away']}|{m['home']}"; rk = lambda r: gk if r == 'v2' else gk + '|' + r
        rules = [(r, s) for r, s in rules if rk(r) not in have]
        for side_home in sorted({s for _, s in rules}):
            op_s = opn if side_home else -opn; cur_s = None if cur is None else (cur if side_home else -cur)
            an_side = 'home' if side_home != flip else 'away'
            T = {t['id']: t for t in g['teams']}; team = T[g['home_team_id'] if an_side == 'home' else g['away_team_id']]
            ma = is_ma(m['home'], m['away']) or ma_game(g)     # Massachusetts team: Novig only
            offs = [] if ma else [dict(book=nm, line=s[0], odds=s[1]) for b, nm in BOOKS.items() if nm != 'Fanatics' for s in [spread(g, b, an_side)] if s and s[1] is not None and -200 <= s[1] <= 200]
            offs = [o for i, o in enumerate(offs) if o['book'] not in {z['book'] for z in offs[:i]}]
            n_all = len(offs)
            try:
                if NL is None: j = get(f'{NOVIG}/events/league-list?league=NCAAB'); NL = j if isinstance(j, list) else (j.get('events') or [])
                top = max((o['line'] for o in offs), default=op_s)
                offs += sorted((o for o in novig_offers(NL, g, team) if -135 <= o['odds'] <= 135 and abs(o['line'] - top) <= 1.5), key=lambda o: (abs(o['line'] - top), -o['odds']))[:1]
            except Exception as e: print('novig spreads failed', e)
            offs.sort(key=lambda o: (-o['line'], -o['odds']))
            reach = [o for o in offs if o['line'] >= op_s - 1e-9 and implied(o['odds']) < implied(-115) - 1e-12]
            stale = not ma and len(reach) == 1 and n_all >= 3 and not (cur_s is not None and cur_s >= op_s - 0.5 - 1e-9)   # one book behind the rest is usually an old feed
            if not reach or stale: moved += 1; continue
            b = reach[0]; side, sg = (m['home'], 1) if side_home else (m['away'], -1)
            ca = None if cl is None else round(cl * sg, 1)
            for r in [r for r, s in rules if s == side_home]:
                x = dict(key=rk(r), rule=r, day=now.astimezone(ET).strftime('%Y-%m-%d'), at=now.isoformat(), date=m['date'], start=m['start'], away=m['away'], home=m['home'], neutral=bool(m.get('neutral')),
                         an_id=g['id'], an_side=an_side, side=side, line=b['line'], odds=b['odds'], book=b['book'], open_line=op_s, consensus=cur_s,
                         model_line=ca if r == 'cur4' else round(op_s - abs(p2 if r == 'v2' else p3), 1), edge=round(abs(cd if r == 'cur4' else p2 if r == 'v2' else p3), 2))
                if ca is not None: x['cur_line'] = ca; x['agree'] = int(op_s - ca > 0)
                if r == 'aat':
                    L = lambda z: 'PK' if z == 0 else f"{z:+g}"
                    tip = datetime.fromisoformat(m['start'].replace('Z', '+00:00')).astimezone(ET).strftime('%a %-I:%M %p ET')
                    try: ml_txt = ml_note(g, an_side, side, b['line'], b['odds'], NL, ma)
                    except Exception as e: print('moneyline note failed', repr(e)); ml_txt = ''
                    text = (f"**AAtrain's model, CBB spread (paper test): {side} {L(b['line'])}** ({m['away']} {'vs' if m.get('neutral') else '@'} {m['home']}, {tip})\n"
                            f"Opener {side} {L(op_s)}. v3 expects a close near {L(x['model_line'])}. Team ratings say {L(ca)}: {op_s - ca:.1f} pts off the opener.\n"
                            + 'Best now: ' + ' · '.join(f"{o['book']} {L(o['line'])} ({int(o['odds']):+d})" for o in offs[:5]) + ('' if cur_s is None else f" · market {L(cur_s)}") + '.\n'
                            f"Tracked at {b['book']} {L(b['line'])} ({int(b['odds']):+d}). Counts only at {L(op_s)} or better at a price better than -115."
                            + (' Massachusetts team: Novig only.' if ma else '') + '\n' + ml_txt + f"Not a proven bet yet ({AAT_BT}).\n{PAGE}")
                    if not hook or not post(hook, text): continue   # tracked only once it was sent; tried again in 5 minutes
                    sent += 1
                state['spread_v2'].append(x); have.add(x['key']); new += 1
    state['spread_v2_check'] = dict(games=len(set(V) | set(K)), with_opener=opened, picks=found, not_bettable=moved)
    print(f'spread trackers (paper): {len(set(V) | set(K))} games; {opened} with an opener; {found} picks; {moved} sides not bettable; {new} new; {sent} sent')


def v2_spread_pred(C, m, opn):
    """Points the home side is expected to gain by the close, v2 or v3 (same as predict() in tools/spreads/model.py)."""
    x = [-opn if k == 'open' else m['p_' + k] + opn if 'p_' + k in m else m[k] for k in C['features']]
    return C['intercept'] + sum(c * (a - mu) / sd for c, a, mu, sd in zip(C['coef'], x, C['mu'], C['sd']))


CARD_FEED = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vSXQQk4TmSsldUFqSnaoP-WppcKUHqd9AJiQ1DCLYUNVw2NBR4HBTYd1rXyYvJIfcDmagjsgQKlfhMN/pub?gid=0&single=true&output=csv'
CARD_PAGE = 'https://23aatrain.github.io/prop-card/cbb.html'


def half_result(b, g, key, done, now, hook):
    """How a first-half total on his card did, once the first half is over."""
    from cbb_halves import half_points
    pts = half_points(g.get('status'), g.get('boxscore') or {})
    if pts is None: return 0
    try: line = float(str(b.get('line') or ''))
    except ValueError: return 0
    d = (pts - line) * (-1 if re.search(r'under', (b.get('side') or '') + ' ' + b['bet'], re.I) else 1); T = {t['id']: t for t in g['teams']}
    mu = re.search(r'risk\s+([\d.]+)\s*u\s+to\s+win\s+([\d.]+)\s*u', b.get('note') or '', re.I); rk, wn = (float(mu.group(1)), float(mu.group(2))) if mu else (1.1, 1.0)
    text = (f"**1ST HALF OVER: {T[g['away_team_id']].get('location')} @ {T[g['home_team_id']].get('location')}, {pts} points**\n"
            f"{'✅' if d > 0 else '❌' if d < 0 else '➖'} **{b['bet']}** ({' '.join(x for x in (b.get('book'), b.get('odds')) if x)}): **{'WON' if d > 0 else 'LOST' if d < 0 else 'PUSH'}**, "
            f"{f'+{wn:.2f}u' if d > 0 else f'-{rk:.2f}u' if d < 0 else '0u'}. {CARD_PAGE}")
    if post(hook, text): done[key] = now.strftime('%Y-%m-%d'); return 1
    return 0


def finals_alerts(state, now, hook):
    """Final scores for the bets on his CBB bet card (Aidan, Dec 1 2026: "turn on alerts for final scores through discord").
    Reads the card's published sheet; when a bet's game is final on Action Network's scoreboard, posts the score and how the bet did,
    once per bet. Bets with the card's bell turned off, bets the sheet already shows a result for, and parlays are skipped. Units only."""
    req = urllib.request.Request(CARD_FEED + '&t=' + str(int(time.time())), headers={'User-Agent': 'Mozilla/5.0 (cbb-alerts)'})
    with urllib.request.urlopen(req, timeout=40) as r: rows = list(csv.reader(io.StringIO(r.read().decode('utf-8'))))
    if not rows: return
    hd = [c.strip() for c in rows[0]]
    bets = [dict(zip(hd, [c.strip() for c in r])) for r in rows[1:]]
    bets = [b for b in bets if b.get('bet') and not b.get('result') and (b.get('alerts') or '').lower() != 'off' and re.fullmatch(r'\d{8}', b.get('date') or '')
            and (b.get('type') or '').lower() in ('spread', 'total', 'moneyline', '1h total')]
    done = state.setdefault('finals', {})
    cut = (now - timedelta(days=10)).strftime('%Y%m%d')
    for k in [k for k in done if k[:8] < cut]: del done[k]
    lo = (now.astimezone(ET) - timedelta(days=3)).strftime('%Y%m%d')
    boards, sent = {}, 0
    for b in bets:
        key = '|'.join([b['date'], b.get('matchup', ''), b['bet'], b.get('book', ''), b.get('odds', '')])
        if key in done or b['date'] < lo or b['date'] > now.astimezone(ET).strftime('%Y%m%d'): continue
        if b['date'] not in boards:
            try: boards[b['date']] = get(AN_BOARD.format(b['date'])).get('games') or []
            except Exception as e: print('finals: scoreboard failed', b['date'], e); boards[b['date']] = []
        g = None
        for x in boards[b['date']]:
            T = {t['id']: t for t in x.get('teams') or []}; h, a = T.get(x.get('home_team_id')), T.get(x.get('away_team_id'))
            if h and a and ((team_is(h, b.get('home')) and team_is(a, b.get('away'))) or (team_is(h, b.get('away')) and team_is(a, b.get('home')))): g = x; break
        if g and b['type'].lower() == '1h total':   # first-half total: graded at halftime (Dec 23 2026)
            try: sent += half_result(b, g, key, done, now, hook)
            except Exception as e: print('1H result failed', b.get('bet'), repr(e))
            continue
        if g and g.get('status') == 'inprogress':
            try: sent += clutch_alert(b, g, key, state, now, hook)
            except Exception as e: print('clutch check failed', b.get('bet'), repr(e))
            continue
        if not g or g.get('status') != 'complete': continue
        bx = g.get('boxscore') or {}; hp, ap = bx.get('total_home_points'), bx.get('total_away_points')
        if hp is None or ap is None: continue
        T = {t['id']: t for t in g['teams']}; h, a = T[g['home_team_id']], T[g['away_team_id']]
        typ = b['type'].lower(); under = bool(re.search(r'under', (b.get('side') or '') + ' ' + b['bet'], re.I))
        try: line = float(str(b.get('line') or '').replace('PK', '0').replace('pk', '0'))
        except ValueError: line = None
        if typ == 'total':
            if line is None: continue
            d = (hp + ap - line) * (-1 if under else 1); how = f"{hp + ap} points against {line:g}"
        else:
            side_home = team_is(h, b.get('side')) or (not team_is(a, b.get('side')) and same(h.get('location'), b.get('side')))
            if not side_home and not (team_is(a, b.get('side')) or same(a.get('location'), b.get('side'))): continue
            m = (hp - ap) if side_home else (ap - hp)
            if typ == 'spread':
                if line is None: continue
                d = m + line; how = f"{'won' if m > 0 else 'lost'} by {abs(m)}" if m else 'tied'
            else: d = m; how = f"{'won' if m > 0 else 'lost'} by {abs(m)}"
        res = 'WON' if d > 0 else 'LOST' if d < 0 else 'PUSH'
        mu = re.search(r'risk\s+([\d.]+)\s*u\s+to\s+win\s+([\d.]+)\s*u', b.get('note') or '', re.I)
        rk, wn = (float(mu.group(1)), float(mu.group(2))) if mu else (1.1, 1.0)
        units = f"+{wn:.2f}u" if d > 0 else f"-{rk:.2f}u" if d < 0 else '0u'
        w, l = (a, h) if ap > hp else (h, a)
        text = (f"**FINAL: {w.get('location')} {max(hp, ap)}, {l.get('location')} {min(hp, ap)}**\n"
                f"{'✅' if d > 0 else '❌' if d < 0 else '➖'} **{b['bet']}** ({' '.join(x for x in (b.get('book'), b.get('odds')) if x)}): **{res}**, {units}"
                + (f" ({how})" if typ == 'total' else f" ({b.get('side')} {how})") + f". {CARD_PAGE}")
        if post(hook, text): done[key] = now.strftime('%Y-%m-%d'); sent += 1
    print(f'finals: {len(bets)} open card bets; {sent} final alerts sent')


# PREGAME INJURY CHECK (Aidan, Dec 14 2026: said yes to an injury check about an hour before tip for games on his CBB card). Information
# only: it never moves the model's line. Covers' injury page is the source (ESPN's college feed comes back empty); regulars come from
# cbb-data/rotations.json (3+ games, 20+ minutes a game).
COVERS_INJ = 'https://www.covers.com/sport/basketball/ncaab/injuries'
INJ_BEFORE, INJ_EVERY = 75, 14   # minutes before tip to start checking; minutes between looks at the page


def person(s):
    s = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', unicodedata.normalize('NFKD', str(s or '').lower().replace('-', ' ').replace('.', '')))
    return re.sub(r'[^a-z]', '', s)


def parse_covers(page):
    """{normalized 'school nickname': [(normalized player, status, reason)]} from the page's team and player links, whatever the layout."""
    out, team, cur = {}, None, None
    page = re.sub(r'<(script|style)\b.*?</\1>', ' ', page, flags=re.S | re.I)
    for m in re.finditer(r'/ncaab/teams/main/([^"/?#\s<>]+)|/ncaab/players/\d+/([a-z0-9-]+)|\b(Out|Doubtful|Questionable|Probable|Day-to-Day|Game Time Decision)\s*-\s*([A-Za-z /]{2,40})', page, re.I):
        if m.group(1): team = norm(re.sub(r'\ba (m|t)\b', r'a and \1', urllib.parse.unquote(m.group(1)).replace('-', ' '))); out.setdefault(team, []); cur = None
        elif m.group(2): cur = person(m.group(2))
        elif team and cur: out[team].append((cur, m.group(3).title(), m.group(4).strip())); cur = None
    return out


# Covers' team name when neither the exact name nor the school + nickname rule in inj_for() finds it: {norm(our full name): norm(theirs)}
COVERS_ALIAS = {'connecticuthuskies': 'uconnhuskies', 'massachusettsminutemen': 'umassminutemen', 'williamandmarytribe': 'williammarytribe',
                'georgewashingtoncolonials': 'georgewashingtonrevolutionaries', 'grandcanyonantelopes': 'grandcanyonlopes',
                'longbeachst49ers': 'longbeachstbeach', 'lsuneworleansprivateers': 'neworleansprivateers'}


def inj_key(inj, t):
    """The team's key on Covers' page, or None. Aidan, Dec 22 2026: exact full names missed about 1 game in 7 ("Utah Utes" is "Utah Runnin'
    Utes" there), so next try the same school at the start and the same last nickname word at the end, only when exactly one team fits."""
    full = norm(t.get('full_name'))
    if full in inj: return full
    if COVERS_ALIAS.get(full) in inj: return COVERS_ALIAS[full]
    fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
    schools = {norm(v) for v in (t.get('location'), fn[:-len(dn)] if dn and fn.endswith(dn) else '') if norm(v)}
    nick = norm(fn.split()[-1]) if fn.split() else ''   # Action Network's display_name is usually the school, not the nickname
    hits = [k for k in inj if nick and k.endswith(nick) and any(k.startswith(x) for x in schools)]
    return hits[0] if len(hits) == 1 else None


def inj_for(inj, t):
    return inj.get(inj_key(inj, t))


def covers_page():
    req = urllib.request.Request(COVERS_INJ, headers={'User-Agent': 'Mozilla/5.0 (cbb-alerts)'})
    with urllib.request.urlopen(req, timeout=40) as r: return parse_covers(r.read().decode('utf-8', 'replace'))


# INJURY-ADJUSTED SPREAD (Aidan, Dec 16 2026: "factor in the effect of particular players missing ... by using their GmSc"; then yes to
# showing it on injury alerts, tracking it on paper, and checking every game before tip for Potential bets). PAPER ONLY: it never moves the
# model's line, a bet or a stake. A regular's share = his average Game Score x the part of the team's games he has played in, over the
# same sum for the whole rotation. Out and Doubtful count; Questionable is shown but not counted.
# Backtest Dec 16 2026 (25,890 games, 2021-22 on, players who actually sat): 9.1 points per 100% of a team's Game Score (walk-forward miss
# 9.13 -> 9.07 in games with a regular out). Backing the healthier team at a 20%+ gap went 1055-851 (55.4%) against the close, but that
# assumes knowing who would sit; using only who missed the last game it was 835-750 (52.7%), about break-even. No effect found on totals.
INJ_PTS, INJ_GAP = 9.1, 0.20


def out_share(R, listed):
    """(share of the team's Game Score that is Out/Doubtful, [regulars listed Out, Doubtful or Questionable])."""
    P = (R.get('start') or []) + (R.get('bench') or []); G = max([R.get('gp') or 0] + [p.get('gp', 0) for p in P]) or 1
    val = lambda p: max(p.get('gsc') or 0, 0) * p.get('gp', 0) / G
    tot = sum(val(p) for p in P) or 1; share, who = 0.0, []
    for p in P:
        if p.get('gp', 0) < 3 or p.get('mpg', 0) < 20: continue
        hit = next((x for x in listed if x[0] == person(p['n'])), None)
        if not hit or hit[1] == 'Probable': continue
        sh = val(p) / tot; who.append(dict(n=p['n'], st=hit[1], why=hit[2].lower(), sh=round(sh, 3), g40=round(40 * (p.get('gsc') or 0) / p['mpg'], 1)))
        if hit[1] in ('Out', 'Doubtful'): share += sh
    return share, who


def bench_g40(R):
    """The bench's Game Score per 40 minutes (players averaging 5-20 minutes). Information only (Aidan, Dec 16 2026): adjusting the 20% rule
    for the bench didn't help in the backtest (top 1,000 gaps 53.6% vs 56.6% without it; weak, middle and strong benches 55.8/54.2/56.0%)."""
    B = [p for p in (R.get('start') or []) + (R.get('bench') or []) if 5 <= p.get('mpg', 0) < 20]; mn = sum(p['mpg'] * p.get('gp', 0) for p in B)
    return round(40 * sum((p.get('gsc') or 0) * p.get('gp', 0) for p in B) / mn, 1) if mn else None


def injury_watch(state, now, ML):
    """Every game still to tip today, not only the card's. Writes state['injury_watch']: 'games' (a regular listed) for Potential bets,
    and 'paper' (a 20%+ Game Score gap: the healthier team, at the consensus spread when the gap was first seen), graded when final."""
    W = state.setdefault('injury_watch', {}); paper = W.setdefault('paper', [])
    today = now.astimezone(ET).strftime('%Y-%m-%d')
    Tm = lambda g: (lambda T: (T.get(g.get('home_team_id')), T.get(g.get('away_team_id'))))({t['id']: t for t in g.get('teams') or []})
    for day in sorted({b['date'] for b in paper if not b.get('result')} - {today}) + [today]:   # grade
        mine = [b for b in paper if b['date'] == day and not b.get('result')]
        if not mine or day < (now.astimezone(ET) - timedelta(days=5)).strftime('%Y-%m-%d'): continue
        G = {g['id']: g for g in get(AN_BOARD.format(day.replace('-', ''))).get('games') or []}
        for b in mine:
            g = G.get(b['gid']) or {}; bx = g.get('boxscore') or {}; hp, ap = bx.get('total_home_points'), bx.get('total_away_points')
            if g.get('status') != 'complete' or hp is None or ap is None: continue
            m = (hp - ap) if b['an_home'] else (ap - hp); grade = lambda l: 'Win' if m + l > 0 else 'Loss' if m + l < 0 else 'Push'
            b['margin'] = m; b['result'] = grade(b['line'])
            if b.get('close') is not None: b['result_close'] = grade(b['close']); b['clv'] = round(b['line'] - b['close'], 1)
    left = [m for m in ML if m['date'] == today]
    if not left:
        W['games'] = []; return
    board = [g for g in get(AN_LINES.format(today.replace('-', ''))).get('games') or [] if g.get('status') == 'scheduled' and all(Tm(g))]
    for b in paper:   # the last spread seen before tip is the close
        g = next((g for g in board if g['id'] == b['gid']), None); v = spread(g, 15, 'home' if b['an_home'] else 'away') if g and not b.get('result') else None
        if v: b['close'] = v[0]
    if now.timestamp() - W.get('at', 0) < INJ_EVERY * 60: W['games'] = [x for x in W.get('games') or [] if x.get('start', '') > now.isoformat()]; return
    inj = covers_page()
    if not inj: raise ValueError('no teams read from the injury page')
    rot = json.load(open(os.path.join(ROOT, 'cbb-data', 'rotations.json'), encoding='utf-8'))['teams']
    rows, unread, n, missed, top = [], [], 0, set(), None
    for m in left:
        g = next((g for g in board if (team_is(Tm(g)[0], m['home']) and team_is(Tm(g)[1], m['away'])) or (team_is(Tm(g)[0], m['away']) and team_is(Tm(g)[1], m['home']))), None)
        if not g: continue
        n += 1; h, a = Tm(g); flip = not team_is(h, m['home'])
        if flip: h, a = a, h
        lh, la = inj_for(inj, h), inj_for(inj, a)
        if lh is None or la is None or m['home'] not in rot or m['away'] not in rot: 
            unread.append(f"{m['away']} @ {m['home']}")
            missed |= {str(t.get('full_name')) for t, l in ((h, lh), (a, la)) if l is None} | {f'{x} (no rotation)' for x in (m['home'], m['away']) if x not in rot}
            continue
        (sh, wh), (sa, wa) = out_share(rot[m['home']], lh), out_share(rot[m['away']], la)
        if not wh and not wa: continue
        v = spread(g, 15, 'away' if flip else 'home'); cur = v[0] if v else None; model = -float(m['model_margin'])
        start = datetime.fromisoformat(m['start']).astimezone(timezone.utc).isoformat()
        x = dict(date=today, start=start, away=m['away'], home=m['home'], neutral=bool(m.get('neutral')), away_out=wa, home_out=wh, away_share=round(sa, 3), home_share=round(sh, 3), away_bench=bench_g40(rot[m['away']]), home_bench=bench_g40(rot[m['home']]),
                 model=round(model, 1), adj=round(model - INJ_PTS * (sa - sh), 1), cur=cur, play=None)
        gap = sa - sh   # positive: the home team is the healthier one
        if top is None or abs(gap) > top['gap']: top = dict(gap=round(abs(gap), 3), game=f"{m['away']} @ {m['home']}", line=cur)
        if abs(gap) >= INJ_GAP and cur is not None:
            x['play'] = m['home'] if gap > 0 else m['away']
            if not any(b['gid'] == g['id'] for b in paper):
                paper.append(dict(gid=g['id'], date=today, start=start, away=m['away'], home=m['home'], neutral=x['neutral'], side=x['play'], an_home=(gap > 0) != flip,
                                  line=cur if gap > 0 else -cur, close=cur if gap > 0 else -cur, gap=round(abs(gap), 3), away_out=wa, home_out=wh, seen=now.isoformat()))
        rows.append(x)
    W.update(games=sorted(rows, key=lambda x: x['start']), at=int(now.timestamp()), checked=n, unread=unread)
    # one line a day (Aidan, Dec 22 2026): most games checked, teams that couldn't be read and the biggest gap, so a quiet day can be checked later
    log = W.setdefault('daily', {}); d = log.setdefault(today, dict(checked=0, unread=0, teams=[], top=None))
    d['checked'], d['unread'] = max(d['checked'], n), max(d['unread'], len(unread)); d['teams'] = sorted(set(d['teams']) | missed)
    if top and (not d['top'] or top['gap'] > d['top']['gap']): d['top'] = top
    for k in sorted(log)[:-60]: del log[k]
    if missed: print('injury watch: not found:', '; '.join(sorted(missed)))
    print(f'injury watch: biggest gap {top["gap"]:.1%} {top["game"]}' if top else 'injury watch: no gaps')
    print(f'injury watch: {n} games checked; {len(rows)} with a regular listed; {len(unread)} unread; {len(paper)} paper plays')


def injury_alerts(state, now, hook, ML=()):
    req = urllib.request.Request(CARD_FEED + '&t=' + str(int(time.time())), headers={'User-Agent': 'Mozilla/5.0 (cbb-alerts)'})
    with urllib.request.urlopen(req, timeout=40) as r: rows = list(csv.reader(io.StringIO(r.read().decode('utf-8'))))
    if not rows: return
    hd, today = [c.strip() for c in rows[0]], now.astimezone(ET).strftime('%Y%m%d')
    bets = [dict(zip(hd, [c.strip() for c in r])) for r in rows[1:]]
    bets = [b for b in bets if b.get('bet') and not b.get('result') and (b.get('alerts') or '').lower() != 'off' and b.get('date') == today
            and (b.get('type') or '').lower() in ('spread', 'total', 'moneyline')]
    if not bets: return
    st = state.setdefault('injuries', {})
    for k in [k for k in st if k[:8] < (now - timedelta(days=3)).strftime('%Y%m%d')]: del st[k]
    due = {}
    for g in get(AN_BOARD.format(today)).get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}; h, a = T.get(g.get('home_team_id')), T.get(g.get('away_team_id'))
        if not h or not a or g.get('status') != 'scheduled': continue
        left = (datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')) - now).total_seconds() / 60
        if not 0 < left <= INJ_BEFORE: continue
        on = [b for b in bets if (team_is(h, b.get('home')) and team_is(a, b.get('away'))) or (team_is(h, b.get('away')) and team_is(a, b.get('home')))]
        key = f"{today}|{g['id']}"
        if on and now.timestamp() - st.get(key, {}).get('at', 0) >= INJ_EVERY * 60: due[key] = (g, h, a, on, left)
    if not due: return
    inj, rot = {}, json.load(open(os.path.join(ROOT, 'cbb-data', 'rotations.json'), encoding='utf-8'))
    rot = rot.get('teams', rot)
    try: inj = covers_page()
    except Exception as e: print('injury page failed', repr(e))
    sent = 0
    for key, (g, h, a, on, left) in due.items():
        s = st.setdefault(key, {'told': []}); s['at'] = int(now.timestamp()); lines, fresh, unchecked = [], [], []; shares = {}
        for t in (a, h):
            ours = next((n for n in rot if team_is(t, n)), None); listed = inj_for(inj, t)
            if listed is None or not ours: unchecked.append(t.get('location')); continue
            R = rot[ours]; shares[ours] = out_share(R, listed)[0]
            for p in (R.get('start') or []) + (R.get('bench') or []):
                if p.get('gp', 0) < 3 or p.get('mpg', 0) < 20: continue
                hit = next((x for x in listed if x[0] == person(p['n'])), None)
                if not hit or hit[1] == 'Probable': continue
                lines.append(f"{p['n']} ({t.get('location')}): **{hit[1]}**, {hit[2].lower()}; {p['ppg']:.1f} pts in {p['mpg']:.0f} min a game"
                             + (' (missed the last game too)' if p.get('lastg') is False else ''))
                tag = f"{p['n']}|{hit[1]}"
                if hit[1] in ('Out', 'Doubtful') and tag not in s['told']: fresh.append(tag)
        mine = '; '.join(f"{b['bet']} ({' '.join(x for x in (b.get('book'), b.get('odds')) if x)})" for b in on)
        head = f"{a.get('location')} @ {h.get('location')}, tips in {left:.0f} min"
        # paper only: the model's spread moved by each team's missing Game Score share
        ml = next((m for m in ML if m['home'] in shares and m['away'] in shares and m['home'] != m['away']), None); adj_txt = ''
        if ml:
            mh = -float(ml['model_margin']); ad = mh - INJ_PTS * (shares[ml['away']] - shares[ml['home']])
            L = lambda v: 'PK' if abs(v) < .05 else f'{v:+.1f}'
            adj_txt = (f"\nInjury-adjusted spread (paper only): {ml['home']} {L(mh)} -> {L(ad)}. Game Score out: "
                       f"{ml['away']} {shares[ml['away']]:.0%}, {ml['home']} {shares[ml['home']]:.0%}. No adjustment for totals.")
        if fresh:
            text = (f"**🚑 INJURY CHECK: {head}**\nYour bet: **{mine}**\n" + '\n'.join(lines)
                    + adj_txt + f"\nNot in the model's line. Source: <{COVERS_INJ}>")
            if post(hook, text): s['told'] += fresh; sent += 1
        # say so once when the check could not be done, so silence always means nobody was listed
        if unchecked and not s.get('warned') and left <= 45:
            if post(hook, f"**Injury check not done: {head}**\nYour bet: {mine}\nCouldn't read the injury report for {' and '.join(unchecked)}. Check by hand: <{COVERS_INJ}>"): s['warned'] = 1
    print(f'injuries: {len(due)} card games checked; {len(inj)} teams on the page; {sent} alerts sent')


CLUTCH_MIN, CLUTCH_PTS = 5.0, 5.0

# WHERE TO WATCH (Aidan, Dec 2 2026: "send a link of where to watch the game with the alert"): the channel from ESPN's scoreboard
# (Action Network's broadcast as a fallback), a link to that channel's app or site when there is a well-known one, and ESPN's Gamecast.
ESPN_SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=400'
WATCH_URL = {'espn': 'https://www.espn.com/watch/', 'espn2': 'https://www.espn.com/watch/', 'espnu': 'https://www.espn.com/watch/',
             'espnews': 'https://www.espn.com/watch/', 'espn+': 'https://plus.espn.com/', 'sec network': 'https://www.espn.com/watch/',
             'secn+': 'https://plus.espn.com/', 'acc network': 'https://www.espn.com/watch/', 'accnx': 'https://plus.espn.com/',
             'abc': 'https://www.espn.com/watch/', 'fox': 'https://www.foxsports.com/live', 'fs1': 'https://www.foxsports.com/live',
             'fs2': 'https://www.foxsports.com/live', 'btn': 'https://www.foxsports.com/live', 'b1g+': 'https://www.bigtenplus.com/',
             'cbs': 'https://www.paramountplus.com/', 'cbssn': 'https://www.paramountplus.com/', 'peacock': 'https://www.peacocktv.com/',
             'nbc': 'https://www.peacocktv.com/', 'nbcsn': 'https://www.peacocktv.com/', 'usa net': 'https://www.peacocktv.com/',
             'tnt': 'https://www.hbomax.com/', 'tbs': 'https://www.hbomax.com/', 'trutv': 'https://www.hbomax.com/',
             'flosports': 'https://www.flohoops.com/', 'youtube': 'https://www.youtube.com/', 'cw': 'https://www.cwtv.com/'}
_ESPN = {}
# his YouTube TV lineup (Providence/Boston market), the same channel ids as the bet card (cbb.html YTV)
YTV = [(r'^ESPN$', 'ESPN', 'PFuNFGzJDE4'), (r'^ESPN2$', 'ESPN2', 'nIaQPNyNo34'), (r'^ESPNU$', 'ESPNU', 'p0TOraK6Img'), (r'^ESPNEWS$', 'ESPNews', 'hbYvuCKXj0Y'),
       (r'^ABC$', 'ABC', 'SPQo7IQCnsY'), (r'^NBC$', 'NBC', 'SDUR8LiMhD4'), (r'^CBS$', 'CBS', 'Cq4s33jDVg0'), (r'^FOX$', 'FOX', 'b5NFLh-7rKQ'),
       (r'^FS1$', 'FS1', 'My8M2t67Dqw'), (r'^FS2$', 'FS2', '529aYXvUF_M'), (r'^TNT$', 'TNT', 'kAmuQECdZWY'), (r'^TBS$', 'TBS', 'hna7JJwFnL0'), (r'^truTV$', 'truTV', 'LH84hSCuuBQ'),
       (r'^(SEC Network|SECN)$', 'SEC Network', 'iuDz6UdSjMo'), (r'^(ACC Network|ACCN)$', 'ACC Network', 'VasWEa--oME'), (r'^(BTN|Big Ten Network)$', 'BTN', 'RtbXAh7Ll8E'),
       (r'^(CBSSN|CBS Sports Network)$', 'CBS Sports Network', 'fGRTFzKDNAc'), (r'^(USA|USA Net|USA Network)$', 'USA', 'Qi_C4zyXBIg'),
       (r'^(NBCSN|NBC Sports Network)$', 'NBCSN', 'vfybTeytliY'), (r'^(NBCS[- ]?BOS|NBC Sports Boston|NBCSB)$', 'NBC Sports Boston', 'aEfi2R1hmsc'), (r'^NBA ?TV$', 'NBA TV', 'F3wVB3UuZGo')]


def ytv_links(nets):
    out = []
    for n in nets:
        m = next((r for r in YTV if re.match(r[0], n.strip(), re.I)), None)
        if m and m[1] not in [x[0] for x in out]: out.append((m[1], 'https://tv.youtube.com/watch/' + m[2]))
    # Peacock games are often simulcast on NBCSN (Aidan, Dec 2 2026: "Utah Cal is on NBCSN" while ESPN listed only Peacock)
    if any(re.search('peacock', n, re.I) for n in nets) and 'NBCSN' not in [x[0] for x in out]: out.append(('NBCSN (try)', 'https://tv.youtube.com/watch/vfybTeytliY'))
    return out


def watch_info(g, date):
    """'📺 Watch: ESPN+ <link> · Gamecast <link>' for an Action Network game, or '' when nothing is found."""
    T = {t['id']: t for t in g.get('teams') or []}; h, a = T.get(g.get('home_team_id')), T.get(g.get('away_team_id'))
    nets, gc = [], None
    if date not in _ESPN:
        try: _ESPN[date] = get(ESPN_SB.format(date)).get('events') or []
        except Exception as e: print('ESPN scoreboard failed', date, e); _ESPN[date] = []
    for e in _ESPN[date]:
        c = (e.get('competitions') or [{}])[0]; tm = [x.get('team') or {} for x in c.get('competitors') or []]
        names = [{norm(t.get(k)) for k in ('location', 'displayName', 'shortDisplayName', 'abbreviation') if t.get(k)} for t in tm]
        mine = [{norm(t.get(k)) for k in ('location', 'full_name', 'abbr') if t.get(k)} for t in (h or {}, a or {})]
        if len(names) == 2 and all(any(m & n for n in names) for m in mine):
            for b in c.get('geoBroadcasts') or []:
                n = ((b.get('media') or {}).get('shortName') or '').strip()
                if n and n not in nets: nets.append(n)
            for b in c.get('broadcasts') or []:
                for n in b.get('names') or []:
                    if n and n not in nets: nets.append(n)
            gc = next((l.get('href') for l in e.get('links') or [] if 'live' in (l.get('rel') or []) or l.get('text') == 'Gamecast'), None)
            break
    if not nets:
        bc = g.get('broadcast') or {}
        nets = [n for n in (bc.get('network'), bc.get('internet')) if n]
        nets = list(dict.fromkeys(nets))
    yt = ytv_links(nets)
    parts = [f"{n} on YouTube TV <{u}>" for n, u in yt]
    parts += [n + (f" <{WATCH_URL[n.lower()]}>" if n.lower() in WATCH_URL else '') for n in nets[:3] if not any(re.match(r[0], n.strip(), re.I) for r in YTV)]
    out = ('📺 Watch: ' + ' · '.join(parts)) if parts else ''
    if gc: out += (' · ' if out else '📺 ') + f"Gamecast <{gc}>"
    return out


def clutch_alert(b, g, key, state, now, hook):
    """CLUTCH TIME (Aidan, Dec 2 2026: "setup discord alerts if its clutch time and the game is in question"): one post per bet when its
    game has 5:00 or less left in the 2nd half and the bet is within 5 points either way (spread: the side's margin + line; moneyline:
    the margin; total: points still needed vs the expected scoring the rest of the way), and one more if it goes to overtime still in
    question. Uses Action Network's live boxscore. Card bets with the bell off are skipped. Units only."""
    bx = g.get('boxscore') or {}; hp, ap = bx.get('total_home_points'), bx.get('total_away_points')
    per = bx.get('period'); clk = str(bx.get('clock') or '')
    if hp is None or ap is None or not per or not re.fullmatch(r'\d{1,2}:\d{2}', clk): return 0
    left = int(clk.split(':')[0]) + int(clk.split(':')[1]) / 60
    if per < 2 or (per == 2 and (left > CLUTCH_MIN or left <= 0)) or (per > 2 and left <= 0): return 0
    ck = key + ('|clutch' if per == 2 else f'|ot{per - 2}')
    done = state.setdefault('clutch', {})
    cut = (now - timedelta(days=10)).strftime('%Y%m%d')
    for k in [k for k in done if k[:8] < cut]: del done[k]
    if ck in done: return 0
    T = {t['id']: t for t in g['teams']}; h, a = T[g['home_team_id']], T[g['away_team_id']]
    typ = (b.get('type') or '').lower(); under = bool(re.search(r'under', (b.get('side') or '') + ' ' + b['bet'], re.I))
    try: line = float(str(b.get('line') or '').replace('PK', '0').replace('pk', '0'))
    except ValueError: line = None
    elapsed = 20 + (20 - left) if per == 2 else 40 + 5 * (per - 3) + (5 - left)
    if typ == 'total':
        if line is None: return 0
        pts = hp + ap; exp_rest = pts / elapsed * left; proj = pts + exp_rest
        d = (proj - line) * (-1 if under else 1)
        if abs(d) > CLUTCH_PTS: return 0
        need = line - pts
        how = (f"{pts} points so far, on pace for about {proj:.0f}; "
               + (f"{'it loses' if under else 'it wins'} with {max(0, int(need // 1) + 1)} more points" if need >= 0 else f"already {'over' if not under else 'past'} the number"))
    else:
        side_home = team_is(h, b.get('side')) or (not team_is(a, b.get('side')) and same(h.get('location'), b.get('side')))
        if not side_home and not (team_is(a, b.get('side')) or same(a.get('location'), b.get('side'))): return 0
        m = (hp - ap) if side_home else (ap - hp)
        if typ == 'spread':
            if line is None: return 0
            d = m + line
            how = f"{'covering by' if d > 0 else 'short by' if d < 0 else 'right on the number,'} {abs(d):g}" if d else 'right on the number (push)'
        else:
            d = m; how = f"{'up' if m > 0 else 'down' if m < 0 else 'tied'}{f' {abs(m)}' if m else ''}"
        if abs(d) > CLUTCH_PTS: return 0
    clk = f"{int(clk.split(':')[0])}:{clk.split(':')[1]}"
    when = f"{clk} left in the 2nd half" if per == 2 else f"{clk} left in {'OT' if per == 3 else f'{per - 2}OT'}"
    try: wt = watch_info(g, b['date'])
    except Exception as e: print('watch info failed', repr(e)); wt = ''
    text = (f"**⏱️ CLUTCH: {a.get('location')} {ap}, {h.get('location')} {hp}, {when}**\n"
            f"**{b['bet']}** ({' '.join(x for x in (b.get('book'), b.get('odds')) if x)}): {how}.\n"
            + (wt + "\n" if wt else '') + f"Card: <{CARD_PAGE}>")
    if post(hook, text): done[ck] = now.strftime('%Y-%m-%d'); return 1
    return 0


def test_alert():
    """Post one clearly-labelled test message, with a live count of the picks the alert job can see right now."""
    hook = 'dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()
    if not hook: print('DISCORD_WEBHOOK secret is not set'); sys.exit(1)
    now = datetime.now(timezone.utc)
    try: edges = json.load(open(os.path.join(ROOT, 'cbb-data', 'model_lines.json')))
    except Exception: edges = []
    games, picks, sl_status = fetch_picks(now)
    an = [n for _, n, _ in picks if n.endswith('(AN)')]; sl = [n for _, n, _ in picks if n.endswith('(SL)')]
    who = sorted(set(an + sl))
    text = (f"**TEST: CBB bet alerts are connected** (not a bet)\n"
            f"Live check {now.astimezone(ET).strftime('%-I:%M %p ET')}: {len(games)} games in the Action Network feed today/tomorrow; "
            f"{len(an)} Action Network and {len(sl)} SportsLine spread picks by profitable analysts"
            f"{' (' + ', '.join(who[:8]) + ')' if who else ''}. SportsLine sheet: {sl_status}. "
            f"SportsLine funnel: {getattr(fetch_picks, 'sl_counts', {})}. Upcoming games with model lines: {len(edges)}. {PAGE}")
    # price check (log only): best numbers at the sportsbooks, Novig and Kalshi for a few games with lines
    try:
        K = get(KALSHI_URL + '?t=' + str(int(time.time()) // 60)); j = get(f'{NOVIG}/events/league-list?league=NCAAB'); NL = j if isinstance(j, list) else (j.get('events') or [])
        n = 0
        for d in (0, 1):
            for g in get(AN_LINES.format((now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d'))).get('games') or []:
                if n >= 4 or g.get('status') != 'scheduled' or not spread(g, 15): continue
                T = {t['id']: t for t in g['teams']}; h = T[g['home_team_id']]
                print('PRICES', T[g['away_team_id']]['location'], '@', h['location'], '| home side:', best_prices(g, h, True, K, NL)); n += 1
        print('PRICES kalshi ncaab games', sum(1 for x in K.get('games') or [] if x.get('league') == 'ncaab'), '| novig ncaab events', len(NL))
    except Exception as e: print('PRICES check failed', e)
    ok = post(hook, text)
    print(text); print('posted' if ok else 'POST FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        test_alert()
    else:
        main(sys.argv[1], sys.argv[2])
