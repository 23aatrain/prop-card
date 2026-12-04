import pandas as pd,numpy as np
rows=[]
for y in [2021,2022,2023,2024,2025]:
    s=pd.read_parquet(f'cs_{y}.parquet');s=s[(s.home_division=='fbs')&(s.away_division=='fbs')&(s.completed==True)]
    p=pd.read_parquet(f'pb_{y}.parquet')
    for c in ['passingYards','rushingYards','receivingYards','totalTackles','sacks','rushingAttempts']:p[c]=pd.to_numeric(p[c],errors='coerce')
    p['pa']=pd.to_numeric(p['completions/passingAttempts'].astype(str).str.split('/').str[1],errors='coerce')
    g=p.groupby(['game_id','team_id','athlete_id','athlete_name'],as_index=False).agg(pass_y=('passingYards','sum'),pa=('pa','sum'),rr=('rushingYards','sum'),rec=('receivingYards','sum'),tk=('totalTackles','sum'),sk=('sacks','sum'))
    g['rr']=g.rr+g.rec;g['dv']=g.tk+3*g.sk
    reg=s[s.season_type=='regular'];post=s[s.season_type=='postseason']
    gd=pd.concat([s[['game_id','start_date','home_id']].rename(columns={'home_id':'team_id'}),s[['game_id','start_date','away_id']].rename(columns={'away_id':'team_id'})])
    for r in post.itertuples():
        row=dict(y=y,game_id=r.game_id,home=r.home_team,away=r.away_team,m=r.home_points-r.away_points,notes=str(r.notes),cfp=bool(r.playoff_competition) if pd.notna(r.playoff_competition) else False,date=r.start_date)
        for side,tid in [('h',r.home_id),('a',r.away_id)]:
            tg=gd[(gd.team_id==tid)&(gd.start_date<r.start_date)].sort_values('start_date')
            rg=reg[((reg.home_id==tid)|(reg.away_id==tid))].game_id
            G=g[(g.team_id==tid)&g.game_id.isin(rg)]
            if not len(G) or not len(tg):continue
            last=tg.game_id.iloc[-1]
            n_games=G.game_id.nunique()
            P=G.groupby(['athlete_id','athlete_name']).agg(gp=('game_id','nunique'),pass_y=('pass_y','sum'),pa=('pa','sum'),rr=('rr','sum'),dv=('dv','sum')).reset_index()
            P=P[P.gp>=max(3,n_games*0.5)]
            tot_pa=G.pa.sum();tot_rr=G.rr.sum();tot_dv=G.dv.sum()
            inlast=set(g[(g.game_id==last)&(g.team_id==tid)].athlete_id);inbowl=set(g[(g.game_id==r.game_id)&(g.team_id==tid)].athlete_id)
            if not inbowl:continue
            gone=P[P.athlete_id.isin(inlast)&~P.athlete_id.isin(inbowl)]
            qb=P.sort_values('pa',ascending=False).head(1)
            qb_out=int(len(qb) and qb.pa.iloc[0]>=0.5*tot_pa and qb.athlete_id.iloc[0] in inlast and qb.athlete_id.iloc[0] not in inbowl)
            row.update({f'{side}_rr':gone.rr.sum()/max(tot_rr,1),f'{side}_dv':gone.dv.sum()/max(tot_dv,1),f'{side}_qb':qb_out,f'{side}_n':len(gone),f'{side}_names':', '.join(gone.sort_values('rr',ascending=False).athlete_name.head(4))})
        rows.append(row)
O=pd.DataFrame(rows)
# lines
L=[]
for y in [2021,2022,2023,2024,2025]:
    b=pd.read_parquet(f'bet_{y}.parquet')[['game_id','home_team_spread','over_under']];L.append(b)
    m=pd.read_parquet(f'ml_{y}.parquet')[['game_id','spread','spread_open']].rename(columns={'spread':'ml_spread'});L.append(m)
B=pd.concat([x for x in L if 'home_team_spread' in x]).dropna(subset=['home_team_spread']).drop_duplicates('game_id')
M=pd.concat([x for x in L if 'ml_spread' in x]).drop_duplicates('game_id')
O=O.merge(B,on='game_id',how='left').merge(M,on='game_id',how='left')
O.to_pickle('optout.pkl');print(O.shape, O.home_team_spread.notna().sum(),'with close');print(O.groupby('y').agg(n=('game_id','size'),line=('home_team_spread','count')))
print(O[['h_rr','a_rr','h_dv','a_dv','h_qb','a_qb','h_n','a_n']].describe().round(3))
