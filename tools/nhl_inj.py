"""Injury numbers for the NHL model (Aidan, Dec 14 2026: do for NHL what was done for NBA, which included injuries).

- Goalies: handled in nhl_model (each goalie has his own rating; the line uses that night's starter).
- Skaters: a "regular" = played for the team in at least one of its last 10 games, averages MINREG+ minutes in his own last
  10 games, and hasn't since played for another team. His value in goals per game =
  KS x (usual minutes / 60) x (points per 60 this season, shrunk toward his position's average - replacement level) / 2.7
  (about 2.7 points are handed out per goal). Past games: regulars who didn't play are added back so the ratings are fit on
  full-strength results. Upcoming games: regulars on ESPN's NHL injury report, weighted by their chance to sit
  (Out / IR 100%, Day-To-Day 50% for the next game). Without a report, regulars who missed the last game count as out next game.
"""
import os, json, re, unicodedata
import numpy as np, pandas as pd

KS, MINREG, K0 = 1.0, 14.0, 400.0
AVG = {'F': 2.0, 'D': 1.0}      # points per 60 (shrink target)
REPL = {'F': 1.2, 'D': 0.55}    # replacement level, points per 60
P_STATUS = {'out': 1.0, 'injured reserve': 1.0, 'suspension': 1.0, 'day-to-day': 0.5, 'questionable': 0.5, 'doubtful': 0.8, 'probable': 0.1}


def nkey(n):
    n = unicodedata.normalize('NFKD', str(n)).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', n).replace('.', ' ').split()
    return (n[0][:1] if n else '') + '|' + (re.sub(r'[^a-z]', '', n[-1]) if n else '')


def load_skaters(path):
    s = pd.read_parquet(path)
    toi = s.toi.fillna('0:00').astype(str)
    s['min'] = toi.map(lambda t: int(t.split(':')[0]) + int(t.split(':')[1]) / 60 if ':' in t else 0.0)
    s['pos'] = np.where(s.position.astype(str).str.upper().str.startswith('D'), 'D', 'F')
    s['team'] = s.team_abbrev.replace({'ARI': 'UTA'})
    s['gid'] = s.game_id.astype(int)
    s['date'] = pd.to_datetime(s.game_date)
    return s[s['min'] > 0][['gid', 'date', 'team', 'player_id', 'player_name', 'pos', 'min', 'points', 'shots_on_goal']].sort_values(['date', 'gid'])


def value(pts, mins, pos, em):
    p60 = (pts + AVG[pos] * K0 / 60) / (mins + K0) * 60
    return KS * em / 60 * max(0.0, p60 - REPL[pos]) / 2.7


def absences(s):
    """Per team-game: goals per game of regulars missing (act = didn't play this game; prev = also missed the previous game).
    Returns (frame gid/team/act/prev/who, dict team -> current regulars [(pid, name, value, pos, played_last, em)])."""
    rows, now = [], {}
    tot = {}                     # pid -> [points, minutes] so far
    last_team = {}
    for team, tg in s.groupby('team'):
        pass
    games = s[['gid', 'date', 'team']].drop_duplicates().sort_values(['date', 'gid'])
    by_tg = {k: v for k, v in s.groupby(['gid', 'team'])}
    hist = {}                    # team -> list of (gid, set(pids))
    pmins = {}                   # pid -> list of minutes (own games)
    info = {}
    for x in games.itertuples():
        t = x.team; h = hist.setdefault(t, [])
        cur = by_tg[(x.gid, t)]
        here = set(cur.player_id)
        def regs():
            recent = h[-10:]
            seen = set().union(*[p for _, p in recent]) if recent else set()
            out = []
            for pid in seen:
                if last_team.get(pid) != t: continue
                em = np.mean(pmins[pid][-10:])
                if em < MINREG: continue
                pts, mins = tot.get(pid, (0, 0)); pos, nm = info[pid]
                out.append((pid, nm, value(pts, mins, pos, em), pos, pid in (recent[-1][1] if recent else set()), em))
            return out
        R = regs()
        act = [r for r in R if r[0] not in here]
        prev = [r for r in act if not r[4]]
        rows.append((x.gid, t, sum(r[2] for r in act), sum(r[2] for r in prev), [r[1] for r in act]))
        for r in cur.itertuples():
            a = tot.get(r.player_id, (0, 0)); tot[r.player_id] = (a[0] + r.points, a[1] + r.min)
            pmins.setdefault(r.player_id, []).append(r.min); last_team[r.player_id] = t; info[r.player_id] = (r.pos, r.player_name)
        h.append((x.gid, here))
    for t in hist:
        recent = hist[t][-10:]
        seen = set().union(*[p for _, p in recent])
        L = []
        for pid in seen:
            if last_team.get(pid) != t: continue
            em = np.mean(pmins[pid][-10:])
            if em < MINREG: continue
            pts, mins = tot[pid]; pos, nm = info[pid]
            L.append((pid, nm, value(pts, mins, pos, em), pos, pid in recent[-1][1], em))
        now[t] = sorted(L, key=lambda r: -r[2])
    return pd.DataFrame(rows, columns=['gid', 'team', 'act', 'prev', 'who']), now


class Injuries:
    def __init__(self, skater_path, inj_path=None):
        self.S = load_skaters(skater_path)
        self.ab, self.now = absences(self.S)
        self.report = None; self.inj = {}
        if inj_path and os.path.exists(inj_path):
            self.report = json.load(open(inj_path))
            for r in self.report.get('rows', []):
                self.inj[(r.get('team'), nkey(r.get('name', '')))] = r

    def past(self, g, col='act'):
        """Add mh / ma (goals per game each side was without) to a games frame from nhl_model.load_games."""
        ab = self.ab.set_index(['gid', 'team'])[col]
        g = g.copy()
        g['mh'] = [float(ab.get((i, t), 0.0)) for i, t in zip(g.gid, g.home)]
        g['ma'] = [float(ab.get((i, t), 0.0)) for i, t in zip(g.gid, g.away)]
        return g

    def p_out(self, r, days, nth):
        st = (r.get('status') or '').lower()
        if r.get('ret'):
            try:
                if days >= (pd.Timestamp(r['ret']) - pd.Timestamp.now().normalize()).days: return 0.0
            except Exception: pass
        p = next((v for k, v in P_STATUS.items() if k in st), 0.0)
        if p >= 1.0: return 1.0 if days <= 14 or 'reserve' in st else 0.5
        return p if nth == 0 else 0.0

    def upcoming(self, team, days, nth):
        tot, who = 0.0, []
        for pid, name, v, pos, played_last, em in self.now.get(team, []):
            if self.report is not None:
                r = self.inj.get((team, nkey(name)))
                p = self.p_out(r, days, nth) if r else 0.0; st = r.get('status', '') if r else ''
            else:
                p = 1.0 if (not played_last and nth == 0) else 0.0; st = 'Missed last game'
            if p <= 0: continue
            tot += p * v
            if p * v >= 0.02: who.append(dict(n=r.get('name', name) if self.report is not None and r else name, st=st, p=round(p, 2), g=round(v, 2), pos=pos))
        return tot, sorted(who, key=lambda w: -w['g'] * w['p'])
