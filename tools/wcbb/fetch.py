"""One-off pull for the women's CBB backtest (public ESPN data): scores, team box stats, player lines, opening/closing lines. Also probes whether
other free sources the men's model uses (Action Network, Torvik dated ratings, Novig) carry women's games. Research branch only."""
import json, gzip, os, sys, time, urllib.request
from datetime import date, timedelta, datetime, timezone
from concurrent.futures import ThreadPoolExecutor
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'}
def raw(u, t=40):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t) as r: b = r.read()
    return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
def get(u, tries=4):
    for i in range(tries):
        try: return json.loads(raw(u))
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404): return None
            time.sleep(1.5 * (i + 1))
W = 'womens-college-basketball'
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/' + W + '/scoreboard?dates={}&groups=50&limit=400'
OD = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/' + W + '/events/{0}/competitions/{0}/odds'
SM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/' + W + '/summary?event={}'
def num(x):
    try: return float(str(x).replace('+', ''))
    except Exception: return None
def am(d, *p):
    for k in p: d = (d or {}).get(k) if isinstance(d, dict) else None
    return num(d.get('american') if isinstance(d, dict) else d)
TODAY = datetime.now(timezone(timedelta(hours=-5))).date()
def day(d):
    s = d.year + 1 if d.month >= 10 else d.year; j = get(SB.format(d.strftime('%Y%m%d'))); out = []
    for e in (j or {}).get('events') or []:
        c = e['competitions'][0]; st = e.get('status', {})
        if not st.get('type', {}).get('completed'): continue
        g = dict(id=e['id'], season=s, day=d.isoformat(), utc=e.get('date'), neutral=bool(c.get('neutralSite')), conf=bool(c.get('conferenceCompetition')), periods=st.get('period'))
        for t in c['competitors']: g[t['homeAway']] = dict(id=t['team']['id'], name=t['team'].get('location'), pts=num(t.get('score')), conf=t['team'].get('conferenceId'))
        if 'home' in g and 'away' in g: out.append(g)
    return out
def odds(eid):
    o = []
    for it in (get(OD.format(eid)) or {}).get('items') or []:
        n = (it.get('provider') or {}).get('name') or ''
        if 'live' in n.lower(): continue
        h, a = it.get('homeTeamOdds') or {}, it.get('awayTeamOdds') or {}
        o.append(dict(b=n, sp=num(it.get('spread')), ou=num(it.get('overUnder')), hf=h.get('favorite'), so=am(h, 'open', 'pointSpread'), sc=am(h, 'close', 'pointSpread'), ao=am(a, 'open', 'pointSpread'), ac=am(a, 'close', 'pointSpread'),
                      soh=am(h, 'open', 'spread'), soa=am(a, 'open', 'spread'), sch=am(h, 'close', 'spread'), sca=am(a, 'close', 'spread'), to=am(it, 'open', 'total'), tc=am(it, 'close', 'total'), oo=am(it, 'open', 'over'), uo=am(it, 'open', 'under'),
                      oc=am(it, 'close', 'over'), uc=am(it, 'close', 'under'), mh=num(h.get('moneyLine')), ma=num(a.get('moneyLine')), moh=am(h, 'open', 'moneyLine'), moa=am(a, 'open', 'moneyLine')))
    return o
def box(eid):
    b = (get(SM.format(eid)) or {}).get('boxscore') or {}; T = {}
    for t in b.get('teams') or []: T[t['team']['id']] = {x['name']: x.get('displayValue') for x in t.get('statistics') or []}
    P = {}
    for t in b.get('players') or []:
        for q in (t.get('statistics') or [])[:1]:
            P[t['team']['id']] = dict(k=q.get('keys'), r=[[a['athlete'].get('id'), a['athlete'].get('shortName'), bool(a.get('starter')), a.get('stats')] for a in q.get('athletes') or [] if a.get('stats')])
    return T, P
def dump(n, o):
    os.makedirs('out', exist_ok=True)
    with gzip.open(f'out/{n}.json.gz', 'wt') as f: json.dump(o, f, separators=(',', ':'))
    print(n, len(o), flush=True)
t0 = time.time(); days = []
for s in range(2022, 2028):
    d = date(s - 1, 11, 1)
    while d <= min(date(s, 4, 10), TODAY - timedelta(days=1)): days.append(d); d += timedelta(days=1)
with ThreadPoolExecutor(12) as ex: E = [g for r in ex.map(day, days) for g in r]
E = list({g['id']: g for g in E}.values()); print('games', len(E), round(time.time() - t0), flush=True)
with ThreadPoolExecutor(32) as ex: O = list(ex.map(lambda g: odds(g['id']), E))
for g, o in zip(E, O): g['odds'] = o
print('odds', sum(bool(o) for o in O), round(time.time() - t0), flush=True); dump('games', E)
with ThreadPoolExecutor(24) as ex: B = list(ex.map(lambda g: box(g['id']), E))
dump('box', {g['id']: b for g, b in zip(E, B)}); print('done', round(time.time() - t0), flush=True)
pr = {}
for u in ['https://api.actionnetwork.com/web/v2/scoreboard/%s?bookIds=15,30&division=D1&periods=event&date=20260210' % x for x in ('ncaaw', 'wncaab', 'ncaawb', 'womens-college-basketball')] + \
         ['https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaaw?date=20260210', 'https://barttorvik.com/ncaaw/timemachine/team_results/20260210_team_results.json.gz', 'https://barttorvik.com/timemachine/ncaaw/team_results/20260210_team_results.json.gz',
          'https://barttorvik.com/ncaaw/2026_team_results.json', 'https://www.teamrankings.com/ncw/ranking/predictive-by-other', 'https://masseyratings.com/cbw/ncaa-d1/ratings']:
    try: b = raw(u); pr[u] = [len(b), b[:1500].decode('utf8', 'replace')]
    except Exception as e: pr[u] = ['ERR', str(e)]
    print(u, pr[u][0], pr[u][1][:120].replace('\n', ' '), flush=True)
json.dump(pr, open('out/probe.json', 'w'))
