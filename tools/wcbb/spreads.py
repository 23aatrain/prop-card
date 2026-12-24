"""WCBB spread model's inputs (Aidan, Dec 23 2026: yes to "Want me to look into a WCBB spread model?"). PAPER ONLY.

The men's spread model v3 (tools/spreads/model.py), refit on women's games: spread_coef.json, frozen on 2024-25 and 2025-26. It predicts how
far the opening spread will move by the close. Tests: tools/wcbb/spread_results.txt. tools/wcbb/track.py logs and grades the picks.

usage: python3 tools/wcbb/spreads.py <the dir given to build.py> wcbb-data     (run after build.py)
Writes spreads.json (upcoming games' inputs), spread_prior.json (each season's final ratings, the next seasons' starting point) and spread_lines.json (opening and closing home spreads, a model input)."""
import gzip, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'spreads'))
import model as M
sys.path.insert(0, HERE)
from track import home_spread
OD = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/womens-college-basketball/events/{0}/competitions/{0}/odds'


def fetch(i):
    for k in range(3):
        try: return i, home_spread(json.load(urllib.request.urlopen(urllib.request.Request(OD.format(i), headers={'User-Agent': 'Mozilla/5.0'}), timeout=30)))
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404): return i, None
            time.sleep(1.5 * (k + 1))
    return i, 'ERR'


def conferences(src):
    import pandas as pd
    C = {}
    for f in ('sch0', 'sch'):
        d = pd.read_parquet(f'{src}/{f}.parquet', columns=['home_id', 'away_id', 'home_conference_id', 'away_conference_id'])
        for s in ('home', 'away'):
            q = d[[s + '_id', s + '_conference_id']].dropna().drop_duplicates()
            for t, c in q.itertuples(index=False): C[(f, str(int(float(t))))] = str(int(float(c)))
    return C


def main(src, out):
    W = os.path.join(src, 'work'); lp = os.path.join(out, 'spread_lines.json'); LN = json.load(open(lp)); SP, none = LN['sp'], set(LN['none'])
    E = json.load(gzip.open(f'{W}/espn_games.json.gz', 'rt')); U = json.load(gzip.open(f'{W}/upcoming.json.gz', 'rt')); J = json.load(open(f'{W}/out.json'))['games']
    ask = [] if os.environ.get('WCBB_OFFLINE') else [g['id'] for g in E if g['day'] > LN['seeded'] and g['id'] not in SP and g['id'] not in none]
    with ThreadPoolExecutor(16) as ex: R = dict(ex.map(fetch, ask))
    old = (date.today() - timedelta(days=3)).isoformat(); day = {g['id']: g['day'] for g in E}
    for i, r in R.items():
        if r == 'ERR': continue
        c = r and (r['close'] if r['close'] is not None else r['now'])
        if r and c is not None: SP[i] = [r['open'], c]
        elif day[i] < old: none.add(i)
    json.dump(dict(LN, sp=SP, none=sorted(none)), open(lp, 'w'), separators=(',', ':'))
    C = conferences(src); mx = max(g['season'] for g in E)
    for g in E:
        for s in ('home', 'away'): g[s]['conf'] = C.get(('sch' if g['season'] == mx else 'sch0', g[s]['id']))
    S = os.path.join(src, 'spreads'); os.makedirs(S, exist_ok=True)
    for n, o in (('espn_games', E), ('upcoming', U), ('an_games', [dict(id=i, sp_open=v[0], sp_close=v[1]) for i, v in SP.items()])): json.dump(o, gzip.open(f'{S}/{n}.json.gz', 'wt'))
    json.dump(dict(games=[dict({k: g[k] for k in ('id', 'season', 'day', 'neutral', 'nonD1', 'ot', 'home', 'away')}, an=g['id']) for g in J]), open(f'{S}/games.json', 'w'))
    pp = os.path.join(out, 'spread_prior.json'); PR = json.load(open(pp)); prior = PR.get(str(mx - 2))   # ratings from the season before the two in the data
    if prior is None: print('WARNING: no starting ratings for', mx - 2)
    rows, up = M.build(S, f'{S}/games.json', prior)
    PR[str(mx - 1)] = {k: {t: round(v, 2) for t, v in d.items()} for k, d in M.ENDS[mx - 1].items()}; json.dump(PR, open(pp, 'w'), separators=(',', ':'))
    T = {g['id']: g for g in json.load(open(f'{out}/model.json'))['games']}; K = {(x['date'], x['home'], x['away']): x for x in up}; res = []
    for u in U:
        x, t = K.get((u['day'], u['home']['name'], u['away']['name'])), T.get(u['id'])
        if x and t: res.append(dict({k: t[k] for k in ('id', 't', 'h', 'a', 'hn', 'an', 'neu', 'fresh')}, ok=x['ok'], f=x['v2']))
    json.dump(dict(built=datetime.now(timezone.utc).isoformat(timespec='seconds'), games=res), open(f'{out}/spreads.json', 'w'), separators=(',', ':'))
    print('lines', len(SP), 'asked', len(ask), 'failed', sum(v == 'ERR' for v in R.values()), '| upcoming', len(res), 'eligible', sum(x['ok'] for x in res))
    return rows


if __name__ == '__main__': main(*sys.argv[1:3])
