import pandas as pd,numpy as np,sys,math,glob
D=sys.argv[1];X=f'{D}/x'
Y=list(range(2015,2027))
pq=lambda n:pd.read_parquet(f'{X}/{n}.parquet')
def sched(y):
    d=pd.read_csv(f'{D}/sched_{y}.csv',low_memory=False);d=d[d.completed==True].dropna(subset=['home_points','away_points'])
    d=d.copy();mw=d[d.season_type=='regular'].week.max();d['post']=(d.season_type!='regular').astype(int);d.loc[d.post==1,'week']=mw+1;d['m']=d.home_points-d.away_points
    d['date']=pd.to_datetime(d.start_date,utc=True);d['neu']=d.neutral_site.astype(bool)
    return d
def ridge(d,lam,prior,cont,maxw,cap=35,dec=.94,LO=.5):
    h=np.where(d.home_division=='fbs',d.home_id,-1);a=np.where(d.away_division=='fbs',d.away_id,-1)
    t=sorted(set(h)|set(a));ix={k:i for i,k in enumerate(t)};n=len(t);A=np.zeros((len(d),n+1))
    for r,(x,z,nn) in enumerate(zip(h,a,d.neu)):A[r,ix[x]]=1;A[r,ix[z]]=-1;A[r,n]=0 if nn else 1
    y=d.m.clip(-cap,cap).values;sw=dec**(maxw-d.week.values);p=np.zeros(n+1)
    for k,i in ix.items():p[i]=prior.get(k,-25 if k==-1 else -8)*(cont.get(k,1.) if prior else 0)
    L=np.eye(n+1)*lam;L[n,n]=1e-6
    b=np.linalg.solve((A.T*sw)@A+L,(A.T*sw)@y+L@p);return dict(zip(t,b[:n]-b[:n].mean()))
S={y:sched(y) for y in Y}
def contin(y):
    a=pd.read_csv(f'{D}/roster_{y-1}.csv',low_memory=False)[['athlete_id','team']];b=pd.read_csv(f'{D}/roster_{y}.csv',low_memory=False)[['athlete_id','team']]
    s=set(zip(a.athlete_id,a.team));b['k']=[x in s for x in zip(b.athlete_id,b.team)];return b.groupby('team').k.mean()
fin={};
for y in Y[:-1]:
    fin[y]=ridge(S[y],2.,{},{},20,dec=1.0)
rows=[]
# team-season static
st={}
for y in Y:
    tl=pq(f'cfb_team_talent_{y}');tl['team_id']=pd.to_numeric(tl.team_id);tl=tl.set_index('team_id')
    rp=pq(f'cfb_returning_production_{y}');rp['team_id']=pd.to_numeric(rp.team_id);rp=rp.set_index('team_id')
    po=pq(f'cfb_team_portal_{y}');po['team_id']=pd.to_numeric(po.team_id);po=po.drop_duplicates('team_id').set_index('team_id')
    st[y]=dict(tal=tl.talent_composite,blue=tl.blue_chip_ratio,ret=rp.overall_returning,reto=rp.off_returning,retd=rp.def_returning,ptal=po.net_transfer_talent,pshare=po.portal_share)
# coaches
C=[]
for y in range(2004,2027):
    f=f'{X}/coach_tendencies_{y}.parquet'
    if glob.glob(f):
        c=pd.read_parquet(f);c=c[c.role=='HC'][['season','pos_team_id','coach','games','plays','epa']];C.append(c)
C=pd.concat(C);C['season']=C.season.astype(int);C['pos_team_id']=pd.to_numeric(C.pos_team_id)
C=C.sort_values(['pos_team_id','season','games']).drop_duplicates(['pos_team_id','season'],keep='last')
print('coach rows',len(C),C.season.min(),C.season.max())
def coach(y):
    cur=C[C.season==y].set_index('pos_team_id');out={}
    for t,r in cur.iterrows():
        h=C[(C.pos_team_id==t)&(C.season<y)].sort_values('season',ascending=False);ten=1
        for _,q in h.iterrows():
            if q.coach==r.coach and q.season==y-ten:ten+=1
            else:break
        pv=C[(C.coach==r.coach)&(C.season<y)]
        # career: team final rating under coach, last 5 yrs, from own fin where available
        vals=[fin[int(q.season)].get(int(q.pos_team_id)) for _,q in pv.iterrows() if int(q.season) in fin]
        vals=[v for v in vals if v is not None]
        out[t]=dict(ten=ten,first=int(ten==1),exp=len(pv),cval=(sum(vals)/(len(vals)+2) if vals else 0.),cn=len(vals))
    return out
# rolling box
def box(y):
    t=pq(f'adv_team_{y}');s=pq(f'adv_situational_{y}');dr=pq(f'adv_drives_{y}');to=pq(f'adv_turnover_{y}');stm=pq(f'adv_st_team_{y}')
    k=['game_id','pos_team_id']
    for f in (t,s,dr,to,stm):
        f['game_id']=pd.to_numeric(f.game_id);f['pos_team_id']=pd.to_numeric(f.pos_team_id)
    m=t[k+['week','scrimmage_plays','EPA_per_play','EPA_explosive_rate','yards_per_play','EPA_special_teams','line_yards_per_carry','rushing_stuff_rate']].merge(s[k+['EPA_success_rate','EPA_success_early_down_rate','EPA_success_rate_third','EPA_success_rate_rz','EPA_success_late_down_rate']],on=k,how='left').merge(dr[k+['avg_field_position','yards_per_drive','drive_total_gained_yards_rate']],on=k,how='left').merge(to[k+['turnover_luck','expected_turnover_margin','turnover_margin','pass_breakups']],on=k,how='left').merge(stm[k+['fg_pct','punt_net_avg']],on=k,how='left')
    m=m.drop_duplicates(k)
    # opponent row join for defense
    o=m.drop(columns=['week']).copy();o=o.rename(columns={c:c+'_d' for c in o.columns if c not in('game_id',)});
    g=m.merge(o,on='game_id');g=g[g.pos_team_id!=g.pos_team_id_d]
    return g
NUM=['EPA_per_play','EPA_explosive_rate','yards_per_play','EPA_special_teams','line_yards_per_carry','rushing_stuff_rate','EPA_success_rate','EPA_success_early_down_rate','EPA_success_rate_third','EPA_success_rate_rz','EPA_success_late_down_rate','avg_field_position','yards_per_drive','drive_total_gained_yards_rate','turnover_luck','expected_turnover_margin','turnover_margin','pass_breakups','fg_pct','punt_net_avg']
def rate(y):
    g=box(y);r=pq(f'cfb_ratings_weekly_{y}');r['team_id']=pd.to_numeric(r.team_id);r['through_week']=pd.to_numeric(r.through_week)
    for c in ['adj_off_epa','adj_def_epa','adj_st_epa','adj_net','fei_off','fei_def','fei_net']:r[c]=pd.to_numeric(r[c])
    return g,r
TEAMLOC=None
try:
    tm=pq('cfb_teams_2026');print('teams cols',list(tm.columns)[:25])
except Exception as e:print(e)
out=[];team_rows=[]
for y in Y[1:]:
    cont=contin(y);s=S[y];q=cont[cont>.15].quantile(1/3);nm=dict(zip(s.home_team,s.home_id));nm.update(dict(zip(s.away_team,s.away_id)))
    cw={nm[k]:(.5 if v<q else 1.) for k,v in cont.items() if k in nm}
    g,r=rate(y);co=coach(y);stc=st[y]
    b=pq(f'betting_{y}');b['game_id']=pd.to_numeric(b.game_id);bl=b[b.game_spread_available==True].drop_duplicates('game_id').set_index('game_id').home_team_spread

    pi=pq(f'power_index_{y}');pi['game_id']=pd.to_numeric(pi.game_id);pi['team_id']=pd.to_numeric(pi.team_id)
    # rest
    ls={};
    wk_list=sorted(s.week.unique())
    for wk in wk_list+([max(wk_list)+1] if y==2026 else []):
        tr=s[s.week<wk]
        if len(tr)<40 and wk<4:pass
        rt=ridge(tr,2.,fin[y-1],cw,wk) if len(tr)>0 else {}
        gg=g[g.week<wk];
        agg=gg.groupby('pos_team_id')[NUM+[c+'_d' for c in NUM]].mean() if len(gg) else pd.DataFrame()
        cnt=gg.groupby('pos_team_id').size() if len(gg) else pd.Series(dtype=float)
        rr=r[r.through_week<wk].sort_values('through_week').groupby('team_id').tail(1).set_index('team_id')
        def feat(t):
            f={'own':rt.get(t,np.nan),'n':cnt.get(t,0)}
            for c in ['adj_off_epa','adj_def_epa','adj_st_epa','adj_net','fei_off','fei_def','fei_net']:f[c]=rr[c].get(t,np.nan) if len(rr) else np.nan
            for c in NUM:
                f[c+'_o']=agg[c].get(t,np.nan) if len(agg) else np.nan;f[c+'_x']=agg[c+'_d'].get(t,np.nan) if len(agg) else np.nan
            for k,v in stc.items():f[k]=v.get(t,np.nan)
            cc=co.get(t,{});f.update(ten=cc.get('ten',np.nan),first=cc.get('first',np.nan),exp=cc.get('exp',np.nan),cval=cc.get('cval',np.nan),prior=fin[y-1].get(t,np.nan))
            return f
        if y==2026 and wk==max(wk_list)+1:
            ids=sorted(set(s[s.home_division=='fbs'].home_id)|set(s[s.away_division=='fbs'].away_id))
            for t in ids:team_rows.append(dict(team_id=t,**feat(t)))
        for gm in s[s.week==wk].itertuples():
            if gm.home_division!='fbs' or gm.away_division!='fbs':continue
            fh,fa=feat(gm.home_id),feat(gm.away_id);row={'y':y,'wk':wk,'g':gm.game_id,'home':gm.home_team,'away':gm.away_team,'hid':gm.home_id,'aid':gm.away_id,'m':gm.m,'neu':int(gm.neu),'elo':(gm.home_pregame_elo-gm.away_pregame_elo)/25,'conf':int(bool(gm.conference_game)),'post':gm.post,'notes':str(gm.notes),'close':-bl.get(gm.game_id,np.nan) if gm.game_id in bl.index else np.nan,'date':gm.date}
            for k in fh:row['d_'+k]=fh[k]-fa[k] if (fh[k] is not None and fa[k] is not None) else np.nan
            row['ten_h']=fh['ten'];row['ten_a']=fa['ten'];row['first_h']=fh['first'];row['first_a']=fa['first'];row['n_min']=min(fh['n'],fa['n'])
            pp=pi[pi.game_id==gm.game_id].set_index('team_id').teampredptdiff
            row['fpi']=pd.to_numeric(pp.get(gm.home_id,np.nan),errors='coerce') if len(pp) else np.nan
            out.append(row)
    print(y,len(out),flush=True)
F=pd.DataFrame(out)
# rest days
L=[]
for y in Y[1:]:
    s=S[y];L.append(pd.concat([s[['season','date','home_id','game_id']].rename(columns={'home_id':'t'}),s[['season','date','away_id','game_id']].rename(columns={'away_id':'t'})]))
L=pd.concat(L).sort_values('date');L['rest']=L.groupby(['season','t']).date.diff().dt.days;rd=L.set_index(['game_id','t']).rest
F['rest_h']=[rd.get((g,t),np.nan) for g,t in zip(F.g,F.hid)];F['rest_a']=[rd.get((g,t),np.nan) for g,t in zip(F.g,F.aid)]
F.to_pickle(f'{D}/F.pkl');pd.DataFrame(team_rows).to_pickle(f'{D}/team26.pkl')
print(F.shape,F.groupby('y').agg(n=('g','size'),close=('close','count'),fpi=('fpi','count'),adj=('d_adj_net','count'),tal=('d_tal','count'),ret=('d_ret','count'),pt=('d_ptal','count'),coach=('d_ten','count')))
