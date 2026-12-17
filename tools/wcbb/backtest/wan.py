import json,gzip,numpy as np
from collections import Counter
from lib import rep
from wev import bets
A={k:v for k,v in json.load(open('wd/an.json')).items()};O={g['id']:g for g in json.load(open('wd/out.json'))['games']};L=json.load(open('wd/lines.json'));E={g['id']:g for g in json.load(gzip.open('wd/espn_games.json.gz','rt'))}
for s in range(2022,2028):
    a=[v for k,v in A.items() if O.get(k,{}).get('season')==s];print(s,len(a),{b:(sum('s'+b in v for v in a),sum('t'+b in v for v in a)) for b in('15','30','68','69','75','123')})
d=[(A[k]['t15']-L[k]['tc'],A[k]['t15'],L[k]['tc'],O[k]['actual'],O[k]['season']) for k in A if 't15' in A[k] and k in L and L[k]['tc'] and k in O]
print('AN15 vs ESPN close: n',len(d),'same',np.mean([x[0]==0 for x in d]).round(2),'within1',np.mean([abs(x[0])<=1 for x in d]).round(2),'MAE AN',np.mean([abs(x[1]-x[3]) for x in d]).round(2),'MAE ESPN',np.mean([abs(x[2]-x[3]) for x in d]).round(2))
S=[];e=[]
for g in json.load(open('wd/out.json'))['games']:
    if g['nonD1']:continue
    a=A.get(g['id'],{});g=dict(g,am=E[g['id']]['home']['pts']-E[g['id']]['away']['pts'],tc=a.get('t15'),to=a.get('t30'),sc=a.get('s15'),so=a.get('s30'))
    g['m']=g['p_tot']+(np.mean(e[-1500:]) if len(e)>300 else 0);e.append(g['actual']-g['p_tot']);S.append(g)
ok=[g for g in S if g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8]
c=[g for g in ok if g['tc']];o=[g for g in c if g['to']]
print('close MAE',np.mean([abs(g['tc']-g['actual']) for g in c]).round(2),'model',np.mean([abs(g['m']-g['actual']) for g in c]).round(2),'open',np.mean([abs(g['to']-g['actual']) for g in o]).round(2))
print('AN totals vs close');bets(c,lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(0,2,3,4,6))
print('AN totals vs open');bets(o,lambda g:g['m']-g['to'],lambda g:g['actual']-g['to'],ths=(0,2,3,4,6),mv=lambda g:g['tc']-g['to'])
for s in range(2022,2028):
    bets([g for g in c if g['season']==s],lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(3,4),lab=f'{s} close');bets([g for g in o if g['season']==s],lambda g:g['m']-g['to'],lambda g:g['actual']-g['to'],ths=(3,4),lab=f'{s} open',mv=lambda g:g['tc']-g['to'])
for n,f in(('over',1),('under',-1)):bets([g for g in c if (g['m']-g['tc'])*f>0],lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(3,4),lab=n+' close')
D=[g for g in S if g['day'][5:7]!='11' and g['sc'] is not None and abs(g['sc'])<20]
print('AN spreads vs close, Dec on',len(D));bets(D,lambda g:g['p_margin']-g['sc'],lambda g:g['am']-g['sc'])
D2=[g for g in D if g['so'] is not None];print('AN spreads vs open',len(D2));bets(D2,lambda g:g['p_margin']-g['so'],lambda g:g['am']-g['so'],mv=lambda g:g['sc']-g['so'])
for s in range(2022,2028):bets([g for g in D if g['season']==s],lambda g:g['p_margin']-g['sc'],lambda g:g['am']-g['sc'],ths=(5,7),lab=f'{s} close')
P=json.load(gzip.open('/home/claude/prop-card/wcbb-raw/an_picks.json.gz','rt'));print(len(P),Counter(p['type'] for p in P).most_common(6));
by={}
for p in P:
    if not p['is_live']:by.setdefault(p['name'],[]).append(p['units_net'] or 0)
print(sorted([(n,len(v),round(sum(v),1)) for n,v in by.items()],key=lambda x:-x[1])[:10])
