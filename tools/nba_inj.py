"""Injury numbers for the NBA model (Aidan, Dec 14 2026: "look into injuries" + "look into 2k video game like nfl does madden").

- Past games: each team's regulars who didn't play (tools/nba_absences.py), valued with their NBA 2K rating at the time
  (tools/nba_2k.py; box-score value if a player has no 2K rating). The ratings are fit on these full-strength results.
- Upcoming games: regulars on ESPN's injury report, weighted by their chance to sit:
  Out 100% (until ESPN's return date if it gives one; with no return date, 100% for 3 days, then 50% to day 10),
  out for the season 100%, Doubtful 80%, Questionable / Day-To-Day 50% for the next game, Probable 10%.
  Without an injury report the regulars who sat out the team's last game count as out for its next game.
Backtest (2025-26 blind, box-score values): knowing exactly who sits cut the average miss from 11.39 to 11.13 points;
this season, 2K values with last game's absences: 11.34 -> 11.24. Against DraftKings the model still loses, so lines stay information only.
"""
import os, json
import pandas as pd
import nba_absences as A
import nba_2k as K

KGS = 0.2      # box-score value -> points (tuned 2023-24 and 2024-25)
P_STATUS = {'out': 1.0, 'doubtful': 0.8, 'questionable': 0.5, 'day-to-day': 0.5, 'probable': 0.1}


class Injuries:
    def __init__(self, pb_path, inj_path=None, hist=None):
        self.P = A.load_players(pb_path)
        self.ab = A.absences(self.P, 0.2)
        self.now = A.absences.regulars_now
        self.h = hist if hist is not None else K.load()
        self.R = {}
        self.inj = {}
        self.report = None
        if inj_path and os.path.exists(inj_path):
            self.report = json.load(open(inj_path))
            for r in self.report.get('rows', []):
                if r.get('id'): self.inj[str(r['id'])] = r
        self.names = dict(zip(self.P.athlete_id.astype(str), self.P.athlete_display_name))

    def rat(self, date):
        if date not in self.R: self.R[date] = K.Ratings(self.h, date)
        return self.R[date]

    def val(self, a, em, gsv, team, date):
        o = self.rat(date).get(self.names.get(str(a), ''), team)
        return (K.value(o, em), o) if o is not None else (KGS * gsv, None)

    def past(self, g):
        """Add ah / aa (points each side was without) to a games frame from nba_model.load_games."""
        ab = self.ab.set_index(['gid', 'team'])
        def side(gid, t, date):
            if (gid, t) not in ab.index: return 0.0
            return sum(self.val(a, em, gsv, t, date)[0] for a, em, gsv in ab.loc[(gid, t), 'ids_act'])
        ds = g.dt.dt.strftime('%Y-%m-%d')
        g = g.copy()
        g['ah'] = [side(i, t, d) for i, t, d in zip(g.gid, g.home, ds)]
        g['aa'] = [side(i, t, d) for i, t, d in zip(g.gid, g.away, ds)]
        return g

    def p_out(self, r, days, nth):
        st = (r.get('status') or '').lower(); note = (r.get('note') or '').lower()
        if 'season' in note and ('out for' in note or 'season-ending' in note or 'rest of the season' in note): return 1.0
        if st == 'out':
            if r.get('ret'):
                return 1.0 if days < (pd.Timestamp(r['ret']) - pd.Timestamp.now().normalize()).days else 0.0
            return 1.0 if days <= 3 else 0.5 if days <= 10 else 0.0
        p = next((v for k, v in P_STATUS.items() if k in st or k in (r.get('fs') or '').lower()), 0.0)
        return p if nth == 0 else 0.0

    def upcoming(self, team, days, nth, today):
        """Expected points missing for `team` in a game `days` from now (its `nth` next game), and who."""
        tot, who = 0.0, []
        for a, em, gsv, name, played_last in self.now.get(team, []):
            if self.report is not None:
                r = self.inj.get(str(a))
                p = self.p_out(r, days, nth) if r else 0.0
                st = r.get('status', '') if r else ''
            else:
                p = 1.0 if (not played_last and nth == 0) else 0.0
                st = 'Sat out last game'
            if p <= 0: continue
            v, o = self.val(a, em, gsv, team, today)
            tot += p * v
            if p * v >= 0.3: who.append(dict(n=name, st=st, p=round(p, 2), pts=round(v, 1), ovr=o))
        return tot, sorted(who, key=lambda w: -w['pts'] * w['p'])
