"""Bet rules from the Dec 4 2026 backtest, applied after the weekly CFB model run (cfb_weekly.py).

Usage: python3 -I tools/cfb_post.py WORKDIR

WORKDIR is the weekly model's work folder (cfb_bets.csv and sched_<season>.csv from that run). This rewrites
cfb_bets.csv in place: the model's own grade moves to raw_grade, and `grade` is capped where the backtest says the
model's gaps don't hold up. Two new columns: kind (regular, conf title, CFP, bowl) and rule (why a grade was
capped, shown on the pages). Nothing else changes; running it twice gives the same file.

Backtest (tools/cfb_backtest.py, walk-forward 2023-2026: each season predicted from a model fit only on earlier
seasons, the stats part of the model without FLU/Massey, graded against closing lines; cfb-data/backtest.json):
  - Bowls other than the CFP: the model missed by 14.3 points a game vs the closing line's 12.4, and its 3+ point
    gaps went 32-47 (40.5%). The market knows about opt-outs, transfers, coaching changes and motivation; the
    model doesn't. So bowl games are information only: grade capped at C.
  - CFP games: the model went 6-6 on 3+ point gaps and ESPN's FPI went 9-13 on CFP gaps of 3+ (2014-2025, 52 games;
    cfb-data/postseason_research.json), so rating-model gaps haven't beaten CFP lines: information only too (Aidan,
    Dec 4 2026), grade capped at C.
  - Conference title games: 8-5 on 3+ point gaps, normal grades.
  - Regular season weeks 1-7: A and B gaps went 54-59 (47.8%) in weeks 5-7 and lost in three of four seasons;
    from week 8 on they went 142-103 (58.0%), winning every season. Capped at C through week 7.
"""
import sys, os, glob
import pandas as pd

W = os.path.abspath(sys.argv[1])
BP = f'{W}/cfb_bets.csv'
B = pd.read_csv(BP)
sched = sorted(glob.glob(f'{W}/sched_20*.csv'))[-1]
s = pd.read_csv(sched, low_memory=False)
ORDER = 'ABCD'
BOWL_RULE = 'Bowl game: information only (the model went 32-47 on bowl gaps of 3+ in 2023-25; the market prices opt-outs)'
CFP_RULE = 'CFP game: information only (rating models went 6-6 and 9-13 on CFP gaps of 3+; cfb-data/postseason_research.json)'
EARLY_RULE = 'Weeks 1-7: information only (A/B gaps went 54-59 in weeks 5-7, 2023-26)'


def game_kind(away, home):
    g = s[(s.home_team == home) & (s.away_team == away)]
    if not len(g):
        g = s[(s.home_team == away) & (s.away_team == home)]
    if not len(g):
        return 'regular', None
    g = g.sort_values('start_date').iloc[-1]
    notes = str(g.get('notes', '') or '')
    if str(g.season_type) != 'regular':
        return ('CFP' if any(k in notes for k in ('Playoff', 'CFP')) else 'bowl'), None
    if 'Championship' in notes:
        return 'conf title', int(g.week)
    return 'regular', int(g.week)


raw = B['raw_grade'] if 'raw_grade' in B else B['grade']
kinds, rules, grades = [], [], []
for r, rg in zip(B.itertuples(), raw):
    kind, wk = game_kind(r.away, r.home)
    cap, rule = None, ''
    if kind == 'bowl':
        cap, rule = 'C', BOWL_RULE
    elif kind == 'CFP':
        cap, rule = 'C', CFP_RULE
    elif kind == 'regular' and wk is not None and wk <= 7:
        cap, rule = 'C', EARLY_RULE
    g = rg
    if cap and ORDER.index(str(rg)) < ORDER.index(cap):
        g = cap
    else:
        rule = rule if cap else ''
    kinds.append(kind); rules.append(rule); grades.append(g)
B['raw_grade'] = list(raw)
B['grade'] = grades
B['kind'] = kinds
B['rule'] = rules
B.to_csv(BP, index=False)
n = sum(1 for a, b in zip(raw, grades) if a != b)
print(f'{len(B)} games; kinds: {pd.Series(kinds).value_counts().to_dict()}; {n} grade(s) capped')
for r in B[B.grade != B.raw_grade].itertuples():
    print(f'  capped {r.raw_grade}->{r.grade}: {r.bet} ({r.kind})')
