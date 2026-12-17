import json,gzip,numpy as np
from collections import defaultdict
from wev import bets
B=json.load(gzip.open('/home/claude/prop-card/wcbb-raw/box.json.gz','rt'));O=json.load(open('wd/out.json'))['games'];L=json.load(open('wd/lines.json'));E={g['id']:g for g in json.load(gzip.open('wd/espn_games.json.gz','rt'))}
def f(x,i=None):
    try:return float(x if i is None else x.split('-')[i])
    except:return 0.
log=defaultdict(lambda:defaultdict(list));n=defaultdict(int);sea=None;S=[]
for g in O:
    if g['season']!=sea:log.clear();n.clear();sea=g['season']
    P=B[g['id']][1];sh={};ls={}
    for s in('home','away'):
        t=E[g['id']][s]['id'];R=log[t];G=n[t];now={r[0] for r in (P.get(t) or {}).get('r',[]) if f(r[3][0])>0};val={p:max(np.mean([x[1] for x in v]),0)*len(v)/max(G,1) for p,v in R.items()};tot=sum(val.values()) or 1
        reg=[p for p,v in R.items() if len(v)>=3 and np.mean([x[0] for x in v])>=20 and G-v[-1][2]<=8]
        sh[s]=sum(val[p] for p in reg if p not in now)/tot if now and G>=5 else None;ls[s]=sum(val[p] for p in reg if R[p][-1][2]<G)/tot if G>=5 else None
    l=L.get(g['id'])
    if l and l['sc'] is not None and not g['nonD1'] and None not in sh.values() and None not in ls.values():
        S.append(dict(season=g['season'],c=-l['sc'],am=E[g['id']]['home']['pts']-E[g['id']]['away']['pts'],pm=g['p_margin'],gap=100*(sh['away']-sh['home']),lg=100*(ls['away']-ls['home'])))
    for s in('home','away'):
        t=E[g['id']][s]['id'];q=P.get(t)
        if not q:continue
        n[t]+=1;k=q['k'];ix={x:i for i,x in enumerate(k)}
        for r in q['r']:
            v=r[3];mn=f(v[0])
            if mn<=0:continue
            fg='fieldGoalsMade-fieldGoalsAttempted';ft='freeThrowsMade-freeThrowsAttempted';a=lambda x,i=None:f(v[ix[x]],i) if x in ix and ix[x]<len(v) else 0.
            gs=a('points')+.4*a(fg,0)-.7*a(fg,1)-.4*(a(ft,1)-a(ft,0))+.7*a('offensiveRebounds')+.3*a('defensiveRebounds')+a('steals')+.7*a('assists')+.7*a('blocks')-.4*a('fouls')-a('turnovers');log[t][r[0]].append((mn,gs,n[t]))
print('games',len(S));x=np.array([s['gap'] for s in S]);y=np.array([s['am']-s['pm'] for s in S]);print('points per 100% GmSc missing, vs model',round(100*(x@y)/(x@x),1),'vs close',round(100*(x@np.array([s['am']-s['c'] for s in S]))/(x@x),1))
print('players who actually sat, vs close');bets(S,lambda s:s['gap'],lambda s:s['am']-s['c'],ths=(5,10,20,30))
for y in range(2022,2028):bets([s for s in S if s['season']==y],lambda s:s['gap'],lambda s:s['am']-s['c'],ths=(20,),lab=str(y))
print('only who missed the last game (known ahead)');bets(S,lambda s:s['lg'],lambda s:s['am']-s['c'],ths=(5,10,20,30))
print('--- known-ahead by season');
for y in range(2022,2028):bets([s for s in S if s['season']==y],lambda s:s['lg'],lambda s:s['am']-s['c'],ths=(10,20),lab=str(y))
x=[s for s in S if abs(s['lg'])>=20];print('avg margin vs close toward healthy side',np.mean([np.sign(s['lg'])*(s['am']-s['c']) for s in x]).round(2),'median',np.median([np.sign(s['lg'])*(s['am']-s['c']) for s in x]))
print('placebo: random sign', [int(sum(np.random.default_rng(i).choice([-1,1],len(x))*np.array([s['am']-s['c'] for s in x])>0)) for i in range(5)],'of',len(x))
for n,fn in(('healthy=fav',lambda s:s['c']*s['lg']>0),('healthy=dog',lambda s:s['c']*s['lg']<0),('spread<20',lambda s:abs(s['c'])<20),('spread>=20',lambda s:abs(s['c'])>=20)):bets([s for s in x if fn(s)],lambda s:s['lg'],lambda s:s['am']-s['c'],ths=(20,),lab=n)
print('half a point / 1 worse');
for w in(.5,1,2):
    r=[np.sign(s['lg'])*(s['am']-s['c'])-w for s in x];print(w,sum(q>0 for q in r),sum(q<0 for q in r))
