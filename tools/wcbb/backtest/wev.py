import json,numpy as np,sys
from lib import rep
O=json.load(open('wd/out.json'))['games'];L=json.load(open('wd/lines.json'))
def bets(S,key_gap,res,odds=None,ths=(0,2,3,4,5,7),lab='',mv=None):
    for t in ths:
        B=[g for g in S if abs(key_gap(g))>=t and key_gap(g)!=0]
        if len(B)<15:continue
        pl=np.array([0. if res(g)==0 else (100/110 if res(g)*key_gap(g)>0 else -1.) for g in B]);w=(pl>0).sum();l=(pl<0).sum()
        print(f'  {lab} {t}+  {w}-{l} {100*w/max(1,w+l):.1f}%',rep(pl),'' if mv is None else f'moved our way {np.mean([np.sign(key_gap(g))*mv(g) for g in B]):+.2f}')
if __name__=='__main__':
    fl=0;S=[]
    for g in O:
        l=L.get(g['id'])
        if not l or g['nonD1'] or l['sc'] is None:continue
        g=dict(g);so,sc=l['so'],l['sc']
        if so is not None and abs(so)>=3 and abs(so+sc)<4 and abs(so-sc)>6: so=-so;fl+=1
        g['o']=None if so is None else -so;g['c']=-sc;g['to']=l['to'];g['tc']=l['tc'];g['b']=l['b'];S.append(g)
    print('lined',len(S),'reversed openers fixed',fl)
    for g in S: g['act_m']=None
    G={x['id']:x for x in json.load(__import__('gzip').open('wd/espn_games.json.gz','rt'))}
    for g in S:g['am']=G[g['id']]['home']['pts']-G[g['id']]['away']['pts']
    big=[g for g in S if abs(g['am']-g['c'])>45];print('wild',len(big))
    # closing sign sanity
    print('corr close,margin',np.corrcoef([g['c'] for g in S],[g['am'] for g in S])[0,1].round(3))
    for s in range(2022,2028):
        a=[g for g in S if g['season']==s];
        if not a:continue
        oo=[g for g in a if g['o'] is not None]
        print(s,len(a),'MAE model',np.mean([abs(g['p_margin']-g['am']) for g in a]).round(2),'close',np.mean([abs(g['c']-g['am']) for g in a]).round(2),'| with opener',len(oo),'open',np.mean([abs(g['o']-g['am']) for g in oo]).round(2) if oo else '', 'close',np.mean([abs(g['c']-g['am']) for g in oo]).round(2) if oo else '','avg spread',np.mean([abs(g['c']) for g in a]).round(1),'move',np.mean([abs(g['c']-g['o']) for g in oo]).round(2) if oo else '')
    D=[g for g in S if g['day'][5:7]!='11' and abs(g['c'])<20]
    print('model vs CLOSE, Dec on, spread<20');bets(D,lambda g:g['p_margin']-g['c'],lambda g:g['am']-g['c'])
    Do=[g for g in D if g['o'] is not None];print('model vs OPEN, Dec on');bets(Do,lambda g:g['p_margin']-g['o'],lambda g:g['am']-g['o'],mv=lambda g:g['c']-g['o'])
    N=[g for g in S if g['day'][5:7]=='11' and g['o'] is not None];print('Nov vs OPEN');bets(N,lambda g:g['p_margin']-g['o'],lambda g:g['am']-g['o'],mv=lambda g:g['c']-g['o'])
    print('home ats vs close',np.mean([g['am']>g['c'] for g in S if g['am']!=g['c']]).round(3))
