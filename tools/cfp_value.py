"""CFP futures value: Kalshi's title and advancement prices against the sportsbooks' own numbers (Aidan, Dec 4 2026: "Do anything
you think" for the playoff, after a backtest found that rating models, his included, don't beat CFP lines).

The fair price here comes from the betting market, not a model:
  1. Market ratings: every FBS game's closing spread this season (cfbfastR betting data) fit as team rating differences plus a
     home edge (least squares, light ridge). Backtest: for the 2024 and 2025 CFP games these ratings landed within 2.7 and 2.6
     points (average) of the real CFP closing lines, before any CFP line existed.
  2. Live lines win: a CFP game with an Action Network consensus spread (book 15) uses that spread instead.
  3. The 12-team bracket (tools/cfp_state.json "bracket": seeds 1-12) is played 40,000 times from those spreads (results spread
     with an SD of 15 points around the line; campus first-round games at the higher seed, later rounds neutral); finished CFP
     games are taken from the schedule.
  4. Kalshi's open college football title / playoff-round markets (public API, read only): edge = fair chance - price - Kalshi's
     fee (0.07 x p x (1 - p) per contract), for both Yes and No. A value = edge 3+ points (percentage points) on a fair chance of
     2%+. Not backtested (no price history); 1 unit max. Units only (GitHub/Discord rule).

usage: python3 tools/cfp_value.py <season> <state in> <state out> [cfb-data/cfp_value.json]   (DISCORD_WEBHOOK env; 'dry' prints)
"""
import json, os, re, sys, time, unicodedata, urllib.request, urllib.parse
from datetime import datetime, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Y = int(sys.argv[1]); SIN, SOUT = sys.argv[2], sys.argv[3]; OUT = sys.argv[4] if len(sys.argv) > 4 else os.path.join(ROOT, 'cfb-data/cfp_value.json')
B = 'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-cfb-data/main/cfb'
SCHED = f'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_{Y}.csv'
AN = f'https://api.actionnetwork.com/web/v2/scoreboard/ncaaf?bookIds=15,30&season={Y}&week=1&seasonType=post'
K = 'https://external-api.kalshi.com/trade-api/v2'
SD = 15.0; N = 40000


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (cfp-value)'}), timeout=40) as r:
                return r.read()
        except Exception:
            if i == tries - 1: raise
            time.sleep(3)


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower()); s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]", ' ', s.replace('&', ' and ')); s = re.sub(r'\bstate\b', 'st', re.sub(r'\s+', ' ', s)).strip()
    return {'ole miss': 'mississippi', 'app st': 'appalachian st', 'uconn': 'connecticut'}.get(s, s).replace(' ', '')


def post(hook, text):
    if not hook or hook == 'dry': print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'cfp-value (prop-card)'}), timeout=30).read(); return True
    except Exception as e:
        print('discord error', e); return False


# ---- 1. market ratings from this season's closing spreads
import io
s = pd.read_csv(io.BytesIO(get(SCHED)), low_memory=False)
bt = pd.read_parquet(io.BytesIO(get(f'{B}/betting/parquet/betting_{Y}.parquet'))).dropna(subset=['home_team_spread']).drop_duplicates('game_id')
g = s[(s.season_type == 'regular') & (s.home_division == 'fbs') & (s.away_division == 'fbs')].merge(bt[['game_id', 'home_team_spread']], on='game_id')
teams = sorted(set(g.home_team) | set(g.away_team)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
A = np.zeros((len(g), n + 1))
for r, (h, a, neu) in enumerate(zip(g.home_team, g.away_team, g.neutral_site.astype(str).str.lower().eq('true'))):
    A[r, ix[h]] = 1; A[r, ix[a]] = -1; A[r, n] = 0 if neu else 1
L = np.eye(n + 1); L[n, n] = 1e-6
sol = np.linalg.solve(A.T @ A + L, A.T @ (-g.home_team_spread.values)); R = dict(zip(teams, sol[:n])); HFA = sol[n]
print(f'market ratings from {len(g)} closing lines; home edge {HFA:.2f}')

# ---- 2. live CFP lines (consensus) and finished CFP games
live = {}
try:
    for gm in json.loads(get(AN)).get('games') or []:
        T = {t['id']: t for t in gm.get('teams', [])}; h, a = T.get(gm['home_team_id'], {}), T.get(gm['away_team_id'], {})
        o = [m for m in ((((gm.get('markets') or {}).get('15') or {}).get('event') or {}).get('spread') or []) if m.get('side') == 'home' and not m.get('is_live')]
        if o: live[(norm(h.get('location')), norm(a.get('location')))] = o[0]['value']   # home spread
except Exception as e:
    print('Action Network lines not read:', e)
post_cfp = s[(s.season_type != 'regular') & s.notes.fillna('').str.contains('Playoff|CFP')]
won = {}
for r in ([] if os.environ.get('IGNORE_RESULTS') else post_cfp[post_cfp.completed == True].itertuples()):
    w, l = (r.home_team, r.away_team) if r.home_points > r.away_points else (r.away_team, r.home_team)
    won[frozenset((w, l))] = w


def spread(h, a, neutral):
    """Expected margin for h (positive = h favored)."""
    for (x, y), v in live.items():
        if x == norm(h) and y == norm(a): return -v
        if x == norm(a) and y == norm(h): return v
    return R.get(h, -10) - R.get(a, -10) + (0 if neutral else HFA)


# ---- 3. simulate the bracket
st = json.load(open(os.environ.get('CFP_STATE') or os.path.join(ROOT, 'tools/cfp_state.json')))
seeds = st.get('bracket') or []
fair = {}
if len(seeds) == 12:
    rng = np.random.default_rng(7)
    rounds = {t: {'qf': 0, 'sf': 0, 'final': 0, 'title': 0} for t in seeds}

    def play(a, b, home=None):
        """a vs b; home=a for a campus first-round game, else neutral."""
        k = frozenset((a, b))
        if k in won: return won[k]
        return a if rng.normal(spread(a, b, home is None), SD) > 0 else b
    S = {i + 1: t for i, t in enumerate(seeds)}
    for _ in range(N):
        r1 = {5: play(S[5], S[12], S[5]), 6: play(S[6], S[11], S[6]), 7: play(S[7], S[10], S[7]), 8: play(S[8], S[9], S[8])}
        qf = [play(S[1], r1[8]), play(S[4], r1[5]), play(S[2], r1[7]), play(S[3], r1[6])]
        for t in [S[1], S[2], S[3], S[4]] + list(r1.values()): rounds[t]['qf'] += 1
        for t in qf: rounds[t]['sf'] += 1
        f = [play(qf[0], qf[1]), play(qf[2], qf[3])]
        for t in f: rounds[t]['final'] += 1
        rounds[play(f[0], f[1])]['title'] += 1
    fair = {t: {k: v / N for k, v in d.items()} for t, d in rounds.items()}

# ---- 4. Kalshi
offers = []
try:
    cur, series = None, []
    for _ in range(20):
        q = {'limit': 200}; q.update({'cursor': cur} if cur else {})
        d = json.loads(get(f'{K}/series?' + urllib.parse.urlencode(q)))
        series += d.get('series') or []; cur = d.get('cursor')
        if not cur: break
    # only the team-level CFP markets (Dec 4 2026 list: KXNCAAF = national champion, KXNCAAFSF = semifinal qualifiers,
    # KXNCAAFQF = quarterfinal qualifiers; a title-game qualifier series is used if Kalshi adds one). Conference champions,
    # FCS, seeding and prop series are not team advancement prices.
    ROUND = {'KXNCAAF': 'title', 'KXNCAAFSF': 'sf', 'KXNCAAFQF': 'qf', 'KXNCAAFFINAL': 'final', 'KXNCAAFCHAMPGAME': 'final'}
    cfb = [x for x in series if x.get('ticker') in ROUND]
    for sr in cfb:
        d = json.loads(get(f"{K}/markets?" + urllib.parse.urlencode({'series_ticker': sr['ticker'], 'status': 'open', 'limit': 1000})))
        rnd = ROUND[sr['ticker']]
        for m in d.get('markets') or []:
            name = m.get('yes_sub_title') or m.get('subtitle') or m.get('title', '')
            offers.append(dict(series=sr['ticker'], series_title=sr.get('title'), round=rnd, ticker=m.get('ticker'), team=name,
                               yes_ask=m.get('yes_ask') if m.get('yes_ask') is not None else (round(float(m['yes_ask_dollars']) * 100) if m.get('yes_ask_dollars') else None),
                               no_ask=m.get('no_ask') if m.get('no_ask') is not None else (round(float(m['no_ask_dollars']) * 100) if m.get('no_ask_dollars') else None), volume=m.get('volume')))
    print(f'Kalshi: {len(cfb)} college football futures series, {len(offers)} open markets:', sorted({o["series"] + " | " + str(o["series_title"]) for o in offers})[:12])
except Exception as e:
    print('Kalshi not read:', e)

# ---- 5. compare
vals = []
for o in offers:
    t = next((x for x in fair if norm(x) == norm(o['team']) or norm(o['team']).startswith(norm(x))), None)
    if not t or not o['round']: continue
    p = fair[t][o['round']]
    for side, ask in (('Yes', o['yes_ask']), ('No', o['no_ask'])):
        if ask is None or not 0 < ask < 100: continue
        q = ask / 100; pp = p if side == 'Yes' else 1 - p
        edge = pp - q - 0.07 * q * (1 - q)
        if edge >= 0.03 and pp >= 0.02:
            vals.append(dict(team=t, round=o['round'], side=side, price=ask, fair=round(pp * 100, 1), edge=round(edge * 100, 1), ticker=o['ticker']))
now = datetime.now(timezone.utc).isoformat(timespec='minutes')
st_out = json.load(open(SIN)) if os.path.exists(SIN) else {}
sent = st_out.setdefault('cfp_value_sent', [])
hook = os.environ.get('DISCORD_WEBHOOK', 'dry')
RN = {'qf': 'reach the quarterfinals', 'sf': 'reach the semifinals', 'final': 'reach the title game', 'title': 'win the title'}
for v in sorted(vals, key=lambda x: -x['edge']):
    k = f"{v['ticker']}|{v['side']}"
    prev = [x for x in sent if x['key'] == k]
    if prev and v['edge'] < max(x['edge'] for x in prev) + 2: continue
    if post(hook, f"**CFP futures value (Kalshi): {v['team']} to {RN[v['round']]}: {v['side']} at {v['price']}c**\n"
                  f"Fair chance from the betting market's own lines: {v['fair']}%; edge after Kalshi's fee {v['edge']} pts. 1 unit max. "
                  f"Not backtested (no price history): the fair price comes from sportsbook spreads, not a model. "
                  f"https://23aatrain.github.io/prop-card/cfp-sim.html"):
        sent.append(dict(key=k, edge=v['edge'], price=v['price'], fair=v['fair'], at=now))
json.dump(st_out, open(SOUT, 'w'), indent=1)
json.dump(dict(updated=now, home_edge=round(HFA, 2), bracket=seeds, fair={t: {k: round(x * 100, 1) for k, x in d.items()} for t, d in fair.items()},
               ratings_top=sorted(((t, round(v, 1)) for t, v in R.items()), key=lambda x: -x[1])[:30], kalshi_markets=len(offers), kalshi_series=sorted({f"{o['series']} | {o['series_title']} | {o['round']}" for o in offers}), values=vals), open(OUT, 'w'), indent=1)
print(f'{len(fair)} bracket teams priced, {len(offers)} Kalshi markets, {len(vals)} values')
