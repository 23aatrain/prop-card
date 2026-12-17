"""Action Network women's CBB opening/closing lines and analysts' picks, for the backtest. Research branch only."""
import json, gzip, os, re, time, urllib.request
from datetime import date, timedelta, datetime, timezone
from concurrent.futures import ThreadPoolExecutor
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'}
def raw(u, t=40):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t) as r: b = r.read()
    return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
def get(u, tries=3):
    for i in range(tries):
        try: return json.loads(raw(u))
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404): return None
            time.sleep(2 * (i + 1))
def dump(n, o):
    os.makedirs('out', exist_ok=True)
    with gzip.open(f'out/{n}.json.gz', 'wt') as f: json.dump(o, f, separators=(',', ':'))
    print(n, len(o), flush=True)
TODAY = datetime.now(timezone(timedelta(hours=-5))).date(); days = []
for s in range(2022, 2028):
    d = date(s - 1, 11, 1)
    while d <= min(date(s, 4, 10), TODAY - timedelta(days=1)): days.append(d); d += timedelta(days=1)
def an(d):
    x = d.strftime('%Y%m%d'); G, P = [], []
    for g in (get(f'https://api.actionnetwork.com/web/v2/scoreboard/ncaaw?bookIds=15,30,68,69,75,123&division=D1&periods=event&date={x}') or {}).get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}; b = g.get('boxscore') or {}; M = {}
        for bk, v in (g.get('markets') or {}).items():
            ev = (v or {}).get('event') or {}
            M[bk] = {k: {o.get('side'): [o.get('value'), o.get('odds')] for o in ev.get(k) or [] if not o.get('is_live')} for k in ('spread', 'total', 'moneyline')}
        G.append(dict(id=g['id'], day=d.isoformat(), utc=g.get('start_time'), status=g.get('status'), home=(T.get(g.get('home_team_id')) or {}).get('location'), away=(T.get(g.get('away_team_id')) or {}).get('location'),
                      hp=b.get('total_home_points'), ap=b.get('total_away_points'), m=M))
    for g in (get(f'https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaaw?date={x}') or {}).get('games') or []:
        for e in g.get('experts') or []:
            for p in e.get('picks') or []:
                if p.get('game_id') == g['id']: P.append({k: p.get(k) for k in ('game_id', 'type', 'period', 'value', 'odds', 'units', 'units_net', 'result', 'created_at', 'is_live')} | dict(name=e.get('name'), user=e.get('username'), day=d.isoformat()))
    return G, P
t0 = time.time()
with ThreadPoolExecutor(5) as ex: R = list(ex.map(an, days))
dump('an_games', [g for r in R for g in r[0]]); dump('an_picks', [p for r in R for p in r[1]]); print(round(time.time() - t0), flush=True)
