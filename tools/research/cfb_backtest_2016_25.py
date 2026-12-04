import pandas as pd,numpy as np
H='/home/claude/cfb/h1'
SEL=["d_own","elo","d_ret","d_reto","d_retd","d_tal","d_blue","d_EPA_success_rate_o","d_EPA_success_rate_x","d_fei_off","d_fei_def","d_ptal","d_pshare","d_turnover_luck_o","d_turnover_margin_o","d_expected_turnover_margin_o"]
C1=SEL+['fpi']
F=pd.read_pickle('F.pkl');F['hf']=1-F.neu
M=pd.concat([pd.read_parquet(f'{H}/ml_{y}.parquet')[['game_id','spread','spread_open']] for y in range(2015,2026)]).drop_duplicates('game_id')
B=pd.concat([pd.read_parquet(f'{H}/bet_{y}.parquet')[['game_id','home_team_spread']] for y in range(2015,2026)]).dropna().drop_duplicates('game_id')
cl=dict(zip(M.game_id,-M.spread));cl.update(dict(zip(B.game_id,-B.home_team_spread)))
op=dict(zip(M.game_id,-M.spread_open))
C=pd.read_pickle('/home/claude/cfb/cfp/cfp.pkl');cl.update(dict(zip(C.game_id,C.close)))
F['close']=F.g.map(cl);F['open']=F.g.map(op)
F['ccg']=((F.post==0)&F.notes.str.contains('Championship',na=False)).astype(int)
cfp=F.notes.str.contains('Playoff|CFP',na=False)
ny6=F.notes.str.contains('Rose Bowl|Sugar Bowl|Orange Bowl|Cotton Bowl|Fiesta Bowl|Peach Bowl',na=False)
F['kind']=np.where(F.post==1,np.where(cfp,'CFP',np.where(ny6,'NY6','bowl')),np.where(F.ccg==1,'conf title','regular'))
out=[]
for y in range(2017,2027):
    tr=F[(F.y<y)&(F.wk>=5)&(F.n_min>=3)&(F.wk<=14)&(F.post==0)]
    x=tr[C1].astype(float);mu=x.mean();sd=x.std().replace(0,1)
    Z=np.c_[((x-mu)/sd).fillna(0).values,tr.hf.values]
    b=np.linalg.solve(Z.T@Z+np.diag([50]*len(C1)+[1e-6]),Z.T@tr.m.clip(-35,35).values)
    te=F[(F.y==y)&(F.wk>=5)&(F.n_min>=3)].copy()
    te['pred']=np.c_[((te[C1].astype(float)-mu)/sd).fillna(0).values,te.hf.values]@b
    out.append(te)
P=pd.concat(out);P['gap']=P.pred-P.close;P['ag']=P.gap.abs();P['res']=P.m-P.close
P['win']=np.where(P.res==0,np.nan,(np.sign(P.res)==np.sign(P.gap)).astype(float))
P.to_pickle('P2.pkl')
def rec(d):
    w=d.win.sum();n=d.win.notna().sum();return f"{int(w)}-{int(n-w)} ({w/n*100:.1f}%)" if n else '-'
R=P[(P.kind=='regular')&P.close.notna()]
print('lines by year:',R.groupby('y').size().to_dict())
for y,d in R.groupby('y'):print(y,'wk8+ A/B',rec(d[(d.ag>=5)&(d.wk>=8)]),'| wk5-7 A/B',rec(d[(d.ag>=5)&(d.wk<=7)]),'| MAE model',round((d.m-d.pred).abs().mean(),2),'close',round((d.m-d.close).abs().mean(),2))
print('ALL wk8+ A/B',rec(R[(R.ag>=5)&(R.wk>=8)]),' A only',rec(R[(R.ag>=7)&(R.wk>=8)]),' B only',rec(R[(R.ag>=5)&(R.ag<7)&(R.wk>=8)]),' C(3-5)',rec(R[(R.ag>=3)&(R.ag<5)&(R.wk>=8)]))
print('ALL wk5-7 A/B',rec(R[(R.ag>=5)&(R.wk<=7)]))
for k in ['conf title','NY6','CFP','bowl']:
    d=P[(P.kind==k)];dl=d[d.close.notna()]
    print(k,'games',len(d),'with line',len(dl),'MAE model',round((d.m-d.pred).abs().mean(),2),'| w/line model',round((dl.m-dl.pred).abs().mean(),2),'close',round((dl.m-dl.close).abs().mean(),2),'| gap3+',rec(dl[dl.ag>=3]))
