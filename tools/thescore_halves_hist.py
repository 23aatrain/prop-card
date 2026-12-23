"""One-off: theScore Bet's past CBB full-game and first-half lines, to test it with the 1H Under rules (Aidan, Dec 23 2026: "Look into
ScoreBet as well"). Same pull as tools/cbb_halves_hist.py with only theScore's feeds (4620, and 4616 Massachusetts), no ESPN.
  python3 tools/thescore_halves_hist.py OUT_DIR"""
import sys, os, json, gzip
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cbb_halves_hist as H
H.BOOKS = ['4620', '4616']
D = [d for a, b in ((date(2024, 11, 4), date(2025, 4, 8)), (date(2025, 11, 3), date(2026, 4, 7)), (date(2026, 11, 2), date.today())) for d in (a + timedelta(days=i) for i in range((b - a).days + 1))]
with ThreadPoolExecutor(4) as P: G = [dict(id=r['id'], day=r['day'], L=r['L']) for _, o, _ in P.map(H.an_day, D) for r in o if r['L']]
os.makedirs(sys.argv[1], exist_ok=True)
with gzip.open(sys.argv[1] + '/an.json.gz', 'wt') as f: json.dump(G, f, separators=(',', ':'))
print(len(G), 'games with a theScore line')
