"""CBB 1H Unders, moving cutoff: which book is the best indicator? (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_best_indicator.py cbb-halves-hist/an.json.gz thescore-halves-hist/an.json.gz"""
import sys,json,gzip,collections
A=json.load(gzip.open(sys.argv[1]));TS={r['id']:r for r in json.load(gzip.open(sys.argv[2]))}
N={'69':'FanDuel','75':'BetMGM','49':'Caesars','4620':'theScore','2988':'Fanatics','68':'DraftKings','79':'bet365','71':'BetRivers'};MINE=('69','75','49','2988','4620')
sea=lambda d:int(d[:4])+(d[5:7]>='09');k=lambda o:100/o if o>0 else -o/100;nor=lambda s:.4652+.000492*min(s,30);G=collections.defaultdict(dict)
for r in A:
    if None in (r['h1h'],r['h1a']) or r['status']!='complete':continue
    LL=dict(r['L']);t=(TS.get(r['id']) or {}).get('L') or {}
    if t.get('4620') or t.get('4616'):LL['4620']=t.get('4620') or t.get('4616')
    for b in N:
        L=LL.get(b) or {};e,f=L.get('event') or {},L.get('firsthalf') or {};fg,u,sp=e.get('o') or e.get('u'),f.get('u'),e.get('sh')
        if fg and 100<=fg[0]<=200 and sp and u and u[1] and 40<=u[0]<=110:
            s=abs(sp[0]);G[r['id']][b]=dict(g=r['id'],y=sea(r['day']),b=b,l=u[0],o=u[1],fg=fg[0],sp=s,p=r['h1h']+r['h1a'],ex=u[0]/fg[0]-nor(s))
def rec(X):
    w=l=0;r=t=0
    for x in X:
        d=x['l']-x['p']
        if d:c=k(x['o']);t+=c;w+=d>0;l+=d<0;r+=1 if d>0 else -c
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*r/t if t else 0:+.1f}%"
def line(n,X):print(f'{n:34}',rec(X),'|',' '.join(f"{y}: {rec([x for x in X if x['y']==y])}" for y in(2025,2026,2027) if any(x['y']==y for x in X)))
C=.012-1e-9;ok=lambda x:x['o']>0 or x['o']>=-130;P=lambda D,b:b in D and D[b]['ex']>=C
print('=== the book passes: bet its own 1H Under');[line(N[b],[D[b] for D in G.values() if P(D,b) and ok(D[b])]) for b in N]
print('=== no filter: every 1H Under at the book (baseline)');[line(N[b],[D[b] for D in G.values() if b in D and ok(D[b])]) for b in N]
print('=== the book passes: bet the best number still above its cutoff at his OTHER books')
for b in N:
    X=[]
    for D in G.values():
        if not P(D,b):continue
        fl=(nor(D[b]['sp'])+.012)*D[b]['fg']-1e-6;q=[D[m] for m in MINE if m!=b and m in D and ok(D[m]) and D[m]['l']>=fl]
        if q:X.append(max(q,key=lambda x:(x['l'],-k(x['o']))))
    line(N[b],X)
print('=== how many books pass (all 8), best passing number at his books')
for lo,hi in((1,1),(2,2),(3,9)):
    X=[]
    for D in G.values():
        n=sum(P(D,b) for b in N);q=[D[m] for m in MINE if P(D,m) and ok(D[m])]
        if lo<=n<=hi and q:X.append(max(q,key=lambda x:(x['l'],-k(x['o']))))
    line(f'{lo}-{hi} pass',X)
print('=== how far the 1H total misses: avg(1H total - points), all games');[print(N[b],len(Z:=[D[b]['l']-D[b]['p'] for D in G.values() if b in D]),round(sum(Z)/len(Z),2),'passes',f"{100*sum(P(D,b) for D in G.values())/len(Z):.1f}%") for b in N]
print('=== current Discord rule (his books except Fanatics pass), split by how many others agree')
H=('69','75','49','4620');SG=('68','79','71')
def best(q):return max(q,key=lambda x:(x['l'],-k(x['o'])))
cur=[(best([D[m] for m in MINE if P(D,m) and ok(D[m])]),sum(P(D,b) for b in SG),sum(P(D,b) for b in N)) for D in G.values() if any(P(D,m) and ok(D[m]) for m in H)]
line('all',[x for x,_,_ in cur]);line('only one book passes',[x for x,_,n in cur if n==1]);line('2+ books pass',[x for x,_,n in cur if n>1]);line('none of DK/365/BR pass',[x for x,s,_ in cur if not s]);line('1+ of DK/365/BR passes',[x for x,s,_ in cur if s])
new=[]
for D in G.values():
    if any(P(D,m) and ok(D[m]) for m in H):continue
    F=[(nor(D[b]['sp'])+.012)*D[b]['fg']-1e-6 for b in SG if P(D,b)]
    q=[D[m] for m in MINE if m in D and ok(D[m]) and F and D[m]['l']>=min(F)]
    if q:new.append(best(q))
line('NEW: only DK/365/BR signal, his number still above cutoff',new)
