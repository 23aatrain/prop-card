import json, numpy as np
exec(open('evalbt.py').read().split("C = [g for g in G")[0])
O=[g for g in G if g.get('open') is not None and g['close'] is not None]
def line(name,B):
    if not B: return
    clv=float(np.mean([(g['close']-g['open'])*(1 if g['m']>g['open'] else -1) for g in B]))
    show(name,[('o' if g['m']>g['open'] else 'u',g['open'],g['actual']) for g in B],f'CLV {clv:+.2f}')
E=[g for g in O if abs(g['m']-g['open'])>=4]
print('== edge 4+ vs opener by season day (no games-played filter)')
for lo,hi in ((0,15),(15,30),(30,45),(45,60),(60,90),(90,120),(120,200)): line(f'day {lo}-{hi}',[g for g in E if lo<=g['dn']<hi])
print('== by month and season, with the live rule (day 30+, 8+ games)')
R=[g for g in E if g['dn']>=30 and min(g['gp_h'],g['gp_a'])>=8]
for m in ('12','01','02','03'):
    line(f'month {m} all',[g for g in R if g['day'][5:7]==m])
    for s in (2025,2026): line(f'   {s}',[g for g in R if g['day'][5:7]==m and g['season']==s])
print('== overs vs unders by phase (live rule)')
for nm,f in (('Dec',lambda g:g['day'][5:7]=='12'),('Jan-Feb',lambda g:g['day'][5:7] in('01','02')),('Mar+',lambda g:g['day'][5:7] in('03','04'))):
    line(nm+' overs',[g for g in R if f(g) and g['m']>g['open']]); line(nm+' unders',[g for g in R if f(g) and g['m']<g['open']])
print('== by games played by the less-experienced team (edge 4+, any day)')
for lo,hi in ((0,4),(4,8),(8,12),(12,20),(20,99)): line(f'gp {lo}-{hi}',[g for g in E if lo<=min(g['gp_h'],g['gp_a'])<hi])
print('== early season: does a bigger edge or different threshold work? (day < 30)')
for th in (4,6,8,10): line(f'Nov edge {th}+',[g for g in O if g['dn']<30 and abs(g['m']-g['open'])>=th])
line('Nov overs 4+',[g for g in E if g['dn']<30 and g['m']>g['open']]); line('Nov unders 4+',[g for g in E if g['dn']<30 and g['m']<g['open']])
print('== model accuracy by phase: avg miss, model vs opener vs close')
for nm,f in (('Nov',lambda g:g['dn']<30),('Dec',lambda g:30<=g['dn']<60),('Jan',lambda g:60<=g['dn']<90),('Feb',lambda g:90<=g['dn']<120),('Mar+',lambda g:g['dn']>=120)):
    S=[g for g in O if f(g)]; print(f'  {nm:<5} n {len(S):>5}  model {np.mean([abs(g["m"]-g["actual"]) for g in S]):.2f}  opener {np.mean([abs(g["open"]-g["actual"]) for g in S]):.2f}  close {np.mean([abs(g["close"]-g["actual"]) for g in S]):.2f}  avg |model-opener| {np.mean([abs(g["m"]-g["open"]) for g in S]):.2f}  4+ edges per 100 games {100*np.mean([abs(g["m"]-g["open"])>=4 for g in S]):.0f}')
print('== conference vs non-conference under the live rule')
line('conference',[g for g in R if g['confgame']]); line('non-conference',[g for g in R if not g['confgame']])
line('non-conf Dec',[g for g in R if not g['confgame'] and g['day'][5:7]=='12']); line('non-conf Jan on',[g for g in R if not g['confgame'] and g['day'][5:7]!='12'])
line('neutral site (rule)',[g for g in R if g['neutral']])
