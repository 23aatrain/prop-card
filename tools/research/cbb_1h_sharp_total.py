"""CBB 1H Unders: is any book's full-game total sharp enough to judge every book's 1H line against? (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_sharp_total.py cbb-halves-hist/an.json.gz thescore-halves-hist/an.json.gz"""
import sys,json,gzip,collections,statistics as st
A=json.load(gzip.open(sys.argv[1]));TS={r['id']:r for r in json.load(gzip.open(sys.argv[2]))}
N={'69':'FanDuel','75':'BetMGM','49':'Caesars','4620':'theScore','2988':'Fanatics','68':'DraftKings','79':'bet365','71':'BetRivers'};MINE=('69','75','49','2988','4620')
sea=lambda d:int(d[:4])+(d[5:7]>='09');k=lambda o:100/o if o>0 else -o/100;nor=lambda s:.4652+.000492*min(s,30);G=collections.defaultdict(dict);FIN={};H1={}
for r in A:
    if None in (r['h1h'],r['h1a']) or r['status']!='complete':continue
    H1[r['id']]=r['h1h']+r['h1a'];f=[r.get(x) for x in('hp','ap')]
    if None not in f:FIN[r['id']]=sum(f)
    LL=dict(r['L']);t=(TS.get(r['id']) or {}).get('L') or {}
    if t.get('4620') or t.get('4616'):LL['4620']=t.get('4620') or t.get('4616')
    for b in N:
        L=LL.get(b) or {};e,f=L.get('event') or {},L.get('firsthalf') or {};fg,u,sp=e.get('o') or e.get('u'),f.get('u'),e.get('sh')
        if fg and 100<=fg[0]<=200 and sp:
            x=G[r['id']][b]=dict(g=r['id'],y=sea(r['day']),b=b,fg=fg[0],sp=abs(sp[0]),p=H1[r['id']])
            if u and u[1] and 40<=u[0]<=110:x.update(l=u[0],o=u[1])
print('games',len(G),'with finals',len(FIN))
print('=== full-game total: average miss vs the middle of the other books, same games')
for b in N:
    a=[];m=[];W=L=0
    for g,D in G.items():
        o=[x['fg'] for c,x in D.items() if c!=b]
        if b not in D or len(o)<2 or g not in FIN:continue
        c=st.median(o);f=FIN[g];a.append(abs(D[b]['fg']-f));m.append(abs(c-f))
        if abs(D[b]['fg']-c)>=1:W+=a[-1]<m[-1];L+=a[-1]>m[-1]
    d=[x-y for x,y in zip(a,m)]
    if len(a)>50:print(f"{N[b]:11} n={len(a):5} miss {sum(a)/len(a):.3f} others {sum(m)/len(m):.3f} diff {sum(d)/len(d):+.3f} (se {st.pstdev(d)/len(d)**.5:.3f}) | 1+ apart: closer {W}-{L} {100*W/max(1,W+L):.1f}%")
def rec(X):
    w=l=0;r=t=0
    for x in X:
        d=x['l']-x['p']
        if d:c=k(x['o']);t+=c;w+=d>0;l+=d<0;r+=1 if d>0 else -c
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*r/t if t else 0:+.1f}%"
def line(n,X):print(f'{n:44}',rec(X),'|',' '.join(f"{y}: {rec([x for x in X if x['y']==y])}" for y in(2025,2026,2027) if any(x['y']==y for x in X)))
C=.012-1e-9
def run(n,ref,own=None,books=('69','75','49','4620')):
    X=[]
    for D in G.values():
        R=ref(D)
        if own is None and not R:continue
        q=[]
        for b in books:
            x=D.get(b)
            if not x or 'l' not in x or not(x['o']>0 or x['o']>=-130):continue
            o=x['l']/x['fg']-nor(x['sp'])>=C;s=bool(R) and x['l']/R[0]-nor(R[1])>=C
            if (o if own=='own' else (s and not o) if own=='only' else (o and s) if own=='both' else s):q.append(x)
        if q:X.append(max(q,key=lambda x:(x['l'],-k(x['o']))))
    line(n,X)
bk=lambda b:lambda D:(D[b]['fg'],D[b]['sp']) if b in D else None
mid=lambda D:(st.median([x['fg'] for x in D.values()]),st.median([x['sp'] for x in D.values()]))
print('=== judge every 1H line at his books (not Fanatics) against ONE total');run("the book's own total (rule now)",mid,'own')
for b in ('68','79','71','69','4620','49','75','2988'):run(N[b]+"'s total",bk(b))
run('middle of all books',mid)
print('=== plays that only the outside total finds (own total does not pass)')
for b in ('68','79','71','69','4620'):run(N[b]+' only',bk(b),'only')
run('middle only',mid,'only')
print('=== own total passes AND the outside total passes')
for b in ('68','79','71'):run('own + '+N[b],bk(b),'both')
print('=== same games only: the book\'s own total vs that one total')
ALL=dict(G)
for b in ('68','79','71','69','4620','49','2988','75'):
    G={g:D for g,D in ALL.items() if b in D};run('own, games '+N[b]+' lists',mid,'own');run('  '+N[b]+"'s total",bk(b))
G=ALL
