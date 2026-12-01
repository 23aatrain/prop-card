import json, urllib.request, gzip
def get(u, raw=False):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=40) as r:
        b = r.read()
    if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
    return b if raw else json.loads(b)
def t(name, f):
    try: print('==', name, '\n', str(f())[:1800])
    except Exception as e: print('==', name, 'FAIL', repr(e)[:300])
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=400'
OD = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/events/{0}/competitions/{0}/odds'
t('espn sb', lambda: [(e['id'], e['name']) for e in get(SB.format('20220115'))['events']][:3])
t('espn odds 2022', lambda: json.dumps(get(OD.format(get(SB.format('20220115'))['events'][0]['id']))))
t('espn odds 2026', lambda: json.dumps(get(OD.format(get(SB.format('20260115'))['events'][0]['id']))))
t('torvik tm', lambda: get('https://barttorvik.com/timemachine/team_results/20220115_team_results.json.gz')[:2])
t('an picks 2025', lambda: json.dumps(get('https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date=20250115'))[:1500])
def anp():
    j = get('https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date=20260115')
    P = [p for g in j.get('games', []) for p in g.get('picks', [])]
    return json.dumps({'keys': list(j.keys()), 'ngames': len(j.get('games', [])), 'npicks': len(P), 'types': sorted({str(p.get('type')) for p in P}), 'sample': [p for p in P if 'over' in str(p.get('type')) or 'under' in str(p.get('type')) or 'total' in str(p.get('type'))][:2]})
t('an picks 2026 totals', anp)
t('an board 2023', lambda: json.dumps(get('https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30&division=D1&date=20230115')['games'][0])[:1500])
