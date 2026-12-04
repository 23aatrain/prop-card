import pandas as pd,numpy as np,io,re
A=pd.read_csv('an_post.psv',sep='|');A=A[A.season>=2024].copy()
S=pd.concat([pd.read_parquet(f'cs_{y}.parquet') for y in [2024,2025]]);S=S[S.season_type=='postseason']
S['d']=pd.to_datetime(S.start_date,utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
A['d']=pd.to_datetime(A.date)
def norm(x):return re.sub(r'[^a-z]','',str(x).lower().replace('state','st').replace('é','e'))
out=[]
for r in A.itertuples():
    best=None
    for s in S.itertuples():
        if abs((pd.Timestamp(s.d)-r.d).days)>1:continue
        h,a=norm(s.home_team),norm(s.away_team);H,AW=norm(r.home),norm(r.away)
        if (H.startswith(h) and AW.startswith(a)):best=(s,1);break
        if (H.startswith(a) and AW.startswith(h)):best=(s,-1);break
    if best is None:continue
    s,f=best
    out.append(dict(game_id=s.game_id,season=r.season,home=s.home_team,away=s.away_team,flip=f,cfp=bool(s.playoff_competition) if pd.notna(s.playoff_competition) else False,notes=s.notes,
        open_sp=r.open_sp*f if f==1 else -r.open_sp,close_sp=r.close_sp if f==1 else -r.close_sp,open_tot=r.open_tot,close_tot=r.close_tot,open_1h=r.open_1h_tot,close_1h=r.close_1h_tot,hp=s.home_points,ap=s.away_points))
J=pd.DataFrame(out)
L=pd.concat([pd.read_parquet(f'ls_{y}.parquet') for y in [2024,2025]]);L['value']=pd.to_numeric(L.value,errors='coerce');L['period']=pd.to_numeric(L.period,errors='coerce')
h1=L[L.period<=2].groupby('game_id').value.sum();J['h1']=J.game_id.map(h1);J['tot']=J.hp+J.ap
J.to_pickle('an_join.pkl');print(len(A),'AN games',len(J),'matched',J.h1.notna().sum(),'with 1H pts')
