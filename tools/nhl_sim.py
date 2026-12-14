"""NHL Playoff Simulator data (nhl-data/sim.json, shown by nhl-sim.html), from the NHL Team Grades model.

Usage: python3 -I tools/nhl_sim.py OUTDIR [N_SIMS]   (run right after tools/nhl_build.py; reads OUTDIR/grades.json and _sim_in.json)

Plays out every regular-season game left N_SIMS times (default 20,000), then the playoffs.
- Each game: expected goals from the model (grades, home ice, back-to-backs; injuries and expected starting goalies for the next
  two weeks), regulation result from those goals, ties go to overtime/shootout (2 points to the winner, 1 to the loser).
- Each run nudges every team's strength up or down (spread TAU goals per game) for the rest of the season, because a December
  rating misses a team's rest-of-season level (trades, injuries, goalies).
- Standings: points, then points %, regulation wins, regulation + overtime wins, wins, goal differential, coin flip
  (head-to-head isn't modeled).
- Playoffs: top 3 in each division plus 2 wild cards per conference. The division winner with more points plays the second wild
  card. Best of seven, 2-2-1-1-1, home ice to the team with more points. Overtime in the playoffs is played to a finish.
"""
import sys, os, json, math, collections
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import nhl_model as M

OUT = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
TAU = 0.28   # 2023-24 to 2025-26: mid-December ratings missed rest-of-season level by 0.25-0.32 goals a game (after sampling noise)
rng = np.random.default_rng(2027)
G = json.load(open(f'{OUT}/grades.json')); IN = json.load(open(f'{OUT}/_sim_in.json'))
TEAMS = [t['t'] for t in G['g']]; TI = {t: i for i, t in enumerate(TEAMS)}; T = len(TEAMS)
TM = {t['t']: t for t in G['g']}
DIVS = ['Atlantic', 'Metropolitan', 'Central', 'Pacific']
DIVI = np.array([DIVS.index(TM[t]['dv']) for t in TEAMS]); CONFI = (DIVI >= 2).astype(int); CONFN = ['East', 'West']
O = np.array(IN['O']); D = np.array(IN['D']); LG, HCA = IN['lg'], IN['h']   # in TEAMS order

# ---- current standings ----
W0 = np.array([TM[t]['w'] for t in TEAMS]); L0 = np.array([TM[t]['l'] for t in TEAMS]); OT0 = np.array([TM[t]['otl'] for t in TEAMS])
RW0 = np.array([TM[t]['rw'] for t in TEAMS]); ROW0 = np.array([TM[t]['row'] for t in TEAMS])
GD0 = np.array([TM[t]['gd'] * TM[t]['gp'] for t in TEAMS])

left = IN['left']   # [home, away, extra home goals, extra away goals] (injuries, goalies, back-to-backs)
LH = np.array([TI[x[0]] for x in left]); LA = np.array([TI[x[1]] for x in left]); NG = len(left)
XH = np.array([x[2] for x in left]); XA = np.array([x[3] for x in left])

nz = rng.normal(0, TAU, (N, T))   # goal-differential nudge per team per run (half to offense, half to defense)
lh = np.maximum(0.8, LG + O[LH] - D[LA] + HCA / 2 + XH + (nz[:, LH] - nz[:, LA]) / 2)
la = np.maximum(0.8, LG + O[LA] - D[LH] - HCA / 2 + XA + (nz[:, LA] - nz[:, LH]) / 2)
gh = rng.poisson(lh); ga = rng.poisson(la)                     # N x NG regulation goals
tie = gh == ga
# independent Poisson under-counts ties: turn a share of one-goal games into ties so about OT_SHARE go to overtime
one = np.abs(gh - ga) == 1
need = np.clip((M.OT_SHARE - tie.mean()) / max(1e-9, one.mean()), 0, 1)
flip = one & (rng.random(gh.shape) < need)
gh = np.where(flip & (gh > ga), ga, gh); ga = np.where(flip & (ga > gh), gh, ga); tie = gh == ga
ph_ot = 0.5 + (lh / (lh + la) - 0.5) * 0.6
so = tie & (rng.random(gh.shape) < 0.38)                       # about 38% of overtime games reach a shootout
hw = np.where(tie, rng.random(gh.shape) < ph_ot, gh > ga)

oh = np.zeros((NG, T)); oh[np.arange(NG), LH] = 1
oa = np.zeros((NG, T)); oa[np.arange(NG), LA] = 1
Hw = hw.astype(float); Aw = 1 - Hw; Tf = tie.astype(float); Rf = 1 - Tf; Sf = so.astype(float)
W = W0 + Hw @ oh + Aw @ oa
OTL = OT0 + (Aw * Tf) @ oh + (Hw * Tf) @ oa
PTS = 2 * W + OTL
RW = RW0 + (Hw * Rf) @ oh + (Aw * Rf) @ oa
ROW = ROW0 + (Hw * (1 - Sf)) @ oh + (Aw * (1 - Sf)) @ oa
GP = W0 + L0 + OT0 + np.bincount(np.r_[LH, LA], minlength=T)
gdh = (gh - ga) + np.where(tie, np.where(hw, 1, -1), 0)
GD = GD0 + gdh @ oh - gdh @ oa
key = PTS * 1e9 + RW * 1e6 + ROW * 1e3 + W + GD * 1e-3 + rng.random((N, T)) * 1e-6   # same games played for everyone at the end


def pwin(i, j, nzr, home=True):
    """Playoff game: chance i beats j (overtime to a finish)."""
    a = LG + O[i] - D[j] + (HCA / 2 if home else -HCA / 2) + (nzr[i] - nzr[j]) / 2
    b = LG + O[j] - D[i] - (HCA / 2 if home else -HCA / 2) + (nzr[j] - nzr[i]) / 2
    p = M.probs(max(.8, a), max(.8, b))
    return p['ph']


PW = {}
def series(hi, lo, nzr, run=None):
    """Best of seven, hi has home ice (games 1, 2, 5, 7). Exact chance hi wins, then draw."""
    k = (hi, lo, run)
    if k not in PW:
        ph, pa = pwin(hi, lo, nzr, True), pwin(hi, lo, nzr, False)
        seq = (1, 1, 0, 0, 1, 0, 1); p = 0.0
        def rec(i, w, l, pr):
            nonlocal p
            if w == 4: p += pr; return
            if l == 4: return
            q = ph if seq[i] else pa
            rec(i + 1, w + 1, l, pr * q); rec(i + 1, w, l + 1, pr * (1 - q))
        rec(0, 0, 0, 1.0); PW[k] = p
    return PW[k]


def seeds(run):
    """Per conference: [(div winner A, its bracket), ...] as two division brackets of four."""
    out = {}
    for c in (0, 1):
        ds = [d for d in range(4) if (d >= 2) == bool(c)]
        top3 = {d: sorted([t for t in range(T) if DIVI[t] == d], key=lambda t: -key[run, t])[:3] for d in ds}
        rest = sorted([t for t in range(T) if CONFI[t] == c and not any(t in v for v in top3.values())], key=lambda t: -key[run, t])
        wc = rest[:2]
        d1, d2 = sorted(ds, key=lambda d: -key[run, top3[d][0]])
        out[c] = dict(br=[[top3[d1][0], wc[1], top3[d1][1], top3[d1][2]], [top3[d2][0], wc[0], top3[d2][1], top3[d2][2]]], wc=wc, top3=top3)
    return out


def play(run, sd, nzr, log=None):
    res = dict(po=set(), r2=set(), cf=set(), f=set(), ch=None)
    champs = []
    for c in (0, 1):
        winners = []
        for br in sd[c]['br']:
            res['po'].update(br)
            r1 = []
            for a, b in ((br[0], br[1]), (br[2], br[3])):
                hi, lo = (a, b) if key[run, a] >= key[run, b] else (b, a)
                w = hi if rng.random() < series(hi, lo, nzr, run) else lo; r1.append(w)
                if log is not None: log.append((c, 'r1', hi, lo, w))
            hi, lo = (r1[0], r1[1]) if key[run, r1[0]] >= key[run, r1[1]] else (r1[1], r1[0])
            res['r2'].update(r1)
            w = hi if rng.random() < series(hi, lo, nzr, run) else lo; winners.append(w)
            if log is not None: log.append((c, 'r2', hi, lo, w))
        res['cf'].update(winners)
        hi, lo = (winners[0], winners[1]) if key[run, winners[0]] >= key[run, winners[1]] else (winners[1], winners[0])
        w = hi if rng.random() < series(hi, lo, nzr, run) else lo; champs.append(w); res['f'].add(w)
        if log is not None: log.append((c, 'cf', hi, lo, w))
    hi, lo = (champs[0], champs[1]) if key[run, champs[0]] >= key[run, champs[1]] else (champs[1], champs[0])
    res['ch'] = hi if rng.random() < series(hi, lo, nzr, run) else lo
    if log is not None: log.append((2, 'f', hi, lo, res['ch']))
    return res


C = {k: np.zeros(T) for k in ('div', 'po', 'r2', 'cf', 'f', 'ch', 'wc')}
ZN = np.zeros(T)
for run in range(N):
    sd = seeds(run)
    for c in (0, 1):
        for d, v in sd[c]['top3'].items(): C['div'][v[0]] += 1
        for t in sd[c]['wc']: C['wc'][t] += 1
    PW.clear()
    r = play(run, sd, nz[run])
    for k in ('po', 'r2', 'cf', 'f'):
        for t in r[k]: C[k][t] += 1
    C['ch'][r['ch']] += 1

# ---- projected bracket: average points, favorite in each series (no nudges) ----
avgp = PTS.mean(0)
key_avg = avgp * 1e9 + RW.mean(0)
key = np.tile(key_avg, (1, 1)); PW.clear()
sd = seeds(0)
bracket = []
def fav(hi, lo, c, rd):
    p = series(hi, lo, ZN, 'proj'); w = hi if p >= .5 else lo
    bracket.append(dict(c=c, rd=rd, hi=TEAMS[hi], lo=TEAMS[lo], w=TEAMS[w], p=round(p, 3)))
    return w
champs = []
for c in (0, 1):
    win = []
    for br in sd[c]['br']:
        r1 = []
        for a, b in ((br[0], br[1]), (br[2], br[3])):
            hi, lo = (a, b) if key[0, a] >= key[0, b] else (b, a); r1.append(fav(hi, lo, c, 'r1'))
        hi, lo = (r1[0], r1[1]) if key[0, r1[0]] >= key[0, r1[1]] else (r1[1], r1[0]); win.append(fav(hi, lo, c, 'r2'))
    hi, lo = (win[0], win[1]) if key[0, win[0]] >= key[0, win[1]] else (win[1], win[0]); champs.append(fav(hi, lo, c, 'cf'))
hi, lo = (champs[0], champs[1]) if key[0, champs[0]] >= key[0, champs[1]] else (champs[1], champs[0]); fav(hi, lo, 2, 'f')
pseeds = {CONFN[c]: dict(br=[[TEAMS[t] for t in br] for br in sd[c]['br']], wc=[TEAMS[t] for t in sd[c]['wc']]) for c in (0, 1)}

# ---- biggest games in the next 7 days: how much a win moves each side's playoff odds ----
PO_RUN = np.zeros((N, T), bool)   # who made the playoffs in each run: top 3 per division, then the 2 best others per conference
for c in (0, 1):
    mem = np.where(CONFI == c)[0]
    for d in set(DIVI[mem]):
        dm = np.where(DIVI == d)[0]
        kd = (PTS * 1e9 + RW * 1e6 + ROW * 1e3 + W)[:, dm]
        top = np.argsort(-kd, axis=1)[:, :3]
        for j in range(3): PO_RUN[np.arange(N), dm[top[:, j]]] = True
    rest = mem
    kr = np.where(PO_RUN[:, rest], -np.inf, (PTS * 1e9 + RW * 1e6 + ROW * 1e3 + W)[:, rest])
    top2 = np.argsort(-kr, axis=1)[:, :2]
    for j in range(2): PO_RUN[np.arange(N), rest[top2[:, j]]] = True
big = []
for k, x in enumerate(left[:IN.get('n7', 0)]):
    w_ = hw[:, k]
    if w_.all() or (~w_).all(): continue
    h, a = LH[k], LA[k]
    sw = lambda i: float(PO_RUN[w_, i].mean() - PO_RUN[~w_, i].mean())
    big.append(dict(t=IN['times'][k], h=TEAMS[h], a=TEAMS[a], ph=round(float(w_.mean()), 3), sw=round(abs(sw(h)) + abs(sw(a)), 3),
                    sides=[dict(t=TEAMS[h], po=round(abs(sw(h)), 3)), dict(t=TEAMS[a], po=round(abs(sw(a)), 3))]))
big.sort(key=lambda z: -z['sw'])

teams = []
for t in range(T):
    tm = TM[TEAMS[t]]
    teams.append(dict(t=TEAMS[t], n=tm['n'], sn=tm['sn'], lg=tm['lg'], c=CONFN[CONFI[t]], dv=DIVS[DIVI[t]], g=tm['g'],
                      w=int(W0[t]), l=int(L0[t]), otl=int(OT0[t]), pts=int(2 * W0[t] + OT0[t]),
                      pp=round(float(avgp[t]), 1), p10=int(np.percentile(PTS[:, t], 10)), p90=int(np.percentile(PTS[:, t], 90)),
                      div=round(C['div'][t] / N, 4), wc=round(C['wc'][t] / N, 4), po=round(C['po'][t] / N, 4), r2=round(C['r2'][t] / N, 4),
                      cf=round(C['cf'][t] / N, 4), f=round(C['f'][t] / N, 4), ch=round(C['ch'][t] / N, 4)))
teams.sort(key=lambda z: (-z['ch'], -z['po']))
out = dict(updated=G['m']['updated'], n=N, left=NG, tau=TAU, hca=round(HCA, 3), ot=M.OT_SHARE, teams=teams, pseeds=pseeds, bracket=bracket, big=big[:12])
json.dump(out, open(f'{OUT}/sim.json', 'w'), separators=(',', ':'))
os.remove(f'{OUT}/_sim_in.json')
print(f"NHL sim: {N} runs, {NG} games left, favorite {teams[0]['t']} {teams[0]['ch']:.1%} -> {OUT}/sim.json")
