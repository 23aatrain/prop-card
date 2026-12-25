"""How many of the players who really sat out each finished bowl did the news check have? (Dec 24 2026, Aidan: "Also other players out")

usage: python3 tools/cfb_absence_audit.py            needs /tmp/cfb_optouts data (downloaded here if missing); prints a table

"Sat out" = a regular (half his team's games, 3+) who played the team's last game before the bowl but has no stat line in the
bowl. Points use tools/cfb_optouts.py's weights. A quiet backup can have no stat line and still have dressed, so only players worth
0.2+ points are listed. Offensive linemen have no box-score stats, so neither the points nor this audit can see them.
"""
import json, os, re, unicodedata, urllib.request
import pandas as pd
Y = 2026; R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = '/tmp/cfb_optouts'; os.makedirs(T, exist_ok=True)
B = 'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-cfb-data/main/cfb'
for u, p in ((f'{B}/player_box/parquet/player_box_{Y}.parquet', f'{T}/pb_{Y}.parquet'), (f'{B}/cfb_schedules/parquet/cfb_schedules_{Y}.parquet', f'{T}/cs_{Y}.parquet')):
    if not os.path.exists(p): urllib.request.urlretrieve(u, p)
N = lambda x: re.sub(r'(jr|sr|iii|ii|iv)$', '', re.sub(r'[^a-z]', '', unicodedata.normalize('NFKD', str(x)).encode('ascii', 'ignore').decode().lower()))
s = pd.read_parquet(f'{T}/cs_{Y}.parquet'); p = pd.read_parquet(f'{T}/pb_{Y}.parquet'); p = p[p.athlete_name.fillna('').str.strip().ne('Team')]
for c in ('rushingYards', 'receivingYards', 'totalTackles', 'sacks'): p[c] = pd.to_numeric(p[c], errors='coerce').fillna(0)
p['pa'] = pd.to_numeric(p['completions/passingAttempts'].astype(str).str.split('/').str[1], errors='coerce').fillna(0)
p['off'] = p.rushingYards + p.receivingYards; p['dfn'] = p.totalTackles + 3 * p.sacks
A = json.load(open(f'{R}/cfb-data/cfb_absences.json'))
key = lambda k: {(x['team'], N(x['player'])) for x in A.get(k) or []}
out, unc = key('absences'), key('unconfirmed')
tot = dict(out=0, unconfirmed=0, missed=0); pts = dict(out=0., unconfirmed=0., missed=0.)
for g in s[(s.season_type != 'regular') & (s.completed == True) & s.playoff_competition.isna()].sort_values('start_date').itertuples():
    for team, tid in ((g.away_team, g.away_id), (g.home_team, g.home_id)):
        bowl = set(p[(p.game_id == g.game_id) & (p.team_id == tid)].athlete_id)
        if len(bowl) < 15: continue
        prev = s[((s.home_id == tid) | (s.away_id == tid)) & (s.start_date < g.start_date) & (s.completed == True)].sort_values('start_date')
        q = p[(p.team_id == tid) & p.game_id.isin(prev.game_id)]; last = set(q[q.game_id == prev.game_id.iloc[-1]].athlete_id)
        P = q.groupby(['athlete_id', 'athlete_name']).agg(gp=('game_id', 'nunique'), pa=('pa', 'sum'), off=('off', 'sum'), dfn=('dfn', 'sum')).reset_index()
        P = P[(P.gp >= max(3, q.game_id.nunique() * .5)) & P.athlete_id.isin(last) & ~P.athlete_id.isin(bowl)]
        P['pts'] = 7 * P.off / max(q.off.sum(), 1) + 5.2 * P.dfn / max(q.dfn.sum(), 1) + 3.8 * (P.pa >= .5 * max(q.pa.sum(), 1))
        L = []
        for r in P[P.pts >= .2].sort_values('pts', ascending=False).itertuples():
            k = (team, N(r.athlete_name)); w = 'out' if k in out else 'unconfirmed' if k in unc else 'missed'
            tot[w] += 1; pts[w] += r.pts; L.append(f"{'' if w == 'out' else '? ' if w == 'unconfirmed' else 'MISSED '}{r.athlete_name} {r.pts:.1f}")
        print(f'{g.start_date[:10]} {team}: ' + (', '.join(L) or 'nobody'))
print('logged out / logged unconfirmed / missed:', tot, {k: round(v, 1) for k, v in pts.items()})
