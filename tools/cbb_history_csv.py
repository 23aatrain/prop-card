"""Write cbb-data/bet_history.csv (units only, no dollars) from the CBB Bet Card feed sheet's History tab values (JSON list of rows).
Usage: python3 history_csv.py <history_values.json> <out.csv>. The page cbb-history.html reads it (Aidan, Dec 4 2026)."""
import json, csv, re, sys
V = json.load(open(sys.argv[1])); V = V.get('values', V) if isinstance(V, dict) else V
H = V[0]; rows = [dict(zip(H, r + [''] * (len(H) - len(r)))) for r in V[1:]]
cols = ['date', 'kickoff', 'matchup', 'away', 'home', 'bet', 'type', 'line', 'odds', 'book', 'result', 'risk_u', 'win_u', 'pl_u', 'close_line', 'close_odds', 'clv_pts', 'clv_pct', 'why']
with open(sys.argv[2], 'w', newline='') as f:
    w = csv.writer(f); w.writerow(cols)
    for r in rows:
        if not re.match(r'win|loss|push', r.get('result', ''), re.I): continue
        m = re.search(r'risk ([\d.]+)u to win ([\d.]+)u', r.get('note', ''))
        rk, tw = (float(m.group(1)), float(m.group(2))) if m else (1.1, 1.0)
        res = r['result'].strip().title()
        pl = tw if res == 'Win' else -rk if res == 'Loss' else 0.0
        why = re.sub(r'\$\s?[\d,.]+', '', r.get('why', ''))          # public file: never a dollar amount
        w.writerow([r['date'], r['kickoff'], r['matchup'], r['away'], r['home'], r['bet'], r['type'], r['line'], r['odds'], r['book'], res,
                    f'{rk:.2f}', f'{tw:.2f}', f'{pl:.2f}', r.get('close_line', ''), r.get('close_odds', ''), r.get('clv_pts', ''), r.get('clv_pct', ''), why])
print('history rows written')
