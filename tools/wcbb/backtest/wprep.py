"""reshape to the men's model.py input"""
import json,gzip,os,sys
R='/home/claude/prop-card/wcbb-raw/';O='/home/claude/w/wd';os.makedirs(O,exist_ok=True)
G=json.load(gzip.open(R+'games.json.gz','rt'));B=json.load(gzip.open(R+'box.json.gz','rt'));bad=0
PR=['DraftKings','ESPN BET','Caesars Sportsbook','Caesars Sportsbook (New Jersey)','Caesars Sportsbook (Colorado)','Caesars Sportsbook (Tennessee)']
L={}
def sp(s,k,i):
    try:return s.get(k,'').split('-')[i]
    except:return None
for g in G:
    T=B[g['id']][0]
    for s in('home','away'):
        t=T.get(g[s]['id']) or {};f='fieldGoalsMade-fieldGoalsAttempted';h='threePointFieldGoalsMade-threePointFieldGoalsAttempted';q='freeThrowsMade-freeThrowsAttempted'
        g[s].update(fgm=sp(t,f,0),fga=sp(t,f,1),tpm=sp(t,h,0),tpa=sp(t,h,1),ftm=sp(t,q,0),fta=sp(t,q,1),x=dict(offensiveRebounds=t.get('offensiveRebounds'),totalTurnovers=t.get('totalTurnovers') or t.get('turnovers')))
    od=sorted([o for o in g['odds'] if o['b'] in PR],key=lambda o:PR.index(o['b']))
    g['periods']=(g.get('periods') or 4)-2   # model.py counts overtime as periods beyond 2
    o=next((o for o in od if o['so'] is not None and o['sc'] is not None),None) or (od[0] if od else None)
    if o:
        so,sc=o['so'],o['sc'] if o['sc'] is not None else o['sp'];L[g['id']]=dict(b=o['b'],so=so,sc=sc,to=o['to'],tc=o['tc'] if o['tc'] is not None else o['ou'],soh=o['soh'],soa=o['soa'],sch=o['sch'],sca=o['sca'],hf=o['hf'],mh=o['mh'],ma=o['ma'],moh=o['moh'],moa=o['moa'],n=len(od))
    g['odds']=None
for n,o in(('espn_games',G),('an_games',[]),('an_picks',[])):json.dump(o,gzip.open(f'{O}/{n}.json.gz','wt'))
json.dump(L,open(O+'/lines.json','w'));print(len(G),'lined',len(L),'flip check open/close opposite sign big',sum(1 for l in L.values() if l['so'] and l['sc'] and abs(l['so']+l['sc'])<3 and abs(l['so'])>4))
