"""NBA 2K ratings for the NBA model's injury numbers (Aidan, Dec 14 2026: "look into 2k video game like nfl does madden").

- nba-data/2k/history.csv (date, name, team, ovr): every NBA 2K overall rating change, one row per player per change. Built from
  the daily scrape of 2kratings.com in github.com/chadscriver/nba2k-statle (its git history from Aug 2026 on), then added to by
  the daily NBA run (python3 tools/nba_2k.py update CSV_URL_OR_FILE).
- ratings_asof(date): each player's latest rating before that date, so past games only use what was known then.
Player value in points = K2 x (usual minutes / 36) x max(0, overall - R2)^2: tuned on this season's games (2K-valued missing
players with last game's absences: average miss 11.24 vs 11.34 with no injury term).
"""
import sys, os, re, unicodedata, io
import pandas as pd

R2, K2 = 75.0, 0.012
HIST = os.path.join(os.path.dirname(__file__), '..', 'nba-data', '2k', 'history.csv')
TEAM = {'Atlanta Hawks': 'ATL', 'Boston Celtics': 'BOS', 'Brooklyn Nets': 'BKN', 'Charlotte Hornets': 'CHA', 'Chicago Bulls': 'CHI',
        'Cleveland Cavaliers': 'CLE', 'Dallas Mavericks': 'DAL', 'Denver Nuggets': 'DEN', 'Detroit Pistons': 'DET', 'Golden State Warriors': 'GS',
        'Houston Rockets': 'HOU', 'Indiana Pacers': 'IND', 'LA Clippers': 'LAC', 'Los Angeles Clippers': 'LAC', 'Los Angeles Lakers': 'LAL',
        'Memphis Grizzlies': 'MEM', 'Miami Heat': 'MIA', 'Milwaukee Bucks': 'MIL', 'Minnesota Timberwolves': 'MIN', 'New Orleans Pelicans': 'NO',
        'New York Knicks': 'NY', 'Oklahoma City Thunder': 'OKC', 'Orlando Magic': 'ORL', 'Philadelphia 76ers': 'PHI', 'Phoenix Suns': 'PHX',
        'Portland Trail Blazers': 'POR', 'Sacramento Kings': 'SAC', 'San Antonio Spurs': 'SA', 'Toronto Raptors': 'TOR', 'Utah Jazz': 'UTAH',
        'Washington Wizards': 'WSH'}


def key(n):
    n = unicodedata.normalize('NFKD', str(n)).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', n)
    return re.sub(r'[^a-z]', '', n)


def last(n):
    n = unicodedata.normalize('NFKD', str(n)).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', n).split()
    return re.sub(r'[^a-z]', '', n[-1]) if n else ''


def load():
    h = pd.read_csv(HIST)
    h['k'] = h.name.map(key); h['l'] = h.name.map(last); h['t'] = h.team.map(TEAM).fillna('')
    return h.sort_values('date')


class Ratings:
    """Ratings as of a date; lookup by name, then by last name + team when the name differs (Alex/Alexandre Sarr)."""
    def __init__(self, h, date):
        d = h[h.date < date].groupby('k').tail(1) if (h.date < date).any() else h.groupby('k').head(1)
        self.byk = dict(zip(d.k, d.ovr))
        lt = d.groupby(['l', 't']).ovr.agg(['first', 'size'])
        self.bylt = {k: v['first'] for k, v in lt.iterrows() if v['size'] == 1}

    def get(self, name, team=''):
        o = self.byk.get(key(name))
        if o is None: o = self.bylt.get((last(name), team))
        return o


def value(ovr, em):
    return K2 * em / 36 * max(0.0, ovr - R2) ** 2


def update(src, date):
    """Add today's ratings (only players whose rating or team changed)."""
    cur = pd.read_csv(src, usecols=['name', 'team', 'overall']).rename(columns={'overall': 'ovr'})
    h = pd.read_csv(HIST) if os.path.exists(HIST) else pd.DataFrame(columns=['date', 'name', 'team', 'ovr'])
    lastrow = h.groupby('name').tail(1).set_index('name') if len(h) else pd.DataFrame(columns=['team', 'ovr'])
    new = [(date, r.name, r.team, int(r.ovr)) for r in cur.itertuples()
           if r.name not in lastrow.index or int(lastrow.loc[r.name, 'ovr']) != int(r.ovr) or lastrow.loc[r.name, 'team'] != r.team]
    if new:
        h = pd.concat([h, pd.DataFrame(new, columns=['date', 'name', 'team', 'ovr'])])
        os.makedirs(os.path.dirname(HIST), exist_ok=True); h.to_csv(HIST, index=False)
    print(f'2K ratings {date}: {len(cur)} players, {len(new)} changes')


if __name__ == '__main__' and sys.argv[1] == 'update':
    update(sys.argv[2], sys.argv[3])
