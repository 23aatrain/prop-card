"""CBB bracketology (Aidan, Dec 4 2026: "each morning can you make a bracketology bracket predicting the end of the season").

Monte Carlo of the rest of the season from the model's team grades (cbb-grades.html, refreshed each morning by the CBB run):
  1. every remaining regular-season game (ESPN schedule via hoopR) is played with the model's ratings (home court 3.5 points,
     game-to-game spread 10.5 points), with each team's true strength drawn around its rating (more spread earlier in the season);
  2. each conference tournament is played (all teams, seeded by conference record, top seeds get byes); the winner takes the auto bid;
  3. the committee is approximated as half resume (wins above bubble, WAB: wins minus what a bubble team would win against the
     same schedule at the same sites) and half rating (end-of-season strength, like NET/KenPom). The 68 = auto bids + best at-large;
  4. seeds follow the S-curve; last four at-large and the four lowest auto bids play in the First Four; the bracket is played out.
Writes cbb-data/bracket.json. Usage: python3 bracket.py <cbb-grades.html> <mbb_schedule_YYYY.parquet> <out.json> [sims]
Simplifications: every team is assumed eligible (no D1-transition or postseason bans), no same-conference first-round rules,
no conference tournament format quirks (all teams play, single elimination)."""
import json, re, sys, math
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

GRADES, SCHED, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 2000
HCA, SD, NON_D1 = 3.5, 10.5, -22.0
ET = timezone(timedelta(hours=-5))
now = datetime.now(ET); today = now.strftime('%Y-%m-%d')

h = open(GRADES, encoding='utf-8').read()
D = json.loads(re.search(r"const D=(\{.*?\});\nconst esc", h, re.S).group(1))
teams = [x['t'] for x in D['g']]; T = len(teams); ix = {t: i for i, t in enumerate(teams)}
conf = np.array([x['c'] for x in D['g']]); net = np.array([x['g'] - 50.0 for x in D['g']])
confs = sorted(set(conf))

s = pd.read_parquet(SCHED)
s = s[s.season_type.isin([2, 3])].copy()
s['et'] = pd.to_datetime(s.date, utc=True).dt.tz_convert('America/New_York')
s['d'] = s.et.dt.strftime('%Y-%m-%d')
s['hi'] = s.home_location.map(ix).fillna(-1).astype(int); s['ai'] = s.away_location.map(ix).fillna(-1).astype(int)
s = s[(s.hi >= 0) | (s.ai >= 0)]
s['same'] = (s.hi >= 0) & (s.ai >= 0) & (s.hi.map(lambda i: conf[i] if i >= 0 else '') == s.ai.map(lambda i: conf[i] if i >= 0 else ''))
head = s.notes_headline.fillna('').str.lower()
s['ctourn'] = s.same & (s.et.dt.month == 3) & head.str.contains('tournament|championship')
done = s.status_type_completed.fillna(False).astype(bool) & s.home_score.notna()
dead = (~done) & (s.d < today)                       # postponed / cancelled and never made up
played = s[done & ~s.ctourn]; rem = s[~done & ~dead & ~s.ctourn]
# a conference title game already final: its winner holds the auto bid
champ_known = {}
for _, g in s[done & s.ctourn & head.str.contains('final|championship')].iterrows():
    w = g.hi if float(g.home_score) > float(g.away_score) else g.ai
    if w >= 0: champ_known[conf[w]] = int(w)

def phi(x): return 0.5 * (1 + np.vectorize(math.erf)(x / math.sqrt(2)))
rk = np.argsort(-net); bubble = net[rk[44]]          # ~45th-best team = last at-large quality
def rating(i): return np.where(i >= 0, net[np.maximum(i, 0)], NON_D1)

def wab_parts(df):
    hi, ai = df.hi.values, df.ai.values; neu = df.neutral_site.fillna(False).astype(bool).values
    hca = np.where(neu, 0.0, HCA)
    pbh = phi((bubble + hca - rating(ai)) / SD)        # bubble team as the home team
    pba = phi((bubble - hca - rating(hi)) / SD)        # bubble team as the away team
    return hi, ai, hca, pbh, pba

def onehot(idx):
    M = np.zeros((len(idx), T), np.float32); ok = idx >= 0; M[np.where(ok)[0], idx[ok]] = 1; return M

# played games: fixed wins, WAB, conference record
phi_, pai, _, ppbh, ppba = wab_parts(played)
hw0 = (played.home_score.astype(float).values > played.away_score.astype(float).values).astype(np.float32)
Hh0, Ha0 = onehot(phi_), onehot(pai); cm0 = played.same.values.astype(np.float32)[:, None]
W0 = hw0 @ Hh0 + (1 - hw0) @ Ha0; L0 = (1 - hw0) @ Hh0 + hw0 @ Ha0
WAB0 = (hw0 - ppbh) @ Hh0 + ((1 - hw0) - ppba) @ Ha0
CW0 = hw0 @ (Hh0 * cm0) + (1 - hw0) @ (Ha0 * cm0); CL0 = (1 - hw0) @ (Hh0 * cm0) + hw0 @ (Ha0 * cm0)

# remaining games
rhi, rai, rhca, rpbh, rpba = wab_parts(rem)
Hh, Ha = onehot(rhi), onehot(rai); cm = rem.same.values.astype(np.float32)[:, None]
frac = len(rem) / max(1, len(rem) + len(played))
sd_true = 1.0 + 3.0 * frac                           # how far a team's real level may sit from today's rating
rng = np.random.default_rng(int(now.strftime('%Y%m%d')))

S_IDX = {}
def seed_order(P):
    o = [1]
    while len(o) < P: m = 2 * len(o) + 1; o = [x for a in o for x in (a, m - a)]
    return o
REG_ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15]

def neutral_game(a, b, st):
    return a if st[a] - st[b] + rng.normal(0, SD) > 0 else b

def conf_tourney(members, cw, cl, er, st):
    if not members: return None
    pct = [(cw[i] / max(1, cw[i] + cl[i]), er[i], i) for i in members]
    seeds = [i for _, _, i in sorted(pct, reverse=True)]
    P = 1
    while P < len(seeds): P *= 2
    slots = [seeds[k - 1] if k <= len(seeds) else None for k in seed_order(P)]
    while len(slots) > 1:
        nxt = []
        for a, b in zip(slots[::2], slots[1::2]):
            nxt.append(a if b is None else b if a is None else neutral_game(a, b, st))
        slots = nxt
    return slots[0]

def build_field(score, autos):
    auto_set = set(autos.values())
    order = list(np.argsort(-score))
    al = [i for i in order if i not in auto_set][:68 - len(auto_set)]
    field = sorted(auto_set | set(al), key=lambda i: -score[i])
    ff11 = sorted(al, key=lambda i: -score[i])[-4:]
    ff16 = sorted(auto_set, key=lambda i: -score[i])[-4:]
    rest = [i for i in field if i not in ff11 and i not in ff16]
    lines = {}
    k = 0
    for L in range(1, 17):
        n = 2 if L in (11, 16) else 4
        lines[L] = rest[k:k + n]; k += n
    lines[11] = lines[11] + [tuple(ff11[0:2]), tuple(ff11[2:4])]
    lines[16] = lines[16] + [tuple(ff16[0:2]), tuple(ff16[2:4])]
    regions = [dict() for _ in range(4)]
    for L in range(1, 17):
        order4 = [0, 1, 2, 3] if L % 2 else [3, 2, 1, 0]
        for r, t in zip(order4, lines[L]): regions[r][L] = t
    return regions, al, ff11, ff16

def play_region(reg, st, adv):
    def ent(x):
        if isinstance(x, tuple):
            w = neutral_game(x[0], x[1], st); return w
        return x
    slots = [ent(reg[sd]) for sd in REG_ORDER]
    rnd = 1
    while len(slots) > 1:
        nxt = []
        for a, b in zip(slots[::2], slots[1::2]): nxt.append(neutral_game(a, b, st))
        slots = nxt; rnd += 1
        for t in slots: adv[t, rnd] += 1                # rnd 2 = won R64 (in R32), 3 = S16 ... 5 = Final Four
    return slots[0]

cnt = {k: np.zeros(T) for k in ['in', 'auto', 'seed', 'seed1', 'top4', 'score']}
adv = np.zeros((T, 8)); wins_tot = np.zeros(T); loss_tot = np.zeros(T)
B = 250
for b0 in range(0, N, B):
    nb = min(B, N - b0)
    st = net[None, :] + rng.normal(0, sd_true, (nb, T))
    stx = np.concatenate([st, np.full((nb, 1), NON_D1)], 1)          # index -1 -> non-D1 column
    m = stx[:, rhi] - stx[:, rai] + rhca[None, :] + rng.normal(0, SD, (nb, len(rem)))
    hw = (m > 0).astype(np.float32)
    W = W0 + hw @ Hh + (1 - hw) @ Ha; L = L0 + (1 - hw) @ Hh + hw @ Ha
    WAB = WAB0 + (hw - rpbh) @ Hh + ((1 - hw) - rpba) @ Ha
    CW = CW0 + hw @ (Hh * cm) + (1 - hw) @ (Ha * cm); CL = CL0 + (1 - hw) @ (Hh * cm) + hw @ (Ha * cm)
    wins_tot += W.sum(0); loss_tot += L.sum(0)
    for j in range(nb):
        er = st[j] + rng.normal(0, 1.5, T)
        z = lambda v: (v - v.mean()) / v.std()
        score = 0.5 * z(WAB[j]) + 0.5 * z(er)
        autos = {}
        for c in confs:
            if c in champ_known: autos[c] = champ_known[c]; continue
            autos[c] = conf_tourney([i for i in range(T) if conf[i] == c], CW[j], CL[j], er, st[j])
        regions, al, ff11, ff16 = build_field(score, autos)
        cnt['score'] += score
        for c, i in autos.items(): cnt['auto'][i] += 1
        for r in regions:
            for L, x in r.items():
                for t in (x if isinstance(x, tuple) else (x,)):
                    cnt['in'][t] += 1; cnt['seed'][t] += L
                    if L == 1: cnt['seed1'][t] += 1
                    if L <= 4: cnt['top4'][t] += 1
        champs = [play_region(r, st[j], adv) for r in regions]
        # Final Four: region 0 (overall #1) vs region 3, region 1 vs region 2
        f1 = neutral_game(champs[0], champs[3], st[j]); f2 = neutral_game(champs[1], champs[2], st[j])
        adv[f1, 6] += 1; adv[f2, 6] += 1
        adv[neutral_game(f1, f2, st[j]), 7] += 1

p_in = cnt['in'] / N; p_auto = cnt['auto'] / N
avg_seed = np.where(cnt['in'] > 0, cnt['seed'] / np.maximum(cnt['in'], 1), np.nan)

# ---------- projected bracket (one bracket from the averages) ----------
proj_auto = {}
for c in confs:
    mem = [i for i in range(T) if conf[i] == c]
    proj_auto[c] = max(mem, key=lambda i: (p_auto[i], p_in[i]))
auto_set = set(proj_auto.values())
# one bracket from the averages: each team's mean selection score over all sims picks the at-large teams and sets the S-curve
pscore = cnt['score'] / N
regions, al, ff11, ff16 = build_field(pscore, proj_auto)
names = ['East', 'West', 'South', 'Midwest']
def tinfo(i, L):
    i = int(i)
    return {'team': teams[i], 'conf': conf[i], 'seed': L, 'auto': i in auto_set, 'net': round(float(net[i]), 1),
            'grade': D['g'][i]['g'], 'w': D['g'][i]['w'], 'l': D['g'][i]['l'],
            'proj_w': round(wins_tot[i] / N, 1), 'proj_l': round(loss_tot[i] / N, 1),
            'score': round(float(pscore[i]), 2), 'p_in': round(100 * p_in[i], 1), 'p_auto': round(100 * p_auto[i], 1),
            'avg_seed': None if np.isnan(avg_seed[i]) else round(float(avg_seed[i]), 1),
            's16': round(100 * adv[i, 3] / N, 1), 'f4': round(100 * adv[i, 5] / N, 1), 'champ': round(100 * adv[i, 7] / N, 1)}
out_regions = []
for r, nm in zip(regions, names):
    lines = []
    for L in REG_ORDER:
        x = r[L]
        lines.append({'seed': L, 'ff': [tinfo(t, L) for t in x]} if isinstance(x, tuple) else tinfo(x, L))
    out_regions.append({'name': nm, 'slots': lines})
al_sorted = sorted(al, key=lambda i: -pscore[i])
rest = [i for i in sorted(range(T), key=lambda i: -pscore[i]) if i not in auto_set and i not in al]
out = {
    'updated': now.strftime('%a %b %-d, %-I:%M %p ET'), 'date': today, 'sims': N,
    'remaining_games': int(len(rem)), 'played_games': int(len(played)), 'rating_spread': round(sd_true, 2),
    'semis': [[names[0], names[3]], [names[1], names[2]]],
    'regions': out_regions,
    'first_four': {'11': [[teams[ff11[0]], teams[ff11[1]]], [teams[ff11[2]], teams[ff11[3]]]],
                   '16': [[teams[ff16[0]], teams[ff16[1]]], [teams[ff16[2]], teams[ff16[3]]]]},
    'bubble': {'last_four_byes': [tinfo(i, None) for i in al_sorted[-8:-4]],
               'last_four_in': [tinfo(i, None) for i in al_sorted[-4:]],
               'first_four_out': [tinfo(i, None) for i in rest[:4]],
               'next_four_out': [tinfo(i, None) for i in rest[4:8]]},
    'autos': sorted([{'conf': c, **tinfo(proj_auto[c], None)} for c in confs], key=lambda x: x['conf']),
    'odds': [tinfo(i, None) for i in sorted(range(T), key=lambda i: -adv[i, 7])[:40]],
    'multi_bid': sorted([[c, int(sum(1 for i in list(auto_set) + al if conf[i] == c))] for c in confs], key=lambda x: -x[1]),
}
json.dump(out, open(OUT, 'w'), indent=0)
print('bracket ok', N, 'sims |', len(played), 'played', len(rem), 'remaining | spread', round(sd_true, 2))
print('1 seeds:', [r['slots'][0]['team'] for r in out_regions])
print('title:', [(o['team'], o['champ']) for o in out['odds'][:8]])
