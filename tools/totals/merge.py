"""Daily run: history (cbb-totals-data branch, seasons through 2025-26) + this run's fresh pull of later seasons -> data/ for model.py."""
import json, gzip, sys
hist, new, dst = sys.argv[1:4]
for n in ('an_games', 'an_picks', 'espn_games'):
    H = [r for r in json.load(gzip.open(f'{hist}/{n}.json.gz', 'rt')) if r['season'] <= 2026]
    N = json.load(gzip.open(f'{new}/{n}.json.gz', 'rt'))
    with gzip.open(f'{dst}/{n}.json.gz', 'wt') as f: json.dump(H + N, f, separators=(',', ':'))
    print(n, len(H), '+', len(N))
with gzip.open(f'{dst}/upcoming.json.gz', 'wt') as f: json.dump(json.load(gzip.open(f'{new}/upcoming.json.gz', 'rt')), f)
