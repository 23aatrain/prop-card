"""NBA Playoff Simulator data (nba-data/sim.json, shown by nba-sim.html), from the NBA Team Grades model.

Usage: python3 -I tools/nba_sim.py TEAM_BOX_THIS.parquet TEAM_BOX_LAST.parquet SCHEDULE_THIS.parquet OUTDIR [N_SIMS]

Plays out every regular-season game left on the ESPN schedule N_SIMS times (default 20,000), then the play-in and the playoffs.
- Each game: the model's margin (grade gap + home court), results spread 13.5 points around it.
- Each run also nudges every team's grade up or down (spread 3.5 points) for the rest of the season: in 2023-24 to 2025-26, grades in
  mid-December missed teams' rest-of-season level by about 4 points (trades, injuries, tanking), so a single fixed grade would
  make the odds too sure of themselves.
- Standings tiebreakers: division leader, head-to-head, division record (same division), conference record, then a coin flip
  (the NBA's later steps, like record vs playoff teams, aren't modeled). The NBA Cup final doesn't count in the standings.
- Play-in: 7 hosts 8 (winner is the 7 seed), 9 hosts 10, the 7/8 loser hosts the 9/10 winner for the 8 seed.
- Playoffs: best of seven, 2-2-1-1-1, home court to the better seed (Finals: better record).
Projected bracket = each conference's seeds ordered by average seed in the sim, then the most common full playoff result from those
seeds in 200,000 runs.
"""
import sys, os, json, math, random, collections
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, pandas as pd
import nba_model as M
import nba_inj as NI

TB, TB0, SCH, OUT = sys.argv[1:5]
N = int(sys.argv[5]) if len(sys.argv) > 5 else 20000
PB = sys.argv[6] if len(sys.argv) > 6 else None      # player box scores (injuries)
INJ = sys.argv[7] if len(sys.argv) > 7 else None     # nba-data/injuries/latest.json
GSD, TAU = 13.5, 3.5
ET = 'America/New_York'
rng = np.random.default_rng(2027)
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))

DIV = {'Atlantic': ['BOS', 'BKN', 'NY', 'PHI', 'TOR'], 'Central': ['CHI', 'CLE', 'DET', 'IND', 'MIL'],
       'Southeast': ['ATL', 'CHA', 'MIA', 'ORL', 'WSH'], 'Northwest': ['DEN', 'MIN', 'OKC', 'POR', 'UTAH'],
       'Pacific': ['GS', 'LAC', 'LAL', 'PHX', 'SAC'], 'Southwest': ['DAL', 'HOU', 'MEM', 'NO', 'SA']}
TEAMS = sorted(t for ts in DIV.values() for t in ts); TI = {t: i for i, t in enumerate(TEAMS)}; T = len(TEAMS)
DIVI = np.array([[k for k, (d, ts) in enumerate(DIV.items()) if t in ts][0] for t in TEAMS])
CONFI = (DIVI >= 3).astype(int)   # 0 East, 1 West
CONFN = ['East', 'West']

g, g0 = M.load_games(TB), M.load_games(TB0)
IJ = NI.Injuries(PB, INJ) if PB else None
if IJ: g = IJ.past(g)   # full-strength ratings (Dec 14 2026)
_sb = pd.read_parquet(SCH)
B2BF = M.b2b_flags(pd.DataFrame({'gid': _sb.id.astype(int), 'dt': pd.to_datetime(_sb.date, utc=True), 'home': _sb.home_abbreviation, 'away': _sb.away_abbreviation}))
if 'ah' not in g: g['ah'] = 0.0; g['aa'] = 0.0
g['ah'] = g.ah + M.B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.home)])
g['aa'] = g.aa + M.B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.away)])
T0 = sorted(set(g0.home) | set(g0.away))
PRIOR = M.season_prior(M.solve(g0[g0.stype == 2], T0, g0.dt.max() + pd.Timedelta(days=1), None, {**M.P, 'HALF': 1e9}), T0, TEAMS)
now = pd.Timestamp.now(tz=ET)
rat = M.solve(g, TEAMS, now, PRIOR)
GR = M.grades(rat)
HCA = float(rat['h'] * rat['lgp'] / 100)

s = pd.read_parquet(SCH)
s['dt'] = pd.to_datetime(s.date, utc=True).dt.tz_convert(ET)
s = s[(s.season_type == 2) & (s.type_abbreviation != 'CC') & s.home_abbreviation.isin(TI) & s.away_abbreviation.isin(TI)]
LOGO = {}; NAME = {}
for side in ('home', 'away'):
    for a, l, n in s[[f'{side}_abbreviation', f'{side}_logo', f'{side}_short_display_name']].drop_duplicates().itertuples(index=False):
        LOGO[a], NAME[a] = l, n
done = s[s.status_type_completed]
left = s[~s.status_type_completed].sort_values('dt')

# ---- current standings pieces ----
W0 = np.zeros(T, int); L0 = np.zeros(T, int); CW0 = np.zeros(T, int); CL0 = np.zeros(T, int); DW0 = np.zeros(T, int); DL0 = np.zeros(T, int)
H2H0 = np.zeros((T, T), int)
for x in done.itertuples():
    h, a = TI[x.home_abbreviation], TI[x.away_abbreviation]
    w, l = (h, a) if float(x.home_score) > float(x.away_score) else (a, h)
    W0[w] += 1; L0[l] += 1; H2H0[w, l] += 1
    if CONFI[w] == CONFI[l]: CW0[w] += 1; CL0[l] += 1
    if DIVI[w] == DIVI[l]: DW0[w] += 1; DL0[l] += 1

LH = left.home_abbreviation.map(TI).values; LA = left.away_abbreviation.map(TI).values
LNEU = left.neutral_site.fillna(False).astype(bool).values
G = len(left)
base = GR[LH] - GR[LA] + np.where(LNEU, 0, HCA)
# injuries: players on ESPN's report (or who sat out last game) count against the games they're expected to miss
INJ_GAMES = 0
if IJ:
    nth = {}; today = now.strftime('%Y-%m-%d')
    for k, x in enumerate(left.itertuples()):
        days = (x.dt.normalize() - now.normalize()).days
        adj = []
        for t in (x.home_abbreviation, x.away_abbreviation):
            n = nth.get(t, 0); nth[t] = n + 1
            adj.append(IJ.upcoming(t, days, n, today)[0] if days <= 14 else 0.0)
        base[k] -= adj[0] - adj[1]; INJ_GAMES += (adj[0] + adj[1]) > 0
for k, x in enumerate(left.itertuples()):   # back-to-backs for every game left
    base[k] -= M.B2B * (B2BF.get((int(x.id), x.home_abbreviation), 0) - B2BF.get((int(x.id), x.away_abbreviation), 0))

# ---- regular season, vectorized over runs ----
noise = rng.normal(0, TAU, (N, T))
mu = base[None, :] + noise[:, LH] - noise[:, LA]
homewin = (mu + rng.normal(0, GSD, (N, G))) > 0                         # N x G
Wn = np.tile(W0, (N, 1)); Ln = np.tile(L0, (N, 1))
same_conf = CONFI[LH] == CONFI[LA]; same_div = DIVI[LH] == DIVI[LA]
CW = np.tile(CW0, (N, 1)).astype(float); CL = np.tile(CL0, (N, 1)).astype(float)
DW = np.tile(DW0, (N, 1)).astype(float); DL = np.tile(DL0, (N, 1)).astype(float)
Hw = homewin.astype(int); Aw = 1 - Hw
oh = np.zeros((G, T)); oh[np.arange(G), LH] = 1
oa = np.zeros((G, T)); oa[np.arange(G), LA] = 1
Wn = Wn + Hw @ oh + Aw @ oa; Ln = Ln + Aw @ oh + Hw @ oa
CW += (Hw * same_conf) @ oh + (Aw * same_conf) @ oa; CL += (Aw * same_conf) @ oh + (Hw * same_conf) @ oa
DW += (Hw * same_div) @ oh + (Aw * same_div) @ oa; DL += (Aw * same_div) @ oh + (Hw * same_div) @ oa
# head-to-head among remaining games: keep per pair index for tiebreaks
pairs = collections.defaultdict(list)
for k in range(G): pairs[(LH[k], LA[k])].append(k)

def h2h(run, i, j):
    """Wins of i over j (finished + this run)."""
    w = H2H0[i, j]
    for k in pairs.get((i, j), ()): w += homewin[run, k]
    for k in pairs.get((j, i), ()): w += not homewin[run, k]
    return w

pct = lambda w, l: w / max(1, w + l)

def order(run, group):
    """Order a conference's teams by record with NBA-style tiebreakers."""
    W, L = Wn[run], Ln[run]
    # division leaders in this run
    leaders = set()
    for d in set(DIVI[group]):
        mem = [t for t in group if DIVI[t] == d]
        top = max(pct(W[t], L[t]) for t in mem)
        tied = [t for t in mem if pct(W[t], L[t]) == top]
        leaders.add(resolve(run, tied, set())[0] if len(tied) > 1 else tied[0])
    by = collections.defaultdict(list)
    for t in group: by[round(pct(W[t], L[t]), 6)].append(t)
    out = []
    for p in sorted(by, reverse=True):
        ts = by[p]
        out += resolve(run, ts, leaders) if len(ts) > 1 else ts
    return out

def resolve(run, ts, leaders):
    if len(ts) == 1: return ts
    keys = {}
    for t in ts:
        others = [u for u in ts if u != t]
        hw = sum(h2h(run, t, u) for u in others); hl = sum(h2h(run, u, t) for u in others)
        one_div = len(set(DIVI[ts])) == 1
        keys[t] = (t in leaders, pct(hw, hl), pct(DW[run, t], DL[run, t]) if one_div else 0, pct(CW[run, t], CL[run, t]), random.random())
    return sorted(ts, key=lambda t: keys[t], reverse=True)

def pwin(h, a, nz, neutral=False):
    m = GR[h] - GR[a] + nz[h] - nz[a] + (0 if neutral else HCA)
    return Phi(m / GSD)

def series(hi, lo, nz):
    """Best of seven, hi has home court (games 1, 2, 5, 7). Returns (winner, games)."""
    ph, pa = pwin(hi, lo, nz), 1 - pwin(lo, hi, nz)
    w1 = w2 = 0; n = 0
    for home in (1, 1, 0, 0, 1, 0, 1):
        n += 1
        if random.random() < (ph if home else pa): w1 += 1
        else: w2 += 1
        if w1 == 4 or w2 == 4: break
    return (hi, n) if w1 == 4 else (lo, n)

def game(h, a, nz):
    return h if random.random() < pwin(h, a, nz) else a

def postseason(seeds, nz, rec, log=None):
    """seeds[c] = list of 10 team ids. Returns dict of round results. log collects (round, matchup, winner, games)."""
    res = {'po': set(), 'r2': set(), 'cf': set(), 'f': set(), 'ch': None, 'pi': {}}
    champs = []
    for c in (0, 1):
        s10 = list(seeds[c])
        a = game(s10[6], s10[7], nz); b = s10[7] if a == s10[6] else s10[6]
        c9 = game(s10[8], s10[9], nz); e8 = game(b, c9, nz)
        sd = s10[:6] + [a, e8]
        if log is not None: log.append((c, 'pi', (s10[6], s10[7]), a, 1)); log.append((c, 'pi', (s10[8], s10[9]), c9, 1)); log.append((c, 'pi', (b, c9), e8, 1))
        res['pi'][c] = sd
        res['po'].update(sd)
        r1 = []
        for i, j in ((0, 7), (3, 4), (2, 5), (1, 6)):
            w, n = series(sd[i], sd[j], nz); r1.append((w, min(i, j) if w == sd[i] else j, n))
            if log is not None: log.append((c, 'r1', (sd[i], sd[j]), w, n))
        seedof = {t: k for k, t in enumerate(sd)}
        res['r2'].update(w for w, _, _ in r1)
        r2 = []
        for x, y in ((r1[0][0], r1[1][0]), (r1[2][0], r1[3][0])):
            hi, lo = (x, y) if seedof[x] < seedof[y] else (y, x)
            w, n = series(hi, lo, nz); r2.append(w)
            if log is not None: log.append((c, 'r2', (hi, lo), w, n))
        res['cf'].update(r2)
        hi, lo = (r2[0], r2[1]) if seedof[r2[0]] < seedof[r2[1]] else (r2[1], r2[0])
        w, n = series(hi, lo, nz); champs.append(w); res['f'].add(w)
        if log is not None: log.append((c, 'cf', (hi, lo), w, n))
    e, wst = champs
    hi, lo = (e, wst) if rec[e] >= rec[wst] else (wst, e)
    w, n = series(hi, lo, nz); res['ch'] = w
    if log is not None: log.append((2, 'f', (hi, lo), w, n))
    return res

random.seed(2027)
SEEDC = np.zeros((T, 16)); TOP6 = np.zeros(T); PI = np.zeros(T); PO = np.zeros(T); R2 = np.zeros(T); CF = np.zeros(T); FN = np.zeros(T); CH = np.zeros(T)
DIVW = np.zeros(T); WSUM = np.zeros(T)
SEEDRUN = np.zeros((N, T), int)
groups = [[t for t in range(T) if CONFI[t] == c] for c in (0, 1)]
for run in range(N):
    seeds = {}
    for c in (0, 1):
        o = order(run, groups[c]); seeds[c] = o[:10]
        for k, t in enumerate(o): SEEDC[t, k] += 1; SEEDRUN[run, t] = k + 1
        for d in set(DIVI[groups[c]]):
            mem = [t for t in o if DIVI[t] == d]; DIVW[mem[0]] += 1
    rec = Wn[run] / np.maximum(1, Wn[run] + Ln[run])
    r = postseason(seeds, noise[run], rec)
    for c in (0, 1):
        for t in seeds[c][:6]: TOP6[t] += 1
        for t in seeds[c][6:10]: PI[t] += 1
    for t in r['po']: PO[t] += 1
    for t in r['r2']: R2[t] += 1
    for t in r['cf']: CF[t] += 1
    for t in r['f']: FN[t] += 1
    CH[r['ch']] += 1
WAVG = Wn.mean(0); LAVG = Ln.mean(0)

# ---- projected bracket: seeds by average seed, then the most common full result in 200,000 runs (no grade nudges) ----
avgseed = SEEDRUN.mean(0)
pseeds = {c: sorted(groups[c], key=lambda t: avgseed[t])[:10] for c in (0, 1)}
prec = WAVG / (WAVG + LAVG)
NB = 200000
zero = np.zeros(T)
counts = collections.Counter(); lens = collections.defaultdict(collections.Counter); champ_n = collections.Counter()
for _ in range(NB):
    log = []
    postseason(pseeds, zero, prec, log)
    counts[tuple((c, rd, m, w) for c, rd, m, w, n in log)] += 1
    for c, rd, m, w, n in log: lens[(rd, m, w)][n] += 1
    champ_n[log[-1][3]] += 1
mode, mode_n = counts.most_common(1)[0]

def ln(h, a, neutral=False):   # playoff lines: full strength
    m, tot, _ = M.predict(rat, TI, TEAMS[h], TEAMS[a], neutral)
    return round(m, 1), round(tot, 1)

def sprob(hi, lo):
    """Chance the higher seed wins a best of seven (exact, no nudges)."""
    ph, pa = pwin(hi, lo, zero), 1 - pwin(lo, hi, zero)
    from itertools import product
    p = 0.0
    seq = (1, 1, 0, 0, 1, 0, 1)
    def rec_(i, w, l, pr):
        nonlocal p
        if w == 4: p += pr; return
        if l == 4: return
        q = ph if seq[i] else pa
        rec_(i + 1, w + 1, l, pr * q); rec_(i + 1, w, l + 1, pr * (1 - q))
    rec_(0, 0, 0, 1.0)
    return p

bracket = []
for c, rd, m, w in mode:
    hi, lo = m
    sp, tot = ln(hi, lo, rd == 'f' and False)
    n_common = lens[(rd, m, w)].most_common(1)[0][0] if rd != 'pi' else 1
    p = sprob(hi, lo) if rd != 'pi' else pwin(hi, lo, zero)
    bracket.append(dict(c=c, rd=rd, hi=TEAMS[hi], lo=TEAMS[lo], w=TEAMS[w], n=n_common, p=round(p, 3), sp=sp, tot=tot))

def tteam(t):
    return dict(t=TEAMS[t], n=NAME.get(TEAMS[t], TEAMS[t]), lg=LOGO.get(TEAMS[t], ''), c=CONFN[CONFI[t]], dv=list(DIV)[DIVI[t]],
                g=round(float(GR[t]), 1), w=int(W0[t]), l=int(L0[t]), pw=round(float(WAVG[t]), 1), pl=round(float(LAVG[t]), 1),
                seed=[round(float(x) / N, 4) for x in SEEDC[t, :15]], avs=round(float(avgseed[t]), 2),
                top6=round(TOP6[t] / N, 4), pi=round(PI[t] / N, 4), po=round(PO[t] / N, 4), r2=round(R2[t] / N, 4), cf=round(CF[t] / N, 4),
                fn=round(FN[t] / N, 4), ch=round(CH[t] / N, 4), div=round(DIVW[t] / N, 4))

# ---- biggest games in the next 7 days: how much a win moves each side's odds of a top-6 seed and of a top-10 spot ----
TOP6_RUN = SEEDRUN <= 6; TOP10_RUN = SEEDRUN <= 10
big = []
for k, x in enumerate(left.itertuples()):
    if x.dt >= now + pd.Timedelta(days=7): break
    hw = homewin[:, k]
    if hw.all() or (~hw).all(): continue
    h, a = LH[k], LA[k]
    sw = lambda R, i: float(R[hw, i].mean() - R[~hw, i].mean())   # home win minus away win
    sides = [dict(t=TEAMS[i], top6=round(abs(sw(TOP6_RUN, i)), 3), top10=round(abs(sw(TOP10_RUN, i)), 3)) for i in (h, a)]
    sp, tt = ln(h, a, bool(LNEU[k]))
    big.append(dict(t=x.dt.isoformat(), h=TEAMS[h], a=TEAMS[a], ph=round(float(hw.mean()), 3), sp=sp, tot=tt,
                    sw=round(sum(z['top6'] + z['top10'] for z in sides), 3), sides=sides))
big.sort(key=lambda z: -z['sw'])

# this week's games use the injury-adjusted margin
for z in big:
    k = next(i for i, x in enumerate(left.itertuples()) if x.dt.isoformat() == z['t'] and x.home_abbreviation == z['h'])
    z['sp'] = round(float(base[k]), 1)
out = dict(inj_games=int(INJ_GAMES), updated=now.strftime('%a %b %-d, %-I:%M %p ET'), n=N, nb=NB, mode_n=mode_n, left=G, hca=round(HCA, 2), gsd=GSD, tau=TAU,
           teams=sorted([tteam(t) for t in range(T)], key=lambda z: (-z['ch'], -z['fn'], -z['po'])),
           pseeds={CONFN[c]: [TEAMS[t] for t in pseeds[c]] for c in (0, 1)}, bracket=bracket,
           champ_proj={TEAMS[t]: round(v / NB, 4) for t, v in champ_n.most_common(8)}, big=big[:12])
json.dump(out, open(f'{OUT}/sim.json', 'w'), separators=(',', ':'))
print(f"NBA sim: {N} runs, {G} games left, favorite {out['teams'][0]['t']} {out['teams'][0]['ch']:.1%}, projected champ {bracket[-1]['w']} -> {OUT}/sim.json")
