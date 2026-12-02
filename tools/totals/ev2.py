import json, numpy as np
exec(open('evalbt.py').read().split("C = [g for g in G")[0])
O=[g for g in G if g.get('open') is not None and g['close'] is not None]
def run(name,f,side=None,key='open'):
    for s in (2025,2026,2027,'all'):
        B=[g for g in O if (s=='all' or g['season']==s) and f(g)]
        if not B: continue
        clv=float(np.mean([(g['close']-g['open'])*(1 if (side=='o' if side else g['m']>g['open']) else -1) for g in B]))
        show(f'{name} {s}',[((side or ('o' if g['m']>g['open'] else 'u')),g[key],g['actual']) for g in B],f'CLV {clv:+.2f}')
run('edge4+ dn>=30 gp8+',lambda g:abs(g['m']-g['open'])>=4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)
run('edge3+ dn>=30 gp8+',lambda g:abs(g['m']-g['open'])>=3 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)
run('edge5+ dn>=30 gp8+',lambda g:abs(g['m']-g['open'])>=5 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)
run('edge4+ dn>=30 gp8+ OVER',lambda g:(g['m']-g['open'])>=4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)
run('edge4+ dn>=30 gp8+ UNDER',lambda g:(g['m']-g['open'])<=-4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)
run('same bets graded at CLOSE',lambda g:abs(g['m']-g['open'])>=4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8,key='close')
run('over, spread 15+',lambda g:g.get('sp_close') is not None and abs(g['sp_close'])>=15,side='o')
run('over, spread 15+ Nov',lambda g:g.get('sp_close') is not None and abs(g['sp_close'])>=15 and g['dn']<30,side='o')
run('over, spread 15+ Dec on',lambda g:g.get('sp_close') is not None and abs(g['sp_close'])>=15 and g['dn']>=30,side='o')
run('over, spread 20+',lambda g:g.get('sp_close') is not None and abs(g['sp_close'])>=20,side='o')
# edge still there at close? i.e. model vs close after model agreed with move
print('games/day avg with rule:', round(sum(1 for g in O if abs(g['m']-g['open'])>=4 and g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8)/len({g['day'] for g in O if g['dn']>=30}),2))
# how much of the opener->close move does edge predict, by edge size
for lo,hi in ((2,4),(4,6),(6,99)):
    B=[g for g in O if lo<=abs(g['m']-g['open'])<hi and g['dn']>=30]
    mv=[(g['close']-g['open'])*(1 if g['m']>g['open'] else -1) for g in B]
    print(lo,hi,len(B),'avg move toward model',round(float(np.mean(mv)),2),'moved our way %',round(100*np.mean([m>0 for m in mv]),1),'against %',round(100*np.mean([m<0 for m in mv]),1))
