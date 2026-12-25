"""Bowl teams whose head coach was gone for the bowl, against the closing line (Dec 24 2026).
2023-25 one-sided games: 10-11 ATS, average 3.3 points worse than the line, sd 12.3; not significant, so coach news is a warning
and worth 0 points. 2021-22 have almost no closing lines in this data. Interims who took over midseason are left out.
Needs cfb_schedules_<y>.parquet and betting_<y>.parquet from sportsdataverse/cfbfastR-cfb-data in the current folder."""
import pandas as pd,re,os
# teams whose head coach (who coached the last game before the bowl) was gone for the bowl; Wikipedia season coaching-change tables
G={2021:['Oklahoma','LSU','Notre Dame','Fresno State','Louisiana','Nevada','Oregon'],
2022:['Cincinnati','Liberty','Coastal Carolina','North Texas','Louisville','Purdue','Mississippi State'],
2023:['Oregon State','Duke','James Madison','Tulane','Troy'],
2024:['North Carolina','West Virginia','Sam Houston','Ohio','UNLV','Jacksonville State','Washington State'],
2025:['North Texas','UConn','South Florida','Memphis','Coastal Carolina','Ole Miss','Washington State','Southern Miss','Toledo','Michigan','Missouri State','Utah','Ohio']}
R=[]
for y,T in G.items():
    s=pd.read_parquet(f'cfb_schedules_{y}.parquet');s=s[(s.season_type!='regular')&(s.completed==True)].sort_values('start_date')
    b=pd.read_parquet(f'betting_{y}.parquet').dropna(subset=['home_team_spread']);b['game_id']=pd.to_numeric(b.game_id);L=dict(zip(b.game_id,b.home_team_spread))
    ml={}
    if os.path.exists(f'ml_{y}.parquet'):
        m=pd.read_parquet(f'ml_{y}.parquet');m['game_id']=pd.to_numeric(m.game_id);ml=m.set_index('game_id')
    print(y,'bowls',len(s),'with close',s.game_id.astype(int).isin(L).sum())
    for t in T:
        g=s[(s.home_team.str.contains('^'+re.escape(t)+'$'))|(s.away_team.str.contains('^'+re.escape(t)+'$'))]
        if not len(g): print('  no bowl:',t);continue
        r=g.iloc[0];h=r.home_team==t;opp=r.away_team if h else r.home_team
        both=opp in T
        c=L.get(int(r.game_id));c=None if c is None else (c if h else -c)
        if c is None and len(ml) and int(r.game_id) in ml.index: v=ml.loc[int(r.game_id)];v=v.iloc[0] if isinstance(v,pd.DataFrame) else v;c=v.spread if h else -v.spread
        mg=(r.home_points-r.away_points)*(1 if h else -1)
        R.append(dict(y=y,team=t,opp=opp,close=c,margin=mg,both=both,vs=None if c is None else mg+c))
D=pd.DataFrame(R);print(D.to_string())
x=D[(~D.both)&D.vs.notna()]
print('one side only',len(x),'cover',(x.vs>0).sum(),(x.vs<0).sum(),'push',(x.vs==0).sum(),'avg vs line',round(x.vs.mean(),2),'sd',round(x.vs.std(),1),'median',x.vs.median(),'SU',(x.margin>0).sum(),(x.margin<0).sum())
print(x.groupby('y').vs.agg(['count',lambda v:(v>0).sum(),'mean']))
print('loss by 14+ vs line',(x.vs<=-14).sum(),'beat by 14+',(x.vs>=14).sum())
