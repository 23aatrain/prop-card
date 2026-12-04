"""CBB team profiles (Aidan, Dec 4 2026: "add team profiles for CBB similar to what we have for NFL").

Tap a team on CBB Team Grades (cbb-grades.html) and its profile opens under the row, like the NFL team panel.
This script writes cbb-data/profiles.json with, for every graded D1 team:
  - season stats from ESPN box scores (hoopR team_box): the four factors and shooting, offense and defense (what it allowed),
    each ranked 1-365 (1 = best; for defense 1 = allows the least), plus an "adj" rank after adjusting for the opponents faced;
  - records: overall, conference, home / away / neutral, last 10, streak, vs the model's top 50 and top 100;
  - strength of schedule (average model grade of the opponents played) and its rank;
  - the game log (results) and the rest of the schedule (the page adds the model's line and win % from today's grades).
Usage: python3 cbb_profiles.py <cbb-grades.html> <mbb_schedule_YYYY.parquet> <team_box_YYYY.parquet> <out.json>"""
import json, re, sys
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

GRADES, SCHED, BOX, OUT = sys.argv[1:5]
ET = timezone(timedelta(hours=-5))
now = datetime.now(ET); today = now.strftime('%Y-%m-%d')

h = open(GRADES, encoding='utf-8').read()
D = json.loads(re.search(r"const D=(\{.*?\});\nconst esc", h, re.S).group(1))
G = {x['t']: x for x in D['g']}
grank = {x['t']: x['r'] for x in D['g']}
conf = {x['t']: x['c'] for x in D['g']}

# ---------- season stats from the box scores ----------
b = pd.read_parquet(BOX)
b = b[b.season_type.isin([2, 3]) & b.team_score.notna()].copy()
num = ['team_score', 'opponent_team_score', 'field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made',
       'three_point_field_goals_attempted', 'free_throws_made', 'free_throws_attempted', 'offensive_rebounds',
       'defensive_rebounds', 'turnovers', 'assists', 'steals', 'blocks', 'fouls']
for c in num: b[c] = pd.to_numeric(b[c], errors='coerce').fillna(0.0)
# each row gets its opponent's line from the same game
o = b[['game_id', 'team_location'] + num].rename(columns={c: 'o_' + c for c in num + ['team_location']})
b = b.merge(o, left_on=['game_id', 'opponent_team_location'], right_on=['game_id', 'o_team_location'], how='inner')
b = b[b.team_location.isin(G)]
b['poss'] = b.field_goals_attempted - b.offensive_rebounds + b.turnovers + 0.475 * b.free_throws_attempted
b['o_poss'] = b.o_field_goals_attempted - b.o_offensive_rebounds + b.o_turnovers + 0.475 * b.o_free_throws_attempted
b['P'] = (b.poss + b.o_poss) / 2

def side(df, p):
    """season totals for one side (p = '' for the team's offense, 'o_' for what it allowed)"""
    s = lambda c: df[p + c].sum()
    fga, fgm, f3a, f3m = s('field_goals_attempted'), s('field_goals_made'), s('three_point_field_goals_attempted'), s('three_point_field_goals_made')
    fta, ftm, orb = s('free_throws_attempted'), s('free_throws_made'), s('offensive_rebounds')
    other_drb = df[('o_' if p == '' else '') + 'defensive_rebounds'].sum()
    pts = df['team_score' if p == '' else 'opponent_team_score'].sum(); P = df.P.sum(); n = len(df)
    return {
        'ppg': pts / n, 'eff': 100 * pts / P if P else None, 'efg': (fgm + 0.5 * f3m) / fga if fga else None,
        'tov': s('turnovers') / P if P else None, 'orb': orb / (orb + other_drb) if orb + other_drb else None,
        'ftr': fta / fga if fga else None, 'fg3': f3m / f3a if f3a else None, 'fg2': (fgm - f3m) / (fga - f3a) if fga - f3a else None,
        'ft': ftm / fta if fta else None, 'r3': f3a / fga if fga else None, 'ast': s('assists') / fgm if fgm else None,
        'stl': s('steals') / P if P else None, 'blk': s('blocks') / (df[('o_' if p == '' else '') + 'field_goals_attempted'].sum()
               - df[('o_' if p == '' else '') + 'three_point_field_goals_attempted'].sum() or 1),
    }

# higher is better on offense unless listed; on defense the opposite (what it allowed), except the ones it forces
OFF_LOW = {'tov'}                       # offense: fewer turnovers = better
DEF_HIGH = {'tov', 'stl', 'blk'}       # defense: forcing turnovers, steals, blocks = better
NEUTRAL = {'r3'}                        # style stats: ranked high to low, not good or bad
ST = {}
for t, df in b.groupby('team_location'):
    off, de = side(df, ''), side(df, 'o_')
    # steals and blocks are the defense's own numbers (from the team's line), not the opponent's
    de['stl'], de['blk'] = off.pop('stl'), off.pop('blk')
    ST[t] = {'gp': len(df), 'tempo': df.P.mean(), 'off': off, 'def': de}

def rank(vals, high_good):
    """1 = best; ties share a rank"""
    ok = {t: v for t, v in vals.items() if v is not None and np.isfinite(v)}
    order = sorted(ok.values(), reverse=high_good)
    return {t: 1 + order.index(v) for t, v in ok.items()}

# opponent-adjusted value: own stat minus how far the opponents' allowed (or produced) average sits from D1 average, game-weighted
def season_avg(t, unit, k): return ST.get(t, {}).get(unit, {}).get(k)
keys_off = [k for k in next(iter(ST.values()))['off']]
keys_def = [k for k in next(iter(ST.values()))['def']]
avg = {('off', k): np.nanmean([ST[t]['off'][k] for t in ST if ST[t]['off'][k] is not None]) for k in keys_off}
avg.update({('def', k): np.nanmean([ST[t]['def'][k] for t in ST if ST[t]['def'][k] is not None]) for k in keys_def})
opps = b.groupby('team_location').opponent_team_location.apply(list).to_dict()
OPPOSITE = {'off': 'def', 'def': 'off'}
STEAL_LIKE = {'stl', 'blk'}             # forced by the defense: the opponent's offense doesn't have a matching number
ADJ = {}
for t in ST:
    ADJ[t] = {}
    for unit, keys in (('off', keys_off), ('def', keys_def)):
        for k in keys:
            v = ST[t][unit][k]
            if v is None or k in STEAL_LIKE or k in ('ppg',): continue
            # offense faced the opponents' defense; their defense "allowed" k on average; adjust by the gap to D1 average
            ok = [season_avg(o, OPPOSITE[unit], k) for o in opps.get(t, []) if o in ST]
            ok = [x for x in ok if x is not None]
            if not ok: continue
            ADJ[t][(unit, k)] = v - (np.mean(ok) - avg[(OPPOSITE[unit], k)])

R, RA = {}, {}
for unit, keys in (('off', keys_off), ('def', keys_def)):
    for k in keys:
        hg = (k not in OFF_LOW) if unit == 'off' else (k in DEF_HIGH)
        if k in NEUTRAL: hg = True
        R[(unit, k)] = rank({t: ST[t][unit][k] for t in ST}, hg)
        RA[(unit, k)] = rank({t: ADJ[t].get((unit, k)) for t in ST}, hg)
R_tempo = rank({t: ST[t]['tempo'] for t in ST}, True)

# ---------- schedule: game log, records, upcoming ----------
s = pd.read_parquet(SCHED)
s = s[s.season_type.isin([2, 3])].copy()
s['et'] = pd.to_datetime(s.date, utc=True).dt.tz_convert('America/New_York')
s['d'] = s.et.dt.strftime('%Y-%m-%d')
s = s[s.home_location.isin(G) | s.away_location.isin(G)]
done = s.status_type_completed.fillna(False).astype(bool) & s.home_score.notna()
s['done'] = done
s = s.sort_values('et')

def tmstr(ts):
    return ts.strftime('%a %b %-d') + (' ' + ts.strftime('%-I:%M %p') if (ts.hour, ts.minute) != (0, 0) else '')

prof = {}
for t in G:
    g = s[(s.home_location == t) | (s.away_location == t)]
    log, nxt = [], []
    for _, r in g.iterrows():
        home = r.home_location == t; opp = r.away_location if home else r.home_location
        neu = bool(r.neutral_site) if pd.notna(r.neutral_site) else False
        ha = 'N' if neu else ('vs' if home else '@')
        e = {'d': r.d, 'opp': opp, 'ha': ha, 'conf': bool(conf.get(opp) == conf[t]), 'd1': opp in G}
        if r.done:
            ts, os_ = float(r.home_score if home else r.away_score), float(r.away_score if home else r.home_score)
            e.update(res='W' if ts > os_ else 'L', pf=int(ts), pa=int(os_))
            if isinstance(r.notes_headline, str) and r.notes_headline: e['note'] = r.notes_headline
            log.append(e)
        elif r.d >= today:
            e['tm'] = tmstr(r.et); e['st'] = r.et.isoformat()
            if isinstance(r.notes_headline, str) and r.notes_headline: e['note'] = r.notes_headline
            nxt.append(e)
    W = lambda L: [sum(1 for x in L if x['res'] == 'W'), sum(1 for x in L if x['res'] == 'L')]
    streak = ''
    if log:
        last = log[-1]['res']; n = 0
        for x in reversed(log):
            if x['res'] != last: break
            n += 1
        streak = f'{last}{n}'
    d1 = [x for x in log if x['d1']]
    sos = np.mean([G[x['opp']]['g'] for x in d1]) if d1 else None
    prof[t] = {
        'rec': W(log), 'conf': W([x for x in log if x['conf']]), 'home': W([x for x in log if x['ha'] == 'vs']),
        'away': W([x for x in log if x['ha'] == '@']), 'neu': W([x for x in log if x['ha'] == 'N']), 'l10': W(log[-10:]),
        'streak': streak, 'top50': W([x for x in d1 if grank[x['opp']] <= 50]), 'top100': W([x for x in d1 if grank[x['opp']] <= 100]),
        'non_d1': len(log) - len(d1), 'sos': None if sos is None else round(float(sos), 1),
        'log': log, 'next': nxt,
    }
sos_rank = rank({t: prof[t]['sos'] for t in prof}, True)
remaining = {t: [G[x['opp']]['g'] for x in prof[t]['next'] if x['d1']] for t in prof}
rsos_rank = rank({t: (np.mean(v) if v else None) for t, v in remaining.items()}, True)

# conference standings place (by conference win %, then overall)
place = {}
for c in set(conf.values()):
    ts = [t for t in G if conf[t] == c]
    key = lambda t: (-(prof[t]['conf'][0] / max(1, sum(prof[t]['conf']))) if sum(prof[t]['conf']) else 0, -prof[t]['conf'][0], -G[t]['g'])
    for i, t in enumerate(sorted(ts, key=key)): place[t] = [i + 1, len(ts)]

r4 = lambda v: None if v is None else round(float(v), 4)
# compact layout (one file for all 365 teams): stats are [value, rank, adj rank]; games are short arrays
#   log:  [date, opponent, 'vs'|'@'|'N', 'W'|'L', points for, points against, event note]
#   next: [ISO start time, opponent, 'vs'|'@'|'N', event note]
out = {'updated': now.strftime('%a %b %-d, %-I:%M %p ET'), 'date': today, 'n': len(G),
       'season': int(s.season.max()) if len(s) else None, 'teams': {}}
for t in G:
    p = prof[t]; st = ST.get(t)
    q = {k: p[k] for k in ('rec', 'conf', 'home', 'away', 'neu', 'l10', 'streak', 'top50', 'top100', 'non_d1', 'sos')}
    q.update(sos_rank=sos_rank.get(t), rsos_rank=rsos_rank.get(t), place=place.get(t),
             rsos=None if not remaining[t] else round(float(np.mean(remaining[t])), 1),
             log=[[x['d'], x['opp'], x['ha'], x['res'], x['pf'], x['pa']] + ([x['note']] if x.get('note') else []) for x in p['log']],
             next=[[x['st'], x['opp'], x['ha']] + ([x['note']] if x.get('note') else []) for x in p['next']])
    if st:
        q['tempo'] = [round(float(st['tempo']), 1), R_tempo.get(t)]
        for unit in ('off', 'def'):
            q[unit] = {k: [r4(v), R[(unit, k)].get(t), RA[(unit, k)].get(t)] for k, v in st[unit].items()}
    out['teams'][t] = q

json.dump(out, open(OUT, 'w'), separators=(',', ':'))
print(f'{len(out["teams"])} profiles, {sum(1 for t in out["teams"].values() if "off" in t)} with box-score stats -> {OUT}')
