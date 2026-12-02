"""One-off data pull for the CBB totals backtest (public data only): ESPN scores + box scores (+ closing totals for 2021-22, 2022-23),
Action Network opening/closing totals and analysts' graded over/under picks. Writes out/*.json.gz."""
import json, urllib.request, gzip, os, sys, time
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'}
def get(u, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
                b = r.read()
            if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
            return json.loads(b)
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404): return None
            if i == tries - 1: return None
            time.sleep(1.5 * (i + 1))
from datetime import datetime, timezone
TODAY = datetime.now(timezone(timedelta(hours=-5))).date()   # Eastern date
CUR = TODAY.year + 1 if TODAY.month >= 10 else TODAY.year
SEASONS = [int(x) for x in os.environ['SEASONS'].split(',')] if os.environ.get('SEASONS') else list(range(int(os.environ.get('FROM_SEASON', '2022')), CUR + 1))
def days(s):
    d, end = date(s - 1, 11, 1), min(date(s, 4, 10), TODAY - timedelta(days=1))
    while d <= end:
        yield d; d += timedelta(days=1)
DAYS = [(s, d) for s in SEASONS for d in days(s)]
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=400'
ST = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/events/{0}/competitions/{0}/competitors/{1}/statistics'
OD = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/events/{0}/competitions/{0}/odds'
BD = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30&division=D1&periods=event&date={}'
PK = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date={}'
def espn_day(sd):
    s, d = sd; j = get(SB.format(d.strftime('%Y%m%d'))); out = []
    for e in (j or {}).get('events') or []:
        c = e['competitions'][0]
        if not e.get('status', {}).get('type', {}).get('completed'): continue
        g = {'id': e['id'], 'season': s, 'day': d.isoformat(), 'utc': e.get('date'), 'neutral': bool(c.get('neutralSite')), 'conf': bool(c.get('conferenceCompetition')), 'periods': e['status'].get('period')}
        for t in c['competitors']:
            st = {x['name']: x.get('displayValue') for x in t.get('statistics') or []}
            g[t['homeAway']] = {'id': t['team']['id'], 'name': t['team'].get('location'), 'pts': t.get('score'), 'conf': t['team'].get('conferenceId'),
                                'fga': st.get('fieldGoalsAttempted'), 'fgm': st.get('fieldGoalsMade'), 'fta': st.get('freeThrowsAttempted'), 'ftm': st.get('freeThrowsMade'), 'tpa': st.get('threePointFieldGoalsAttempted'), 'tpm': st.get('threePointFieldGoalsMade'), 'reb': st.get('rebounds')}
        if 'home' in g and 'away' in g: out.append(g)
    return out
def espn_stats(a):
    eid, tid = a; j = get(ST.format(eid, tid)); o = {}
    for c in ((j or {}).get('splits') or {}).get('categories') or []:
        for x in c.get('stats') or []:
            if x.get('name') in ('offensiveRebounds', 'defensiveRebounds', 'turnovers', 'totalTurnovers', 'fieldGoalsAttempted', 'freeThrowsAttempted', 'fouls', 'possessions', 'estimatedPossessions'): o[x['name']] = x.get('value')
    return eid, tid, o
def espn_odds(eid):
    j = get(OD.format(eid)); o = []
    for it in (j or {}).get('items') or []:
        op = ((it.get('open') or {}).get('total') or {}).get('american') if isinstance(it.get('open'), dict) else None
        cl = ((it.get('close') or {}).get('total') or {}).get('american') if isinstance(it.get('close'), dict) else None
        o.append({'p': (it.get('provider') or {}).get('name'), 'ou': it.get('overUnder'), 'open': op, 'close': cl, 'sp': it.get('spread')})
    return eid, o
def tot(g, book):
    ev = ((g.get('markets') or {}).get(str(book)) or {}).get('event') or {}; o = {}
    for x in ev.get('total') or []:
        if not x.get('is_live') and x.get('value') is not None: o[x.get('side')] = (x['value'], x.get('odds'))
    return o or None
def spr(g, book):
    ev = ((g.get('markets') or {}).get(str(book)) or {}).get('event') or {}
    x = next((x for x in ev.get('spread') or [] if not x.get('is_live') and x.get('side') == 'home' and x.get('value') is not None), None)
    return x and x['value']
def an_day(sd):
    s, d = sd; ds = d.strftime('%Y%m%d'); games, picks = [], []
    j = get(BD.format(ds))
    for g in (j or {}).get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}; b = g.get('boxscore') or {}
        lo = ((b.get('latest_odds') or {}).get('game') or {})
        games.append({'id': g['id'], 'season': s, 'day': d.isoformat(), 'utc': g.get('start_time'), 'status': g.get('status'), 'home': (T.get(g.get('home_team_id')) or {}).get('location'), 'away': (T.get(g.get('away_team_id')) or {}).get('location'),
                      'hfull': (T.get(g.get('home_team_id')) or {}).get('full_name'), 'afull': (T.get(g.get('away_team_id')) or {}).get('full_name'),
                      'hp': b.get('total_home_points'), 'ap': b.get('total_away_points'), 'close': tot(g, 15), 'open': tot(g, 30), 'latest': [lo.get('total'), lo.get('over'), lo.get('under'), lo.get('spread_home')], 'sp_close': spr(g, 15), 'sp_open': spr(g, 30), 'type': g.get('type')})
    j = get(PK.format(ds))
    for g in (j or {}).get('games') or []:
        for e in g.get('experts') or []:
            for p in e.get('picks') or []:
                if p.get('type') not in ('over', 'under') or p.get('game_id') != g['id']: continue
                picks.append({'gid': g['id'], 'season': s, 'day': d.isoformat(), 'start': g.get('start_time'), 'name': e.get('name'), 'user': e.get('username'), 'verified_expert': e.get('is_expert', e.get('verified')), 'type': p['type'], 'period': p.get('period'), 'value': p.get('value'), 'odds': p.get('odds'),
                              'units': p.get('units'), 'net': p.get('units_net'), 'result': p.get('result'), 'created': p.get('created_at'), 'live': p.get('is_live'), 'pv': p.get('verified')})
    return games, picks
def dump(name, obj):
    os.makedirs('out', exist_ok=True)
    with gzip.open('out/' + name + '.json.gz', 'wt') as f: json.dump(obj, f, separators=(',', ':'))
    print(name, len(obj), flush=True)
t0 = time.time()
with ThreadPoolExecutor(6) as ex: R = list(ex.map(an_day, DAYS))
dump('an_games', [g for r in R for g in r[0]]); dump('an_picks', [p for r in R for p in r[1]]); print('AN done', round(time.time() - t0), flush=True)
with ThreadPoolExecutor(12) as ex: E = [g for r in ex.map(espn_day, DAYS) for g in r]
print('espn games', len(E), round(time.time() - t0), flush=True)
jobs = [(g['id'], g[s]['id']) for g in E for s in ('home', 'away')]
S = {}
with ThreadPoolExecutor(32) as ex:
    for i, (eid, tid, o) in enumerate(ex.map(espn_stats, jobs)):
        S[(eid, tid)] = o
        if i % 10000 == 0: print('stats', i, round(time.time() - t0), flush=True)
for g in E:
    for s in ('home', 'away'): g[s]['x'] = S.get((g['id'], g[s]['id'])) or {}
lined = [g['id'] for g in E if g['season'] in (2022, 2023)]
with ThreadPoolExecutor(32) as ex: O = dict(ex.map(espn_odds, lined))
for g in E: g['odds'] = O.get(g['id'])
dump('espn_games', E); print('done', round(time.time() - t0))
print('stats ok', sum(1 for v in S.values() if v), 'of', len(S), '| odds ok', sum(1 for v in O.values() if v), 'of', len(O))

# upcoming games (today and the next two days, Eastern) for the daily model run
U = []
for k in range(3):
    d = TODAY + timedelta(days=k); j = get(SB.format(d.strftime('%Y%m%d')))
    for e in (j or {}).get('events') or []:
        c = e['competitions'][0]
        if e.get('status', {}).get('type', {}).get('state') != 'pre': continue
        g = {'id': e['id'], 'season': CUR, 'day': d.isoformat(), 'utc': e.get('date'), 'neutral': bool(c.get('neutralSite'))}
        for t in c['competitors']: g[t['homeAway']] = {'id': t['team']['id'], 'name': t['team'].get('location')}
        if 'home' in g and 'away' in g: U.append(g)
dump('upcoming', U)
