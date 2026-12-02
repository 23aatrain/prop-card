import json, gzip, numpy as np
exec(open('evalbt.py').read().split("C = [g for g in G")[0])
O=[g for g in G if g.get('open') is not None and g['close'] is not None]
R=[g for g in O if abs(g['m']-g['open'])>=4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8]
print('rule bets',len(R))
for w in (0,0.5,1,1.5,2):
    show(f'line {w} worse than opener',[('o',g['open']+w,g['actual']) if g['m']>g['open'] else ('u',g['open']-w,g['actual']) for g in R])
for lo,hi in ((4,5),(5,6),(6,99)):
    show(f'edge {lo}-{hi}',[('o' if g['m']>g['open'] else 'u',g['open'],g['actual']) for g in R if lo<=abs(g['m']-g['open'])<hi])
# rule on whatever line: bet when edge vs line available >= X where line = open moved w toward model, only if still >=3 edge
for keep in (2,3,4):
    B=[]
    for g in R:
        s=1 if g['m']>g['open'] else -1
        # assume he gets the worse of open and midpoint(open, close) when it moved toward the model
        mv=(g['close']-g['open'])*s; line=g['open']+s*max(0,mv)/2
        if (g['m']-line)*s>=keep: B.append(('o' if s>0 else 'u',line,g['actual']))
    show(f'midpoint line, still {keep}+ edge',B)
# analysts
P=json.load(gzip.open('data/an_picks.json.gz','rt'))
P=[p for p in P if p.get('period') in (None,'game') and not p.get('live') and p['type'] in ('over','under')]
X=json.load(open('/home/claude/prop-card/experts.json'))['cbb']
ok={n for n,v in X['an'].items() if v.get('ok')}; users=X.get('an_users',{})
import re,unicodedata
def ekey(s):
    s=unicodedata.normalize('NFKD',str(s or '')).encode('ascii','ignore').decode(); return re.sub(r'[^a-z0-9]','',s.lower())
e2a={v:k for k,v in an2e.items()}
bygid={}
for p in P:
    k=users.get(str(p.get('user') or '').lower()) or ekey(p['name'])
    if k in ok or ekey(k) in {ekey(x) for x in ok}: bygid.setdefault(str(p['gid']),set()).add(p['type'])
print('ok analysts',len(ok),'games with their totals picks',len(bygid))
ag,dis,none=[],[],[]
for g in R:
    side='over' if g['m']>g['open'] else 'under'; t=bygid.get(str(e2a.get(g['id'])),set())
    b=('o' if side=='over' else 'u',g['open'],g['actual'])
    (ag if t=={side} else dis if t and side not in t else none).append(b)
show('CBB-list analyst agrees',ag); show('analyst on other side',dis); show('no analyst',none)
