import json, urllib.request, gzip
def get(u, raw=False):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=40) as r:
        b = r.read()
    if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
    return b if raw else json.loads(b)
def t(name, f):
    try: print('==', name, '\n', str(f())[:2500])
    except Exception as e: print('==', name, 'FAIL', repr(e)[:300])
BD = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30&division=D1&periods=event&date={}'
def board(d):
    G = get(BD.format(d))['games']; n = len(G); c15 = c30 = 0
    for g in G:
        m = g.get('markets') or {}
        c15 += bool(((m.get('15') or {}).get('event') or {}).get('total')); c30 += bool(((m.get('30') or {}).get('event') or {}).get('total'))
    g = next((g for g in G if (g.get('markets') or {}).get('15')), G[0])
    return json.dumps({'n': n, 'close15': c15, 'open30': c30, 'keys': list(g.keys()), 'boxscore': g.get('boxscore'), 'tot15': ((g.get('markets') or {}).get('15') or {}).get('event', {}).get('total'), 'tot30': ((g.get('markets') or {}).get('30') or {}).get('event', {}).get('total')})
for d in ('20211120', '20220115', '20240113', '20250111', '20260110', '20261128'): t('an board ' + d, lambda: board(d))
PK = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date={}'
def picks(d):
    j = get(PK.format(d)); P = [(e.get('name'), p) for g in j['games'] for e in g.get('experts') or [] for p in e.get('picks') or []]
    tp = {}
    for _, p in P: tp[str(p.get('type'))] = tp.get(str(p.get('type')), 0) + 1
    return json.dumps({'npicks': len(P), 'types': tp, 'sample': next(((n, p) for n, p in P if 'over' in str(p.get('type')) or 'under' in str(p.get('type'))), None)})
for d in ('20220115', '20240113', '20250111', '20260110'): t('an picks ' + d, lambda: picks(d))
def summ():
    b = get('https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401368373', raw=True)
    j = json.loads(b)
    return json.dumps({'bytes': len(b), 'keys': list(j.keys()), 'team0': j['boxscore']['teams'][0]})
t('espn summary', summ)
t('espn core stats', lambda: len(get('https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/events/401368373/competitions/401368373/competitors/239/statistics', raw=True)))
def sbx():
    e = get('https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates=20220115&groups=50&limit=400')['events']
    c = e[0]['competitions'][0]
    return json.dumps({'n': len(e), 'neutral': c.get('neutralSite'), 'conf': c.get('conferenceCompetition'), 'comp0': {k: v for k, v in c['competitors'][0].items() if k in ('homeAway', 'score', 'statistics', 'id')}, 'team': c['competitors'][0]['team'].get('location')})
t('espn sb detail', sbx)
