"""NBA first-half Unders by first-half share of the full-game total (Aidan, Dec 23 2026). One-off research behind tools/nba_1h.py.
  python3 tools/research/nba_1h_share.py DIR    DIR holds nba.csv (nba-halves-hist:hist.csv), ng.csv (nba-flip-split:games.csv),
                                                 cbb.json.gz (cbb-halves-hist:an.json.gz)"""
import csv,json,gzip,statistics as st
import sys;D=sys.argv[1].rstrip('/')+'/'
L={(q['date'],q['a'],q['h']):q for q in csv.DictReader(open(D+'nba.csv')) if q['h1'] and q['fg']}
R=[]
for g in csv.DictReader(open(D+'ng.csv')):
    q=L.get((g['d'],g['a'],g['h']))
    if not q:continue
    h1=float(q['h1']);R.append(dict(d=g['d'],s=h1/float(q['fg']),l=h1,p=float(g['h1h'])+float(g['h1a']),o=float(q['h1_o'] or -110),u=float(q['h1_u'] or -110),fg=float(q['fg']),fp=sum(float(g[k]) for k in('h1h','h1a','h2ot'))))
sea=lambda d:int(d[:4])+(d[5:7]>='09')
def rec(X,side):
    w=l=p=0;r=k=0
    for x in X:
        o=x[side[0]];risk=100/o if o>0 else -o/100
        if x['p']==x['l']:p+=1;continue
        k+=risk
        if (x['p']>x['l'])==(side=='over'):w+=1;r+=1
        else:l+=1;r-=risk
    n=w+l
    return f"{w}-{l}-{p} {100*w/n:.1f}% ROI {100*r/k:+.1f}%" if n else '-'
print('matched',len(R),'line share',st.mean(x['s'] for x in R),'actual share',sum(x['p'] for x in R)/sum(x['fp'] for x in R))
for a,b in((0,.485),(.485,.49),(.49,.5),(.5,.51),(.51,.515),(.515,1)):
    X=[x for x in R if a<=x['s']<b];print(a,b,len(X),'U',rec(X,'under'),'| O',rec(X,'over'),'avg pts-line',round(st.mean(x['p']-x['l'] for x in X),2))
for nm,f in(('48%+',lambda x:x['s']>=.48),('top51+',lambda x:x['s']>=.51),('51.5+',lambda x:x['s']>=.515)):
    for y in(None,2025,2026,2027):print(nm,y or 'all',rec([x for x in R if f(x) and(not y or sea(x['d'])==y)],'under'))
A=json.load(gzip.open(D+'cbb.json.gz'));z=[];hp=fp=0
for r in A:
    if r['h1h'] is None or r['hp'] is None:continue
    hp+=r['h1h']+r['h1a'];fp+=r['hp']+r['ap']
    m=r['L'].get('69') or {};e=(m.get('event') or {}).get('u');h=(m.get('firsthalf') or {}).get('u')
    if e and h and e[0]>100:z.append(h[0]/e[0])
print('CBB actual',hp/fp,'FD line share',st.mean(z),'>=48%',sum(x>=.48 for x in z)/len(z))
print('---')
for c in(.512,.513,.514,.515,.516,.517,.518):print(c,rec([x for x in R if x['s']>=c],'under'))
print('share of games >=48%',sum(x['s']>=.48 for x in R)/len(R))
