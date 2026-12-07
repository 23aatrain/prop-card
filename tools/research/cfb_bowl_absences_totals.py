# Dec 7 2026 (Aidan: "want to backtest it on totals?"): do bowl/CFP absences move totals? 2023-25 bowls with closing totals
# (cfbfastR betting) and box scores; absences = regulars who played the last game but not the bowl (hindsight proxy).
# Usage: python3 -I tools/research/cfb_bowl_absences_totals.py DATADIR  (DATADIR: cs_/pb_/bet_<year>.parquet from cfbfastR-cfb-data)
import pandas as pd, numpy as np, sys
D=sys.argv[1]
rows=[]
for y in [2021,2022,2023,2024,2025]:
    s=pd.read_parquet(f'{D}/cs_{y}.parquet');s=s[(s.home_division=='fbs')&(s.away_division=='fbs')&(s.completed==True)]
    p=pd.read_parquet(f'{D}/pb_{y}.parquet'); p=p[p.athlete_name.fillna('').str.strip().ne('Team')]
    for c in ['rushingYards','receivingYards','totalTackles','sacks']:p[c]=pd.to_numeric(p[c],errors='coerce')
    p['pa']=pd.to_numeric(p['completions/passingAttempts'].astype(str).str.split('/').str[1],errors='coerce')
    p['team_id']=pd.to_numeric(p.team_id); p['game_id']=pd.to_numeric(p.game_id)
    g=p.groupby(['game_id','team_id','athlete_id','athlete_name'],as_index=False).agg(pa=('pa','sum'),ru=('rushingYards','sum'),re=('receivingYards','sum'),tk=('totalTackles','sum'),sk=('sacks','sum'))
    g['rr']=g.ru.fillna(0)+g.re.fillna(0);g['dv']=g.tk.fillna(0)+3*g.sk.fillna(0)
    reg=s[s.season_type=='regular'];post=s[s.season_type=='postseason']
    b=pd.read_parquet(f'{D}/bet_{y}.parquet');b['game_id']=pd.to_numeric(b.game_id);b=b.dropna(subset=['over_under']).drop_duplicates('game_id').set_index('game_id')
    # season scoring for a stats baseline
    def ppg(tid):
        h=reg[reg.home_id==tid];a=reg[reg.away_id==tid]
        f=pd.concat([h.home_points,a.away_points]);ag=pd.concat([h.away_points,a.home_points]);return f.mean(),ag.mean()
    for r in post.itertuples():
        if r.game_id not in b.index: continue
        row=dict(y=y,game_id=r.game_id,home=r.home_team,away=r.away_team,tot=r.home_points+r.away_points,close=float(b.loc[r.game_id,'over_under']),cfp=bool(r.playoff_competition) if pd.notna(r.playoff_competition) else False,notes=str(r.notes))
        ok=True
        for side,tid in [('h',r.home_id),('a',r.away_id)]:
            prior=s[((s.home_id==tid)|(s.away_id==tid))&(s.start_date<r.start_date)].sort_values('start_date')
            rg=reg[(reg.home_id==tid)|(reg.away_id==tid)].game_id
            G=g[(g.team_id==tid)&g.game_id.isin(rg)]
            inb=set(g[(g.game_id==r.game_id)&(g.team_id==tid)].athlete_id)
            if not len(G) or not len(prior) or not inb: ok=False;break
            last=prior.game_id.iloc[-1];n=G.game_id.nunique()
            P=G.groupby(['athlete_id','athlete_name']).agg(gp=('game_id','nunique'),pa=('pa','sum'),rr=('rr','sum'),dv=('dv','sum')).reset_index()
            P=P[P.gp>=max(3,n*0.5)]
            inlast=set(g[(g.game_id==last)&(g.team_id==tid)].athlete_id)
            gone=P[P.athlete_id.isin(inlast)&~P.athlete_id.isin(inb)]
            qb=P.sort_values('pa',ascending=False).head(1)
            qbo=int(len(qb)>0 and qb.pa.iloc[0]>=0.5*G.pa.sum() and qb.athlete_id.iloc[0] in inlast and qb.athlete_id.iloc[0] not in inb)
            f,ag=ppg(tid)
            row.update({f'{side}_rr':gone.rr.sum()/max(G.rr.sum(),1),f'{side}_dv':gone.dv.sum()/max(G.dv.sum(),1),f'{side}_qb':qbo,f'{side}_for':f,f'{side}_ag':ag})
        if ok: rows.append(row)
O=pd.DataFrame(rows)
O['exp']=(O.h_for+O.a_ag)/2+(O.a_for+O.h_ag)/2
O['off']=O.h_rr+O.a_rr; O['dfn']=O.h_dv+O.a_dv; O['qb']=O.h_qb+O.a_qb
O['est']=7.0*O.off+5.2*O.dfn+3.8*O.qb   # spread-scale points, both teams combined
O.to_pickle(f'{D}/tot.pkl')
print(len(O),'bowl/CFP games with closing totals and box scores; by season', O.groupby('y').size().to_dict())
import numpy.linalg as la
def ols(y,X,names):
    X=np.c_[np.ones(len(X)),X];b=la.lstsq(X,y,rcond=None)[0];r=y-X@b;s2=r@r/(len(y)-X.shape[1]);se=np.sqrt(np.diag(s2*la.inv(X.T@X)))
    for n_,bb,ss in zip(['const']+names,b,se):print(f'   {n_:10s} {bb:7.2f}  (se {ss:.2f}, t {bb/ss:5.2f})')
print('\n1) RAW EFFECT: actual total vs season-scoring expectation (what a model without opt-out info would see)')
print('   regular-season fit check: mean(actual-exp) =',round((O.tot-O.exp).mean(),2))
ols((O.tot-O.exp).values,O[['off','dfn','qb']].values,['off_share','def_share','qb_out'])
print('\n2) MARKET: actual total minus CLOSING total')
ols((O.tot-O.close).values,O[['off','dfn','qb']].values,['off_share','def_share','qb_out'])
print('\n3) Does the closing total already reflect absences? close minus season expectation')
ols((O.close-O.exp).values,O[['off','dfn','qb']].values,['off_share','def_share','qb_out'])
# betting tests at the close
def rec(mask,side):
    d=O[mask];r=np.sign(d.tot-d.close)*(1 if side=='over' else -1);w=(r>0).sum();l=(r<0).sum();return f'{w}-{l}-{(r==0).sum()} ({w/max(w+l,1):.1%}), units {w/1.1-l:+.1f} at -110'
print('\n4) Unders at the close by combined offensive absence share:')
for lo,hi in [(0,.1),(.1,.25),(.25,.5),(.5,9)]:
    m=(O.off>=lo)&(O.off<hi);print(f'   off share {lo}-{hi}: n={m.sum():3d}  under {rec(m,"under")}')
for q in [0,1,2]: m=O.qb==q; print(f'   starting QBs out = {q}: n={m.sum():3d}  under {rec(m,"under")}')
print('   by season, off share >= .25:', {y:rec((O.off>=.25)&(O.y==y),'under') for y in sorted(O.y.unique())})
