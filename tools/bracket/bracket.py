"""CBB bracketology (Aidan, Dec 4 2026: "each morning can you make a bracketology bracket predicting the end of the season").

Monte Carlo of the rest of the season from the model's team grades (cbb-grades.html, refreshed each morning by the CBB run):
  1. every remaining regular-season game (ESPN schedule via hoopR) is played with the model's ratings (home court 3.5 points,
     game-to-game spread 10.5 points), with each team's true strength drawn around its rating (more spread earlier in the season);
  2. each conference tournament is played (all teams, seeded by conference record, top seeds get byes); the winner takes the auto bid;
  3. the committee is approximated as half resume (wins above bubble, WAB: wins minus what a bubble team would win against the
     same schedule at the same sites) and half rating (end-of-season strength, like NET/KenPom). The 68 = auto bids + best at-large;
  4. 2027 format (76 teams): the 12 lowest at-large teams and the 12 lowest auto bids play six Opening Round games each; the other
     52 go straight to the round of 64. Seeds follow the S-curve, then the committee's bracketing principles (Aidan, Dec 14 2026:
     "create new rules if needed") are applied line by line (see place_regions); the bracket is played out.
Bracketing principles used (the men's committee's published ones; the 2026-27 version for the 76-team field was not out yet):
  - the top four teams from one conference on seed lines 1-4 go to four different regions;
  - same-conference teams that meet 3+ times (regular season + conference tournament) cannot meet before the Elite Eight,
    twice: not before the Sweet 16, once: not in the first round (or the Opening Round);
  - non-conference rematches are avoided in the Opening Round and first round, and second round if possible;
  - the conference rules loosen for a league with 9+ bids (still followed when a legal bracket exists);
  - teams are first moved between regions on their own seed line; only if that fails is a team moved one line up or down.
Writes cbb-data/bracket.json. Usage: python3 bracket.py <cbb-grades.html> <mbb_schedule_YYYY.parquet> <out.json> [sims]
Simplifications: every team is assumed eligible (no D1-transition or postseason bans), no conference tournament format quirks
(all teams play, single elimination), no geography (pods/regions by distance)."""
import itertools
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
# head-to-head meetings this season (played + still to play), both teams D1; conference tournament meetings are added per sim
MEET = {}
for a_, b_ in zip(s[~dead & ~s.ctourn].hi.values, s[~dead & ~s.ctourn].ai.values):
    if a_ >= 0 and b_ >= 0: k_ = (min(a_, b_), max(a_, b_)); MEET[k_] = MEET.get(k_, 0) + 1
for _, g in s[done & s.ctourn].iterrows():                # conference tournament games already final
    if g.hi >= 0 and g.ai >= 0: k_ = (min(g.hi, g.ai), max(g.hi, g.ai)); MEET[k_] = MEET.get(k_, 0) + 1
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

def conf_tourney(members, cw, cl, er, st, met=None):
    if not members: return None
    pct = [(cw[i] / max(1, cw[i] + cl[i]), er[i], i) for i in members]
    seeds = [i for _, _, i in sorted(pct, reverse=True)]
    P = 1
    while P < len(seeds): P *= 2
    slots = [seeds[k - 1] if k <= len(seeds) else None for k in seed_order(P)]
    while len(slots) > 1:
        nxt = []
        for a, b in zip(slots[::2], slots[1::2]):
            if a is not None and b is not None and met is not None: met.append((min(a, b), max(a, b)))
            nxt.append(a if b is None else b if a is None else neutral_game(a, b, st))
        slots = nxt
    return slots[0]

FIELD, OR_GAMES = 76, 6            # 6 Opening Round games of at-large teams + 6 of auto bids
POS = {L: k for k, L in enumerate(REG_ORDER)}
HARD, SOFT, MOVE = 1000.0, 5.0, 40.0

def meet_round(La, Lb):
    """earliest round two teams in the same region can meet: 1 = first round, 2 = second, 3 = Sweet 16, 4 = Elite Eight"""
    a, b = POS[La], POS[Lb]
    return 1 if a // 2 == b // 2 else 2 if a // 4 == b // 4 else 3 if a // 8 == b // 8 else 4

def pair_cost(a, b, rd, meet, big, prot):
    """cost of teams a and b being able to meet in round rd (5 = only in the Final Four or later)"""
    m = meet.get((min(a, b), max(a, b)), 0)
    if conf[a] == conf[b]:
        need = 5 if (a in prot and b in prot) else 4 if m >= 3 else 3 if m == 2 else 2
        if rd >= need: return 0.0
        return (SOFT * 2 if conf[a] in big else HARD) * (need - rd)
    if m:   # non-conference rematch: avoid the first round, second round if possible
        return HARD / 4 if rd < 2 else 1.0 if rd < 3 else 0.0
    return 0.0

def members(e): return e if isinstance(e, tuple) else (e,)

def place_regions(lines, meet, big, prot, notes=None):
    """S-curve snake by default; each seed line is placed to break no rule against teams already placed, first by swapping
    regions on the line, then by trading one team with the next line down (the committee's 'move a team one line')."""
    regions = [dict() for _ in range(4)]
    def cost_in(e, r, L):
        c = 0.0
        for L2, e2 in regions[r].items():
            rd = meet_round(L, L2)
            for a in members(e):
                for b in members(e2): c += pair_cost(a, b, rd, meet, big, prot)
        return c
    def best_perm(ents, L):
        snake = [0, 1, 2, 3] if L % 2 else [3, 2, 1, 0]
        C = [[cost_in(e, r, L) + (0 if snake[k] == r else 0.2 + 0.05 * k) for r in range(4)] for k, e in enumerate(ents)]
        n = len(ents); best = None
        for perm in itertools.permutations(range(4), n):
            c = sum(C[k][perm[k]] for k in range(n))
            if best is None or c < best[0]: best = (c, perm)
        return best
    for L in range(1, 17):
        ents = lines[L]; c, perm = best_perm(ents, L)
        if c >= SOFT and L < 16:                              # try trading one team with the line below
            for i, j in itertools.product(range(len(ents)), range(len(lines[L + 1]))):
                e2 = list(ents); nxt = list(lines[L + 1]); e2[i], nxt[j] = nxt[j], e2[i]
                c2, p2 = best_perm(e2, L)
                if c2 + MOVE < c:
                    c, perm = c2 + MOVE, p2; moved = (ents[i], lines[L + 1][j])
                    ents = e2; lines[L + 1] = nxt
                    if notes is not None:
                        notes.append({'type': 'line', 'down': [teams[t] for t in members(moved[0])], 'up': [teams[t] for t in members(moved[1])], 'line': L})
        for k, e in enumerate(ents): regions[perm[k]][L] = e
    return regions

def pair_opening(group, meet):
    """pair Opening Round teams best vs next best (as the NCAA does: 75 vs 76), avoiding same-league or rematch pairs"""
    g = list(group)
    for k in range(0, len(g) - 1, 2):
        a, b = g[k], g[k + 1]
        if conf[a] == conf[b] or meet.get((min(a, b), max(a, b)), 0):
            for j in range(k + 2, len(g)):
                c_ = g[j]
                if conf[a] != conf[c_] and not meet.get((min(a, c_), max(a, c_)), 0): g[k + 1], g[j] = g[j], g[k + 1]; break
    return [tuple(g[k:k + 2]) for k in range(0, len(g) - 1, 2)]

def build_field(score, autos, meet, notes=None):
    auto_set = set(autos.values())
    order = list(np.argsort(-score))
    al = [i for i in order if i not in auto_set][:FIELD - len(auto_set)]
    field = auto_set | set(al)
    or_al = sorted(al, key=lambda i: -score[i])[-2 * OR_GAMES:]
    or_auto = sorted(auto_set, key=lambda i: -score[i])[-2 * OR_GAMES:]
    games = pair_opening(or_al, meet) + pair_opening(or_auto, meet)
    direct = [i for i in field if i not in or_al and i not in or_auto]
    # S-curve: an Opening Round game sits where the average of its two teams would
    ent = [(score[i], i) for i in direct] + [((score[a] + score[b]) / 2, (a, b)) for a, b in games]
    ent = [e for _, e in sorted(ent, key=lambda x: -x[0])]
    lines = {L: ent[4 * (L - 1): 4 * L] for L in range(1, 17)}
    # protected: each league's first four teams on lines 1-4 go to different regions
    prot, seen = set(), {}
    for L in range(1, 5):
        for e in lines[L]:
            for t in members(e):
                seen[conf[t]] = seen.get(conf[t], 0) + 1
                if seen[conf[t]] <= 4: prot.add(t)
    bids = {}
    for t in field: bids[conf[t]] = bids.get(conf[t], 0) + 1
    big = {c for c, n in bids.items() if n >= 9}
    regions = place_regions(lines, meet, big, prot, notes)
    return regions, al, or_al, or_auto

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
adv = np.zeros((T, 8)); wins_tot = np.zeros(T); loss_tot = np.zeros(T); ct_meet = {}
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
        autos = {}; met = []
        for c in confs:
            if c in champ_known: autos[c] = champ_known[c]; continue
            autos[c] = conf_tourney([i for i in range(T) if conf[i] == c], CW[j], CL[j], er, st[j], met)
        meet = dict(MEET)
        for k_ in met:
            meet[k_] = meet.get(k_, 0) + 1; ct_meet[k_] = ct_meet.get(k_, 0) + 1
        regions, al, ff11, ff16 = build_field(score, autos, meet)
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
pmeet = dict(MEET)                                    # add a conference tournament meeting when it happens in most sims
for k_, n_ in ct_meet.items():
    if n_ >= N / 2: pmeet[k_] = pmeet.get(k_, 0) + 1
notes = []
regions, al, ff11, ff16 = build_field(pscore, proj_auto, pmeet, notes)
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
RN = {1: 'first round', 2: 'second round', 3: 'Sweet 16', 4: 'Elite Eight', 5: 'Final Four'}
rule_notes = [f"{' / '.join(n['down'])} moved from the {n['line']} line to the {n['line'] + 1} line and {' / '.join(n['up'])} up a line, to meet the bracketing rules" for n in notes]
for r, nm in zip(regions, names):
    items = [(L, t) for L, e in r.items() for t in members(e)]
    for (La, a), (Lb, b) in itertools.combinations(items, 2):
        if conf[a] != conf[b] or La == Lb and isinstance(r[La], tuple): continue
        m = pmeet.get((min(a, b), max(a, b)), 0)
        if m >= 2:
            rd = meet_round(La, Lb)
            rule_notes.append(f"{nm}: {teams[a]} ({La}) and {teams[b]} ({Lb}), {conf[a]}, play {m} times, earliest meeting {RN[rd]}")
chk = [(conf[a], teams[a], teams[b]) for r in regions for L, e in r.items() for a in members(e) for L2, e2 in r.items() for b in members(e2)
       if a < b and pair_cost(a, b, meet_round(L, L2), pmeet, set(), set()) >= HARD]
print('rule breaks left in the projected bracket:', chk)
rest = [i for i in sorted(range(T), key=lambda i: -pscore[i]) if i not in auto_set and i not in al]
out = {
    'updated': now.strftime('%a %b %-d, %-I:%M %p ET'), 'date': today, 'sims': N,
    'remaining_games': int(len(rem)), 'played_games': int(len(played)), 'rating_spread': round(sd_true, 2),
    'semis': [[names[0], names[3]], [names[1], names[2]]],
    'regions': out_regions,
    'field': FIELD,
    'rule_notes': rule_notes,
    'bubble': {'last_four_byes': [tinfo(i, None) for i in al_sorted[-2 * OR_GAMES - 4:-2 * OR_GAMES]],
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
