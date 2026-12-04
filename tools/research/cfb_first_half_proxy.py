import pandas as pd,numpy as np,glob
rows=[]
for y in range(2010,2026):
    s=pd.read_csv(f'sched_{y}.csv',low_memory=False);s=s[(s.completed==True)&(s.home_division=='fbs')&(s.away_division=='fbs')]
    l=pd.read_parquet(f'ls_{y}.parquet');l['value']=pd.to_numeric(l.value,errors='coerce');l['period']=pd.to_numeric(l.period,errors='coerce')
    h1=l[l.period<=2].groupby('game_id').value.sum();np_=l.groupby('game_id').period.max();cnt=l[l.period<=2].groupby('game_id').size()
    b=pd.read_parquet(f'bet_{y}.parquet');b=b.dropna(subset=['over_under']).drop_duplicates('game_id').set_index('game_id').over_under
    s=s.assign(h1=s.game_id.map(h1),n=s.game_id.map(cnt),tot=s.home_points+s.away_points,ou=s.game_id.map(b))
    rows.append(s[s.n==4])  # both teams, both quarters
D=pd.concat(rows);D=D[D.ou.notna()&(D.ou>20)]
cfp=D.notes.fillna('').str.contains('Playoff|CFP|National Championship|BCS National',case=False)
D['kind']=np.where(D.season_type=='regular',np.where(D.notes.fillna('').str.contains('Championship'),'conf title','regular'),np.where(cfp,'playoff/title','bowl'))
D['ratio']=D.h1/D.ou;D['fg_ratio']=D.tot/D.ou
R=D[D.kind=='regular']
r=R.ratio.median();print('games',D.kind.value_counts().to_dict(),'regular median 1H/total',round(r,4),'mean',round(R.ratio.mean(),4))
def ev(d,off=0.0,lab=''):
    line=np.round((d.ou*r+off)*2)/2; u=(d.h1<line).sum(); o=(d.h1>line).sum(); return f'{lab} unders {u}-{o} ({u/(u+o)*100:.1f}%)'
for k in ['regular','conf title','bowl','playoff/title']:
    d=D[D.kind==k]
    fu=(d.tot<d.ou).sum();fo=(d.tot>d.ou).sum()
    print(f'{k:13s} n{len(d):5d} 1H/total {d.ratio.mean():.3f} | 1H',ev(d),'|',ev(d,0.5,'line+0.5'),'|',ev(d,-0.5,'line-0.5'),f'| full-game unders {fu}-{fo} ({fu/(fu+fo)*100:.1f}%)')
B=D[D.kind=='bowl']
print('\nbowl 1H unders by season:')
for y,d in B.groupby('season'):
    line=np.round(d.ou*r*2)/2;u=(d.h1<line).sum();o=(d.h1>line).sum();print(y,f'{u}-{o}',end='; ')
print()
for lab,(lo,hi) in {'2010-2017':(2010,2017),'2018-2025':(2018,2025)}.items():
    print(lab,ev(B[(B.season>=lo)&(B.season<=hi)]))
# by total size, and by bowl timing (Dec vs Jan)
B=B.assign(mon=pd.to_datetime(B.start_date).dt.month)
for m,d in B.groupby('mon'):print('month',m,ev(d))
for lo,hi in [(0,50),(50,58),(58,99)]:print('total',lo,hi,ev(B[(B.ou>=lo)&(B.ou<hi)]))
D.to_pickle('D.pkl')
