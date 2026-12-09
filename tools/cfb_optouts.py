"""Bowl-season opt-out value: how much a team's line should move for the players who won't play (Dec 4 2026).

Usage:
  python3 -I tools/cfb_optouts.py SEASON optouts.txt out.csv      value of announced absences, per team
  python3 -I tools/cfb_optouts.py SEASON --list "Team Name"        a team's regulars and their share of production

optouts.txt: one player per line, `team|player|reason` (schedule team names, e.g. `Cincinnati|Brendan Sorsby|transfer portal`).
Data: cfbfastR player box scores and schedule for SEASON (downloaded to /tmp/cfb_optouts/). A "regular" played at
least half his team's regular-season games (and 3+). Shares are of the team's regular-season totals:
  off_share = the absent regulars' rushing + receiving yards, def_share = their tackles + 3 x sacks,
  qb_out = 1 if the team's main passer (half or more of the pass attempts) is among them.

est_points = 7.0 x off_share + 5.2 x def_share + 3.8 x qb_out. These are how far bowl lines moved from open to
close for the absences in the 2024-25 bowls and CFP (88 games, Action Network open and consensus close, absences =
regulars who played the team's last game but not the bowl). Backtest of the same games: betting the side with the
smaller absence (absence gap 0.25+) went 19-6 at the OPENING line but 13-12 at the close, and fading a team whose
starting QB sat went 14-6 at the open and 10-10 at the close. So the edge is speed, not the closing number: bet
when the news is out and the line hasn't moved yet. Compare est_points with the move since the open; the gap is
the value left.
Only regulars who played the team's last regular-season game count (as in the backtest); one already out before then
(e.g. hurt since midseason) is listed in already_out with 0 points, since the opener already priced him (Dec 9 2026).
"""
import sys, os, re, unicodedata, urllib.request
import pandas as pd

Y = int(sys.argv[1])
T = '/tmp/cfb_optouts'; os.makedirs(T, exist_ok=True)
B = 'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-cfb-data/main/cfb'
for u, p in [(f'{B}/player_box/parquet/player_box_{Y}.parquet', f'{T}/pb_{Y}.parquet'),
             (f'{B}/cfb_schedules/parquet/cfb_schedules_{Y}.parquet', f'{T}/cs_{Y}.parquet')]:
    if not os.path.exists(p): urllib.request.urlretrieve(u, p)
s = pd.read_parquet(f'{T}/cs_{Y}.parquet')
reg = s[(s.season_type == 'regular') & (s.completed == True)]
p = pd.read_parquet(f'{T}/pb_{Y}.parquet')
p = p[p.athlete_name.fillna('').str.strip().ne('Team')]
for c in ['passingYards', 'rushingYards', 'receivingYards', 'totalTackles', 'sacks']: p[c] = pd.to_numeric(p[c], errors='coerce')
p['pa'] = pd.to_numeric(p['completions/passingAttempts'].astype(str).str.split('/').str[1], errors='coerce')
p = p[p.game_id.isin(reg.game_id)]
g = p.groupby(['team_id', 'athlete_id', 'athlete_name', 'game_id'], as_index=False).agg(pa=('pa', 'sum'), ru=('rushingYards', 'sum'), re=('receivingYards', 'sum'), tk=('totalTackles', 'sum'), sk=('sacks', 'sum'))
g['off'] = g.ru + g.re; g['dfn'] = g.tk + 3 * g.sk
names = dict(zip(s.home_team, s.home_id)); names.update(dict(zip(s.away_team, s.away_id)))
norm = lambda x: re.sub(r'[^a-z]', '', unicodedata.normalize('NFKD', str(x)).encode('ascii', 'ignore').decode().lower().replace(' jr', '').replace(' iii', '').replace(' ii', ''))


def regulars(team):
    tid = names[team]; G = g[g.team_id == tid]; n = G.game_id.nunique()
    P = G.groupby(['athlete_id', 'athlete_name']).agg(gp=('game_id', 'nunique'), pa=('pa', 'sum'), off=('off', 'sum'), dfn=('dfn', 'sum')).reset_index()
    P['off_share'] = P.off / max(G.off.sum(), 1); P['def_share'] = P.dfn / max(G.dfn.sum(), 1)
    P['main_qb'] = P.pa >= 0.5 * max(G.pa.sum(), 1)
    # Dec 9 2026: the backtest only counted regulars who played the team's last game, so a player already out before the
    # bowl (hurt since midseason, like Northwestern QB Aidan Chiles) is already in the line and counts 0 here.
    last = reg[(reg.home_id == tid) | (reg.away_id == tid)].sort_values('start_date').game_id.iloc[-1] if 'start_date' in reg else G.game_id.max()
    P['played_last'] = P.athlete_id.isin(G[G.game_id == last].athlete_id)
    return P[P.gp >= max(3, n * 0.5)].sort_values(['off_share', 'def_share'], ascending=False)


if sys.argv[2] == '--list':
    R = regulars(sys.argv[3])
    print(R[['athlete_name', 'gp', 'off_share', 'def_share', 'main_qb', 'played_last']].round(3).to_string(index=False)); sys.exit()
O = pd.read_csv(sys.argv[2], sep='|', names=['team', 'player', 'reason'], dtype=str).fillna('')
out = []
for team, d in O.groupby('team'):
    assert team in names, f'team not in schedule: {team}'
    R = regulars(team); R['k'] = R.athlete_name.map(norm)
    want = {norm(x): x for x in d.player}
    allhit = R[R.k.isin(want)]
    hit = allhit[allhit.played_last]
    gone = ', '.join(allhit[~allhit.played_last].athlete_name)
    miss = [v for k, v in want.items() if k not in set(R.k)]
    off, dfn, qb = hit.off_share.sum(), hit.def_share.sum(), int(hit.main_qb.any())
    out.append(dict(team=team, off_share=round(off, 3), def_share=round(dfn, 3), qb_out=qb, est_points=round(7.0 * off + 5.2 * dfn + 3.8 * qb, 1),
                    counted=', '.join(hit.athlete_name), not_regulars=', '.join(miss), already_out=gone))
pd.DataFrame(out).sort_values('est_points', ascending=False).to_csv(sys.argv[3], index=False)
print(pd.DataFrame(out).sort_values('est_points', ascending=False).to_string(index=False))
