"""CBB 1H Unders at his books, split by totals model v2 (fitted on the other season; 2024-25 and 2025-26) (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_v2_his_books.py an.json.gz games.json"""
import sys, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    exec(open('tools/research/cbb_1h_model_agree.py').read()); V2 = M
    sys.argv = ['x', sys.argv[1]]; exec(open('tools/research/cbb_1h_how_to_bet.py').read())
def show(n, X):
    X = [x for x in X if x and x['g'] in V2]; print('\n==', n)
    m = lambda x: V2[x['g']]; full = lambda x: min((G[x['g']][b]['l']/G[x['g']][b]['sh'] for b in (x['b'],)))
    line('all with a V2 total', X)
    line('V2 likes Under', [x for x in X if full(x) > m(x)['mt']]); line('V2 likes Over', [x for x in X if full(x) < m(x)['mt']])
    line('V2 Under by 1+', [x for x in X if full(x)-m(x)['mt'] >= 1]); line('V2 Under by 2+', [x for x in X if full(x)-m(x)['mt'] >= 2])
    pk = lambda x, s: m(x)['dn'] >= 30 and min(m(x)['gp_h'], m(x)['gp_a']) >= 8 and s*(m(x)['open']-m(x)['mt']) >= 3
    line('official V2 Under pick (3+ off open)', [x for x in X if pk(x, 1)]); line('official V2 Over pick', [x for x in X if pk(x, -1)])
show('MOVING CUTOFF, HIS BOOKS', best([x for x in Q if x['b'] in MINE and ok(x, -130)]))
S1 = []
for D in G.values():
    if sig(D, 1):
        x = his(D)
        if x and x['l'] >= max(D[b]['l'] for b in SG if b in D and D[b]['ex'] >= .012-1e-9): S1.append(x)
show('ANOTHER BOOK AGREES, HIS NUMBER AS GOOD', S1)
show('FLAT 48%, HIS BOOKS', best([x for x in R if x['b'] in MINE and x['sh'] >= .48-1e-9 and ok(x, -130)]))
show('EVERY 1H UNDER, HIS BOOKS', best([x for x in R if x['b'] in MINE and ok(x, -130)]))
