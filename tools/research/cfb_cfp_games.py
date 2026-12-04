import pandas as pd,numpy as np
H='/home/claude/cfb/h1'
# manual closing lines (favorite, spread) for CFP games without data lines, from gambling911/SI lists
MAN={('Alabama','Ohio State',2014):('Alabama',7.5),('Oregon','Florida State',2014):('Oregon',7.5),('Oregon','Ohio State',2014):('Oregon',6),
('Alabama','Michigan State',2015):('Alabama',10),('Oklahoma','Clemson',2015):('Oklahoma',3.5),('Alabama','Clemson',2015):('Alabama',6),
('Alabama','Washington',2016):('Alabama',12.5),('Ohio State','Clemson',2016):('Ohio State',1),('Alabama','Clemson',2016):('Alabama',6.5),
('Georgia','Oklahoma',2017):('Georgia',2.5),('Alabama','Clemson',2017):('Alabama',3.5),('Alabama','Georgia',2017):('Alabama',3.5),
('Alabama','Oklahoma',2018):('Alabama',14.5),('Clemson','Notre Dame',2018):('Clemson',10.5),('Alabama','Clemson',2018):('Alabama',5),
('LSU','Oklahoma',2019):('LSU',12.5),('Clemson','Ohio State',2019):('Clemson',2),
('Alabama','Notre Dame',2020):('Alabama',19.5),('Clemson','Ohio State',2020):('Clemson',7),
('Alabama','Cincinnati',2021):('Alabama',13.5),('Georgia','Michigan',2021):('Georgia',7.5),
('Georgia','Ohio State',2022):('Georgia',6.5),('Michigan','TCU',2022):('Michigan',7.5)}
rows=[]
for y in range(2014,2026):
    s=pd.read_parquet(f'{H}/cs_{y}.parquet');s=s[(s.season_type=='postseason')&(s.playoff_competition.fillna(False).astype(bool)|s.notes.fillna('').str.contains('Playoff|CFP'))&(s.home_division=='fbs')]
    allg=pd.read_parquet(f'{H}/cs_{y}.parquet');allg=allg[allg.completed==True].copy();allg['dt']=pd.to_datetime(allg.start_date,format='ISO8601',utc=True)
    pi=pd.read_parquet(f'pi_{y}.parquet');pi['game_id']=pd.to_numeric(pi.game_id);pi['team_id']=pd.to_numeric(pi.team_id)
    rt=pd.read_parquet(f'rt_{y}.parquet').set_index('team_id');tl=pd.read_parquet(f'tl_{y}.parquet');tl['team_id']=pd.to_numeric(tl.team_id);tl=tl.set_index('team_id')
    ml=pd.read_parquet(f'{H}/ml_{y}.parquet').set_index('game_id') if y>=2015 else None
    bt=pd.read_parquet(f'{H}/bet_{y}.parquet').dropna(subset=['home_team_spread']).drop_duplicates('game_id').set_index('game_id')
    for r in s.itertuples():
        rsd=pd.Timestamp(r.start_date)
        d=dict(y=y,game_id=r.game_id,home=r.home_team,away=r.away_team,hid=r.home_id,aid=r.away_id,m=r.home_points-r.away_points,neu=bool(r.neutral_site),rnd=r.playoff_round_name if pd.notna(r.playoff_round_name) else r.notes,
               hseed=r.playoff_home_seed,aseed=r.playoff_away_seed,date=rsd)
        p=pi[(pi.game_id==r.game_id)&(pi.team_id==r.home_id)];d['fpi']=pd.to_numeric(p.teampredptdiff,errors='coerce').iloc[0] if len(p) else np.nan
        for side,t in [('h',r.home_id),('a',r.away_id)]:
            d[f'{side}_net']=rt.adj_net.get(t,np.nan);d[f'{side}_fei']=rt.fei_net.get(t,np.nan);d[f'{side}_tal']=tl.talent_composite.get(t,np.nan) if 'talent_composite' in tl else np.nan
            d[f'{side}_blue']=tl.blue_chip_ratio.get(t,np.nan) if 'blue_chip_ratio' in tl else np.nan
            prev=allg[((allg.home_id==t)|(allg.away_id==t))&(allg.dt<rsd)].sort_values('dt')
            d[f'{side}_rest']=(rsd-prev.dt.iloc[-1]).days if len(prev) else np.nan
            # played previous CFP game this postseason
            d[f'{side}_prevcfp']=int(len(prev) and prev.game_id.iloc[-1] in set(s.game_id))
        line=np.nan
        if r.game_id in bt.index: line=-bt.home_team_spread[r.game_id]
        elif ml is not None and r.game_id in ml.index and pd.notna(ml.spread[r.game_id]): line=-ml.spread[r.game_id]
        else:
            for (a,b,yy),(fav,sp) in MAN.items():
                if yy==y and {a,b}=={r.home_team,r.away_team}: line=sp if fav==r.home_team else -sp
        d['close']=line;rows.append(d)
C=pd.DataFrame(rows);C.to_pickle('cfp.pkl')
print(C.groupby('y').agg(n=('m','size'),line=('close','count'),fpi=('fpi','count'),))
print(C[['y','away','home','close','m','fpi','h_rest','a_rest']].head(12).to_string())
