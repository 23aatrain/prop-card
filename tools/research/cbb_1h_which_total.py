"""CBB 1H Unders, moving cutoff: does the percentage have to use the same book's full-game total? (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_which_total.py cbb-halves-hist/an.json.gz"""
import sys,json,gzip,collections,statistics as st
A=json.load(gzip.open(sys.argv[1]));N={'69':'FanDuel','75':'BetMGM','49':'Caesars','2988':'Fanatics','68':'DraftKings','79':'bet365','71':'BetRivers'};MINE=('69','75','49','2988')
sea=lambda d:int(d[:4])+(d[5:7]>='09');k=lambda o:100/o if o>0 else -o/100;nor=lambda s:.4652+.000492*min(s,30);G=collections.defaultdict(dict)
for r in A:
    if None in (r['h1h'],r['h1a']) or r['status']!='complete':continue
    for b in N:
        L=r['L'].get(b) or {};e,f=L.get('event') or {},L.get('firsthalf') or {};fg,u,sp=e.get('o') or e.get('u'),f.get('u'),e.get('sh')
        if fg and 100<=fg[0]<=200 and sp:
            x=G[r['id']].setdefault(b,dict(g=r['id'],y=sea(r['day']),b=b,p=r['h1h']+r['h1a']));x.update(fg=fg[0],sp=abs(sp[0]))
            if u and u[1] and 40<=u[0]<=110:x.update(l=u[0],o=u[1])
for D in G.values():
    F=st.median([x['fg'] for x in D.values()]);S=st.median([x['sp'] for x in D.values()]);H=[x['l'] for x in D.values() if 'l' in x]
    for x in D.values():
        x['mfg']=F;x['nb']=len(D)
        if 'l' in x:x['own']=x['l']/x['fg']-nor(x['sp']);x['mid']=x['l']/F-nor(S);x['mh']=st.median(H)/F-nor(S)
def rec(X):
    w=l=0;r=t=0
    for x in X:
        d=x['l']-x['p']
        if d:c=k(x['o']);t+=c;w+=d>0;l+=d<0;r+=1 if d>0 else -c
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*r/t if t else 0:+.1f}%"
C=.012-1e-9
def run(n,f,fan=True):
    X=[]
    for D in G.values():
        q=[x for b,x in D.items() if b in MINE and (fan or b!='2988') and 'l' in x and (x['o']>0 or x['o']>=-130) and f(x,D)]
        if q:X.append(max(q,key=lambda x:(x['l'],-k(x['o']))))
    print(f'{n:52}',rec(X),'|',' '.join(f"{y}: {rec([x for x in X if x['y']==y])}" for y in(2025,2026,2027)));return X
own=lambda x,D=None:x['own']>=C;mid=lambda x,D=None:x['mid']>=C
for fan in(True,False):
    print('--- his books',('with' if fan else 'without'),'Fanatics')
    run("own total (rule now)",own,fan);run("middle total of all books",mid,fan);run("both pass",lambda x,D:own(x) and mid(x),fan)
    run("own passes, middle does NOT",lambda x,D:own(x) and not mid(x),fan);run("middle passes, own does NOT",lambda x,D:mid(x) and not own(x),fan)
    tr=lambda D:any(own(y) for b,y in D.items() if b in MINE and (fan or b!='2988') and 'l' in y)
    run("any his book passes, bet best number anywhere",lambda x,D:tr(D),fan)
    run("  another book passes, this one does NOT",lambda x,D:tr(D) and not own(x),fan)
    run("middle 1H and middle total pass, best number",lambda x,D:x['mh']>=C,fan)
