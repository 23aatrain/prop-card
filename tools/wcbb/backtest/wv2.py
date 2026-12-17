import json,gzip,numpy as np
from lib import rep
from wev import bets
O=json.load(open('wd/out.json'))['games'];L=json.load(open('wd/lines.json'));E={g['id']:g for g in json.load(gzip.open('wd/espn_games.json.gz','rt'))}
from collections import defaultdict
S=[];log=defaultdict(list);sea=None
for g in O:
    if g['season']!=sea:log.clear();sea=g['season']
    l=L.get(g['id']);h,a=E[g['id']]['home']['id'],E[g['id']]['away']['id']
    if l and l['tc'] and not g['nonD1']:
        r=lambda t,n:np.mean(log[t][-n:]) if log[t] else 0.
        sm=lambda x,y:None if g.get(x) is None or g.get(y) is None else g[x]+g[y]
        df=lambda x,y:None if g.get(x) is None or g.get(y) is None else g[x]-g[y]
        S.append(dict(id=g['id'],season=g['season'],day=g['day'],act=g['actual'],tc=l['tc'],to=l['to'],tot=g['p_tot'],dn=g['dn'],gp=min(g['gp_h'],g['gp_a']),
          f=[g['p_poss'],abs((g['cur_t_h'])-(g['cur_t_a'])),sm('tp_h','tp_a'),sm('otp_h','otp_a'),sm('tpr_h','tpr_a'),sm('ftr_h','ftr_a'),df('tp3_h','tp_h'),df('tp3_a','tp_a'),r(h,3)+r(a,3),r(h,5)+r(a,5),min(10,min(g.get('rest_h') or 7,g.get('rest_a') or 7)),g['dn'],float(g['neutral'])]))
        if g['ot']==0:log[h].append(g['actual']-l['tc']);log[a].append(g['actual']-l['tc'])
ok=[s for s in S if s['dn']>=30 and s['gp']>=8]
def fit(tr,te,at,full=True,lam=300):
    X=lambda Z:np.array([[z['tot']-z[at]]+([z[at]]+[np.nan if v is None else v for v in z['f']] if full else []) for z in Z],float)
    A,B=X(tr),X(te);md=np.nanmedian(A,0);A=np.where(np.isnan(A),md,A);B=np.where(np.isnan(B),md,B);mu,sd=A.mean(0),A.std(0)+1e-9;A=(A-mu)/sd;B=(B-mu)/sd
    y=np.array([z['act']-z[at] for z in tr]);b=np.linalg.solve(A.T@A+lam*np.eye(A.shape[1]),A.T@(y-y.mean()));return y.mean()+B@b,b
for at,seas in(('tc',(2024,2025,2026,2027)),('to',(2025,2026,2027))):
    for full in(False,True):
        R=[]
        for s in seas:
            tr=[z for z in ok if z['season']<s and z[at]];te=[z for z in ok if z['season']==s and z[at]]
            p,b=fit(tr,te,at,full);R+=[dict(z,p=q) for z,q in zip(te,p)]
            if full and s==2026:print('  coef gap',b[0].round(2))
        print('blind (train on earlier seasons only)',{'tc':'CLOSE','to':'OPEN'}[at],'v2' if full else 'gap only','MAE',np.mean([abs(z['act']-z[at]-z['p']) for z in R]).round(3),'line',np.mean([abs(z['act']-z[at]) for z in R]).round(3))
        bets(R,lambda z:z['p'],lambda z:z['act']-z[at],ths=(0,1,2,3),mv=(lambda z:z['tc']-z['to']) if at=='to' else None)
        for s in seas:bets([z for z in R if z['season']==s],lambda z:z['p'],lambda z:z['act']-z[at],ths=(1,2),lab=str(s))
# analyst
P=json.load(gzip.open('/home/claude/prop-card/wcbb-raw/an_picks.json.gz','rt'));A=json.load(open('wd/an.json'));an={v['an']:(k,v) for k,v in A.items()}
T=[p for p in P if p['name']=='Tyler Shoemaker'];print('\nShoemaker',len(T),T[0],min(p['day'] for p in T),max(p['day'] for p in T))
from collections import Counter
for t in('spread_home','spread_away','over','under','ml_home','ml_away'):
    q=[p for p in T if p['type']==t];print(t,Counter(p['result'] for p in q),'units',round(sum(p['units_net'] or 0 for p in q),1),'risk',round(sum(p['units'] or 0 for p in q),1),'avg odds',np.mean([p['odds'] or 0 for p in q]).round(0))
cv=[];res=[];late=0
for p in T:
    if p['game_id'] not in an or p['period'] not in(None,'event','game'):continue
    k,v=an[p['game_id']];g=E[k];m=g['home']['pts']-g['away']['pts'];m*=v['f'];t=g['home']['pts']+g['away']['pts']
    if p['created_at'] and p['created_at']>g['utc'].replace('Z',':00Z'):late+=1
    if p['type'].startswith('spread') and 's15' in v:
        sg=1 if p['type']=='spread_home' else -1;cl=-v['s15']*v['f']*sg;cv.append(p['value']-cl);r=m*sg+p['value'];rc=m*sg+cl
    elif p['type'] in('over','under') and 't15' in v:
        sg=1 if p['type']=='over' else -1;cv.append(sg*(v['t15']-p['value']));r=sg*(t-p['value']);rc=sg*(t-v['t15'])
    else:continue
    res.append((p['day'],r,rc,p['type']))
print('checked by me',len(res),'posted after tip',late,'CLV pts',np.mean(cv).round(2),'W-L at his number',sum(r>0 for _,r,_,_ in res),sum(r<0 for _,r,_,_ in res),'at close',sum(c>0 for _,_,c,_ in res),sum(c<0 for _,_,c,_ in res))
for a,b in(('2025-11','2026-07'),('2026-07','2027-07')):
    q=[x for x in res if a<=x[0]<b];print(a,'at his number',sum(x[1]>0 for x in q),sum(x[1]<0 for x in q),'at close',sum(x[2]>0 for x in q),sum(x[2]<0 for x in q))
