import json,numpy as np
from lib import rep
from wev import bets
O=json.load(open('wd/out.json'))['games'];L=json.load(open('wd/lines.json'));S=[]
for g in O:
    l=L.get(g['id'])
    if l and not g['nonD1'] and l['tc']:S.append(dict(g,to=l['to'],tc=l['tc']))
# walk-forward bias: mean error of the previous 800 lined games
e=[];
for g in S:
    g['m']=g['p_tot']+(np.mean(e[-800:]) if len(e)>100 else 0)
    g['_e']=g['actual']-g['p_tot'];e.append(g['_e'])
for s in range(2022,2028):
    a=[g for g in S if g['season']==s];b=[g for g in a if g['to']];print(s,len(a),'MAE model',np.mean([abs(g['m']-g['actual']) for g in a]).round(2),'close',np.mean([abs(g['tc']-g['actual']) for g in a]).round(2),'open',np.mean([abs(g['to']-g['actual']) for g in b]).round(2) if b else '','move',np.mean([abs(g['tc']-g['to']) for g in b]).round(2) if b else '','over% close',np.mean([g['actual']>g['tc'] for g in a if g['actual']!=g['tc']]).round(3))
ok=[g for g in S if g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8];oo=[g for g in ok if g['to']]
print('v1 vs close');bets(ok,lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(0,2,4,6,8))
print('v1 vs open');bets(oo,lambda g:g['m']-g['to'],lambda g:g['actual']-g['to'],ths=(0,2,3,4,6,8),mv=lambda g:g['tc']-g['to'])
json.dump([dict(id=g['id'],m=g['m']) for g in S],open('wd/mt.json','w'))
print('\n--- stress: 4+ vs close / open by season, book, side, total level, gap size capped')
for s in range(2022,2028):
    bets([g for g in ok if g['season']==s],lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(2,4),lab=f'{s} close');bets([g for g in oo if g['season']==s],lambda g:g['m']-g['to'],lambda g:g['actual']-g['to'],ths=(2,4),lab=f'{s} open',mv=lambda g:g['tc']-g['to'])
for g in ok:g['b']=L[g['id']]['b']
for b in sorted({g['b'] for g in ok}):bets([g for g in ok if g['b']==b],lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(3,),lab=b+' close')
for n,f in(('over',1),('under',-1)):bets([g for g in ok if (g['m']-g['tc'])*f>0],lambda g:g['m']-g['tc'],lambda g:g['actual']-g['tc'],ths=(3,),lab=n+' close')
bets([g for g in oo if abs(g['tc']-g['to'])<=3],lambda g:g['m']-g['to'],lambda g:g['actual']-g['to'],ths=(2,3,4),lab='opener w/ move<=3')
print('big movers',sum(abs(g['tc']-g['to'])>6 for g in oo),[(g['day'],g['away'],g['home'],g['to'],g['tc'],round(g['m'],1),g['actual']) for g in oo if abs(g['tc']-g['to'])>6][:14])
w=[g for g in ok if abs(g['m']-g['tc'])>=6];print([(g['day'],g['away'],g['home'],g['b'],g['to'],g['tc'],round(g['m'],1),g['actual']) for g in w][:25])
