"""2026 CFP Simulator page (cfp-sim.html) from the CFB model's team grades.

Usage: python3 -I tools/cfp_sim.py cfb-data/grades.csv SCHEDULE.csv tools/cfp_state.json cfp-sim.html

SCHEDULE.csv = this season's cfbfastR schedule (https://raw.githubusercontent.com/sportsdataverse/
cfbfastR-data/main/schedules/csv/cfb_schedules_<season>.csv), downloaded fresh so finished games count.
Simulates the rest of the regular season, the conference title games, the committee's picks and the
12-team playoff 20,000 times, plus a "favorites win" bracket run 200,000 times.

Win chances: grade gap (+ home edge for home games) as the model's spread, results spread with an
SD of 15.5 points (about how the model's misses land). Title-game spots not yet set: conference record,
then head-to-head, then grade (an approximation of real tiebreakers). Committee: the latest CFP ranking
(tools/cfp_state.json); a loss drops a ranked team ~5 spots, a title-game loss ~2.5, a title-game win
lifts it ~2, plus noise. Field: 4 power champions + top Group of 6 champion + next 7; top 4 get byes.
Once tools/cfp_state.json has a bracket, only the playoff is simulated.

Finished playoff games (Dec 20 2026, Aidan: "update the CFB Sim now and after each game"): a CFP game that is final in
SCHEDULE.csv, or in cfb-data/cfp_results.json (next to grades.csv; written from ESPN's scoreboard by tools/cfp_live.py in
the cfp-sim GitHub Action), always goes to its real winner, and the bracket shows the final score in place of the odds.

Players out, round by round (Dec 5 2026, Aidan: "factor in when players will return from injury"): absences in
cfb-data/cfb_absences.json (next to grades.csv) count only in the rounds they miss. An entry with "back_for" (first round,
quarterfinal, semifinal or title game) plays from that round on; one without it (opt-outs, portal, season-ending injuries)
misses every round. Each round's team value comes from tools/cfb_optouts.py (7.0 x rushing+receiving share + 5.2 x tackle
share + 3.8 if the main QB, how far 2024-25 bowl and CFP lines moved for absences) and is taken off that team's grade for
that round's games only. The committee's seeding is unchanged.

Lines and totals (added Dec 1 2026 at Aidan's request): if cfb-data/cfp_pairs.json (next to grades.csv; built by
tools/build_cfp_pairs.py from the weekly model run) is there, every bracket game shows the betting model's own
spread and over/under for that matchup (campus games with the host's home edge, later rounds with the closer team's distance edge), and the
conference title games show this week's listed line and total beside the model's. Win chances are unchanged.
"""
import sys, json, collections, datetime, html, os
import numpy as np, pandas as pd
from math import erf, sqrt

GPATH, SPATH, STATE, OUT = sys.argv[1:5]
TPL = __file__.replace('cfp_sim.py', 'cfp_sim_template.html')
g = pd.read_csv(GPATH).set_index('team'); GR = g.grade.to_dict(); HE = g.home_edge.to_dict(); SD = 15.5
st = json.load(open(STATE))
PP = os.path.join(os.path.dirname(os.path.abspath(GPATH)), 'cfp_pairs.json')
PR = json.load(open(PP)) if os.path.exists(PP) else None
PI = {t: i for i, t in enumerate(PR['teams'])} if PR else {}
def pget(key, a, b):
    return PR[key][PI[a]][PI[b]] if PR and a in PI and b in PI else None
def mline(a, b, home=None, site=None):
    m = pget('home' if home == a else 'neutral', a, b)
    if m is None: return None
    if home != a: m = round(m + near(a, b, site), 1)
    return f'{a if m >= 0 else b} -{abs(m):g}' if round(m, 1) != 0 else 'Pick'
# Dec 23 2026 (Aidan): later rounds give the closer team its distance edge (tools/cfb_travel.py), in win chances and lines
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfb_travel
SITES = st.get('bracket_sites', {}) if st.get('bracket') else {}
QS = lambda q: SITES.get('quarterfinal', {}).get(str(q))
SS = lambda i: (SITES.get('semifinal') or [None, None])[i]
TS = SITES.get('title')
_NEAR = {}
def near(a, b, site):   # points toward a
    if not site: return 0.
    k = (a, b, site)
    if k not in _NEAR:
        e = cfb_travel.edge(site, a, b)
        _NEAR[k] = 0. if not e else e['near_pts'] if e['near_team'] == a else -e['near_pts']
    return _NEAR[k]
def mtot(a, b):
    return pget('total', a, b)
def mkt(a, b):
    if not PR: return None
    return PR['market'].get(f'{a}|{b}') or PR['market'].get(f'{b}|{a}')
gr = lambda t: GR.get(t, 35.0)
ROUNDS = ['first round', 'quarterfinal', 'semifinal', 'title game']
OUTR = [dict() for _ in ROUNDS]; ABS = []   # OUTR[k][team] = grade points missing in round k
def grk(t, k=None): return gr(t) - (OUTR[k].get(t, 0.) if k is not None else 0.)
def ph(h, a, neutral, k=None, site=None):
    d = grk(h, k) - grk(a, k) + (near(h, a, site) if neutral else HE.get(h, 2.5)); return 0.5 * (1 + erf(d / SD / sqrt(2)))
s = pd.read_csv(SPATH, low_memory=False)
AP = os.path.join(os.path.dirname(os.path.abspath(GPATH)), 'cfb_absences.json')
ABS = [x for x in (json.load(open(AP)).get('absences', []) if os.path.exists(AP) else []) if x.get('team') and x.get('player')]
if ABS:
    import subprocess, tempfile, csv as _csv
    def back_idx(x):
        b = str(x.get('back_for') or '').strip().lower()
        return ROUNDS.index(b) if b in ROUNDS else 99
    td = tempfile.mkdtemp(); done_sets = {}
    for k in range(len(ROUNDS)):
        out_now = tuple(sorted((x['team'], x['player']) for x in ABS if back_idx(x) > k))
        if out_now not in done_sets:
            v = {}
            if out_now:
                fi, fo = os.path.join(td, f'in{k}.txt'), os.path.join(td, f'out{k}.csv')
                open(fi, 'w').write(''.join(f'{t}|{pn}|\n' for t, pn in out_now))
                r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cfb_optouts.py'), str(int(s.season.max())), fi, fo], capture_output=True, text=True)
                if r.returncode: print('absence values failed:', (r.stdout + r.stderr)[-400:])
                else: v = {x['team']: float(x['est_points'] or 0) for x in _csv.DictReader(open(fo))}
            done_sets[out_now] = v
        OUTR[k] = done_sets[out_now]
    print('players out by round (points):', [{t: p for t, p in o.items() if p} for o in OUTR])
FBS = set(s[s.home_division == 'fbs'].home_team) | set(s[s.away_division == 'fbs'].away_team)
conf = {}
for r in s.itertuples():
    if r.home_division == 'fbs': conf[r.home_team] = r.home_conference
    if r.away_division == 'fbs': conf[r.away_team] = r.away_conference
isccg = s.notes.fillna('').str.contains('Championship') & (s.season_type == 'regular')
reg = s[(s.season_type == 'regular') & ~isccg & (s.home_team != 'Army') | ((s.season_type == 'regular') & ~isccg & (s.week < 15))]
reg = reg[~reg.index.duplicated()]
past = reg[reg.completed == True]; left = reg[reg.completed != True]
W = collections.Counter(); L = collections.Counter(); CW = collections.Counter(); CL = collections.Counter(); H2H = {}
def add(w, l, ic, cf, W, L, CW, CL, H):
    W[w] += 1; L[l] += 1
    if ic: CW[(cf, w)] += 1; CL[(cf, l)] += 1; H[(w, l)] = 1
for r in past.itertuples():
    w, l = (r.home_team, r.away_team) if r.home_points > r.away_points else (r.away_team, r.home_team)
    add(w, l, bool(r.conference_game) and r.home_conference == r.away_conference, r.home_conference, W, L, CW, CL, H2H)
games = [(r.home_team, r.away_team, bool(r.neutral_site), bool(r.conference_game) and r.home_conference == r.away_conference, r.home_conference,
          ph(r.home_team, r.away_team, bool(r.neutral_site))) for r in left.itertuples() if r.home_team in FBS or r.away_team in FBS]
CCG = dict(st.get('ccg', {}))
for r in s[isccg].itertuples():
    if r.home_division == 'fbs' and r.away_division == 'fbs': CCG[r.home_conference if r.home_conference == r.away_conference else conf[r.home_team]] = [r.home_team, r.away_team]
ccg_done = {}
for r in s[isccg & (s.completed == True)].itertuples():
    ccg_done[conf[r.home_team]] = r.home_team if r.home_points > r.away_points else r.away_team
RANK = st['ranking']; RK = {t: i + 1 for i, t in enumerate(RANK)}
for i, t in enumerate(sorted([t for t in FBS if t not in RK], key=lambda t: -gr(t))): RK[t] = 26 + i * 0.5
P4 = ['SEC', 'Big Ten', 'Big 12', 'ACC']; G6 = ['American Athletic', 'Conference USA', 'Mid-American', 'Mountain West', 'Pac-12', 'Sun Belt']
CONFS = [c for c in P4 + G6 if any(conf.get(t) == c for t in FBS)]
def pick2(cf, cw, cl, h2h):
    pct = lambda t: cw[(cf, t)] / max(1, cw[(cf, t)] + cl[(cf, t)])
    T = sorted([t for t in FBS if conf.get(t) == cf], key=lambda t: (-pct(t), -gr(t)))
    tied = [t for t in T[1:] if pct(t) == pct(T[1])]
    if len(tied) == 2 and h2h.get((tied[1], tied[0])): tied = tied[::-1]
    return T[0], tied[0]
def season(rng, chalk=False):
    w, l, cw, cl, h2h, res = W.copy(), L.copy(), CW.copy(), CL.copy(), dict(H2H), []
    for h, a, neu, ic, cf, p in games:
        hw = p >= .5 if chalk else rng.random() < p
        wi, lo = (h, a) if hw else (a, h); add(wi, lo, ic, cf, w, l, cw, cl, h2h); res.append((h, a, wi, p))
    lost = {lo for h, a, wi, p in res for lo in (h, a) if lo != wi}
    part = {c: tuple(CCG[c]) if c in CCG else pick2(c, cw, cl, h2h) for c in CONFS}
    champ = {}
    for c, (a, b) in part.items():
        if c in ccg_done: champ[c] = ccg_done[c]; continue
        p = ph(a, b, True); champ[c] = (a if p >= .5 else b) if chalk else (a if rng.random() < p else b)
    sc = {}
    for t in FBS:
        r = RK[t] + ((5 if RK[t] <= 25 else 2) if t in lost else 0)
        for c, (a, b) in part.items():
            if t in (a, b) and c not in ccg_done: r += -2 if champ[c] == t else 2.5
        sc[t] = r + (0 if chalk else rng.normal(0, 1.5))
    order = sorted(FBS, key=lambda t: (sc[t], RK[t]))
    autos = [champ[c] for c in P4 if c in champ] + [min([champ[c] for c in G6 if c in champ], key=lambda t: sc[t])]
    field = list(dict.fromkeys(autos))
    for t in order:
        if len(field) >= 12: break
        if t not in field: field.append(t)
    return sorted(field, key=lambda t: (sc[t], RK[t])), part, champ, res
R1 = [(8, 9, 1), (5, 12, 4), (6, 11, 3), (7, 10, 2)]
RES = {}   # frozenset({a, b}) -> (winner, {team: points}) for finished CFP games
def _addres(a, b, pa, pb):
    try: pa, pb = int(float(pa)), int(float(pb))
    except (TypeError, ValueError): return
    if a != b and pa != pb: RES[frozenset((a, b))] = (a if pa > pb else b, {a: pa, b: pb})
_BT = set(st.get('bracket') or [])
_cfp = s.notes.fillna('').astype(str).str.contains('College Football Playoff')
if 'playoff.competition' in s.columns: _cfp |= s['playoff.competition'].fillna('').astype(str).str.contains('Playoff')
for _r in s[(s.season_type == 'postseason') & _cfp & (s.completed == True)].itertuples():
    if _r.home_team in _BT and _r.away_team in _BT: _addres(_r.home_team, _r.away_team, _r.home_points, _r.away_points)
_RP = os.path.join(os.path.dirname(os.path.abspath(GPATH)), 'cfp_results.json')
if os.path.exists(_RP):
    for _x in json.load(open(_RP)).get('games', []):
        if _x.get('final') and _x.get('home') in _BT and _x.get('away') in _BT: _addres(_x['home'], _x['away'], _x.get('home_points'), _x.get('away_points'))
print('finished CFP games:', {' vs '.join(sorted(k)): v[0] for k, v in RES.items()})
def playoff(seeds, rng, cnt):
    S = dict(enumerate(seeds, 1))
    def pl(a, b, k, home=None, site=None):
        r = RES.get(frozenset((a, b)))
        if r: return r[0]
        return a if rng.random() < (ph(a, b, False, k) if home == a else ph(a, b, True, k, site)) else b
    r1 = {q: pl(S[h], S[a], 0, S[h]) for h, a, q in R1}
    qf = [(S[q], r1[q], QS(q)) for q in (1, 4, 3, 2)]
    for a, b, _s in qf: cnt[a]['quarterfinal'] += 1; cnt[b]['quarterfinal'] += 1
    wq = [pl(a, b, 1, None, x) for a, b, x in qf]
    for t in wq: cnt[t]['semifinal'] += 1
    f1, f2 = pl(wq[0], wq[1], 2, None, SS(0)), pl(wq[2], wq[3], 2, None, SS(1)); cnt[f1]['title game'] += 1; cnt[f2]['title game'] += 1
    cnt[pl(f1, f2, 3, None, TS)]['champion'] += 1
rng = np.random.default_rng(7); N = 20000; cnt = collections.defaultdict(collections.Counter); ccgc = collections.Counter()
fixed = st.get('bracket') or []
for _ in range(N):
    if fixed: seeds = fixed
    else:
        seeds, part, champ, _r = season(rng)
        for c, (a, b) in part.items():
            ccgc[(c, a, b)] += 1; cnt[champ[c]]['conf champ'] += 1
    for i, t in enumerate(seeds): cnt[t]['make playoff'] += 1; cnt[t]['bye'] += i < 4
    playoff(seeds, rng, cnt)
if fixed: seeds, part, champ, res = fixed, {}, {}, []
else: seeds, part, champ, res = season(rng, chalk=True)
rc = collections.defaultdict(collections.Counter); rng2 = np.random.default_rng(11); M = 200000
for _ in range(M): playoff(seeds, rng2, rc)
run = {t: [100.0 if i < 4 else round(100 * rc[t]['quarterfinal'] / M, 1)] + [round(100 * rc[t][k] / M, 1) for k in ('semifinal', 'title game', 'champion')] for i, t in enumerate(seeds)}
# ---- page
E = lambda x: html.escape(str(x)); inv = {t: i + 1 for i, t in enumerate(seeds)}; S = dict(enumerate(seeds, 1))
def P(a, b, home=None, k=None, site=None):
    r = RES.get(frozenset((a, b)))
    if r: return 1.0 if r[0] == a else 0.0
    return ph(a, b, False, k) if home == a else ph(a, b, True, k, site)
fav = lambda a, b, home=None, k=None, site=None: a if P(a, b, home, k, site) >= .5 else b
def tx(a, b, p):   # chip text: final score once the game is over, else the model's win chance
    r = RES.get(frozenset((a, b)))
    return (str(r[1][a]), str(r[1][b])) if r else (f"{p*100:.0f}%", f"{(1-p)*100:.0f}%")
fin = lambda a, b: ' · <b>Final</b>' if frozenset((a, b)) in RES else ''
def lnrow(a, b, home=None, site=None):
    l, t = mline(a, b, home, site), mtot(a, b); nr = near(a, b, site)
    nt = f'<div class="ln">Closer to home: {E(a if nr > 0 else b)} +{abs(nr):g}</div>' if nr and frozenset((a, b)) not in RES else ''
    if l is None and t is None: return nt
    return '<div class="ln">Model ' + ' · '.join(x for x in (E(l) if l else '', f'O/U {t:g}' if t is not None else '') if x) + '</div>' + nt
chip = lambda sd, t, p, w: f'<div class="tm{" w" if w else ""}"><span class="sd">{sd}</span><span class="nm">{E(t)}</span><span class="pc">{p}</span></div>'
BG = st.get('bracket_games', {}) if fixed else {}
cols = [[], [], [], []]; w1 = {}
for h, a, q in R1:
    th, ta = S[h], S[a]; p = P(th, ta, th, 0); w = fav(th, ta, th, 0); w1[q] = w
    cols[0].append(f'<div class="gm"><div class="gl">First round · at {E(th)}{(" · " + E(BG["first_round"][str(h)])) if BG.get("first_round", {}).get(str(h)) and not fin(th, ta) else ""}{fin(th, ta)}</div>{chip(h, th, tx(th, ta, p)[0], w == th)}{chip(a, ta, tx(th, ta, p)[1], w == ta)}{lnrow(th, ta, th)}</div>')
wq = []
for q in (1, 4, 3, 2):
    a, b = S[q], w1[q]; p = P(a, b, None, 1, QS(q)); w = fav(a, b, None, 1, QS(q)); wq.append(w)
    cols[1].append(f'<div class="gm"><div class="gl">{E(BG["quarterfinal"][str(q)]) if BG.get("quarterfinal", {}).get(str(q)) else "Quarterfinal"}{fin(a, b)}</div>{chip(q, a, tx(a, b, p)[0], w == a)}{chip(inv[b], b, tx(a, b, p)[1], w == b)}{lnrow(a, b, None, QS(q))}</div>')
ws = []
for i, (a, b) in enumerate(((wq[0], wq[1]), (wq[2], wq[3]))):
    p = P(a, b, None, 2, SS(i)); w = fav(a, b, None, 2, SS(i)); sl = BG.get('semifinal'); sl = sl[i] if isinstance(sl, list) else sl; ws.append(w)
    cols[2].append(f'<div class="gm"><div class="gl">Semifinal{(" · " + E(sl)) if sl else ""}{fin(a, b)}</div>{chip(inv[a], a, tx(a, b, p)[0], w == a)}{chip(inv[b], b, tx(a, b, p)[1], w == b)}{lnrow(a, b, None, SS(i))}</div>')
a, b = ws; p = P(a, b, None, 3, TS); ch = fav(a, b, None, 3, TS)
cols[3].append(f'<div class="gm fin"><div class="gl">Title game{(" · " + E(BG["title"])) if BG.get("title") else ""}{fin(a, b)}</div>{chip(inv[a], a, tx(a, b, p)[0], ch == a)}{chip(inv[b], b, tx(a, b, p)[1], ch == b)}{lnrow(a, b, None, TS)}<div class="champ">{"National champion" if fin(a, b) else "Projected champion"}<br><b>{E(ch)}</b>{"" if fin(a, b) else f" · wins it all {run[ch][3]}%"}</div></div>')
bracket = '<div class="bk">' + ''.join(f'<div class="col">{"".join(c)}</div>' for c in cols) + '</div>'
runrows = ''.join(f'<tr><td class="n">{i}</td><td>{E(t)}</td><td class="n">{gr(t)}</td>' + ''.join(f'<td class="n"><span class="bar" style="--v:{v}"></span><span class="v">{"bye" if (k == 0 and i <= 4) else f"{v:.1f}%"}</span></td>' for k, v in enumerate(run[t])) + '</tr>' for i, t in S.items())
pc = lambda t, k: 100 * cnt[t][k] / N
teams = sorted([t for t in cnt if pc(t, 'make playoff') >= 1], key=lambda t: (-pc(t, 'make playoff'), -pc(t, 'champion')))
fullrows = ''.join(f'<tr><td>{E(t)}</td><td class="n">{RK[t] if RK[t] <= 25 else ""}</td><td class="n">{gr(t)}</td><td class="n">{pc(t,"conf champ"):.0f}%</td><td class="n"><span class="bar" style="--v:{pc(t,"make playoff"):.1f}"></span><span class="v">{pc(t,"make playoff"):.1f}%</span></td><td class="n">{pc(t,"bye"):.0f}%</td><td class="n">{pc(t,"semifinal"):.1f}%</td><td class="n">{pc(t,"title game"):.1f}%</td><td class="n b">{pc(t,"champion"):.1f}%</td></tr>' for t in teams)
cc = []
for c, (a, b) in part.items():
    p = ph(a, b, True); cc.append((c, a, b, champ.get(c, a if p >= .5 else b), round(100 * max(p, 1 - p))))
def lcells(a, b, home=None):
    m = mkt(a, b)
    if m: return f'<td>{E(m["spread"])}</td><td>{E(m["model_spread"])}</td><td class="n">{m["total"]:g}</td><td class="n">{m["model_total"]:g}</td>'
    l, t = mline(a, b, home), mtot(a, b)
    return f'<td class="mu">not posted</td><td>{E(l or "")}</td><td class="n mu">—</td><td class="n">{"" if t is None else f"{t:g}"}</td>'
ccrows = ''.join(f'<tr><td>{E(c)}</td><td>{E(a)} vs {E(b)}</td><td><b>{E(x)}</b></td><td class="n">{p}%</td>{lcells(a, b)}</tr>' for c, a, b, x, p in sorted(cc, key=lambda x: (x[0] not in P4, x[0]))) or '<tr><td colspan="8">Conference title games are done.</td></tr>'
picks = sorted([(a, h, wi, round(100 * max(p, 1 - p))) for h, a, wi, p in res if RK.get(h, 99) <= 25 or RK.get(a, 99) <= 25], key=lambda x: x[3])
wkrows = ''.join(f'<tr><td>{E(a)} at {E(h)}</td><td><b>{E(w)}</b></td><td class="n">{p}%</td>{lcells(h, a, h)}</tr>' for a, h, w, p in picks) or '<tr><td colspan="7">No regular-season games left.</td></tr>'
def abs_rows():
    if not ABS: return '<p class="note">No CFP absences logged yet. Opt-outs, portal entries and injuries go in cfb-data/cfb_absences.json; give an injured player a back_for round and he counts only in the rounds before it.</p>'
    def bi(x):
        b = str(x.get('back_for') or '').strip().lower(); return ROUNDS.index(b) if b in ROUNDS else 99
    rows = ''
    for x in sorted(ABS, key=lambda x: (x['team'], x['player'])):
        b = bi(x)
        cells = ''.join(f'<td class="n">{"out" if b > k else "<span class=mu>plays</span>"}</td>' for k in range(len(ROUNDS)))
        rows += f'<tr><td>{E(x["team"])}</td><td>{E(x["player"])}</td><td>{E(x.get("reason", ""))}</td>{cells}</tr>'
    teams_ = sorted({x['team'] for x in ABS})
    tot = ''.join(f'<tr><td>{E(t)}</td><td colspan="2" class="mu">grade points off</td>' + ''.join(f'<td class="n b">{-OUTR[k].get(t, 0):+.1f}</td>' for k in range(len(ROUNDS))) + '</tr>' for t in teams_)
    return ('<div class="tw"><table><thead><tr><th>Team</th><th>Player</th><th>Why</th><th class="n">First round</th><th class="n">Quarterfinal</th>'
            '<th class="n">Semifinal</th><th class="n">Title game</th></tr></thead><tbody>' + rows + tot + '</tbody></table></div>')
today = datetime.date.today().strftime('%b. %-d')
page = open(TPL).read()
import re as _re
if fixed:   # bracket is set: drop the pre-selection sections, keep the playoff ones
    page = _re.sub(r'<!--PRE-->.*?<!--/PRE-->', '', page, flags=_re.S)
    page = page.replace('<!--FIXED-->', '').replace('<!--/FIXED-->', '')
else:
    page = _re.sub(r'<!--FIXED-->.*?<!--/FIXED-->', '', page, flags=_re.S)
    page = page.replace('<!--PRE-->', '').replace('<!--/PRE-->', '')
for k, v in {'{{BRACKET}}': bracket, '{{RUNROWS}}': runrows, '{{FULLROWS}}': fullrows, '{{CCROWS}}': ccrows, '{{WKROWS}}': wkrows,
             '{{RANKDATE}}': E(st.get('ranking_date', '')), '{{UPDATED}}': today, '{{LINESNOTE}}': (f'Lines and totals are your betting model\'s own numbers for each matchup from the {datetime.date.fromisoformat(PR["updated"]).strftime("%b. %-d")} run: campus first-round games include the host\'s home edge; at the neutral sites after that, the closer team gets up to 3 points for distance. Win chances come from the grade gap, so they can differ slightly from the line.' if PR else 'Model lines and totals are not available for this run.'), "{{ABSENCES}}": abs_rows(), '{{MODE}}': ''}.items():
    page = page.replace(k, v)
open(OUT, 'w').write(page)
print('seeds:', seeds); print('champion odds:', {t: run[t][3] for t in seeds})
