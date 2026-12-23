import sys; sys.path.insert(0,'tools')
from datetime import date,timedelta
import cbb_bet_alerts as c, json
inj=c.covers_page(); T={}
for i in range(45):
    d=(date(2026,11,20)+timedelta(days=i)).strftime('%Y%m%d')
    try:
        for g in c.get(c.AN_BOARD.format(d)).get('games') or []:
            for t in g.get('teams') or []: T[t['id']]=t
    except Exception as e: print('ERR',d,repr(e))
used={};ex=0
for t in T.values():
    k=c.inj_key(inj,t)
    if k==c.norm(t['full_name']): ex+=1
    elif k: print('RULE',t['full_name'],'=>',k)
    else: print('NONE',t['full_name'],'|',t.get('location'),'|',t.get('display_name'))
    if k: used.setdefault(k,[]).append(t['full_name'])
print('TOTAL',len(T),'exact',ex,'covers',len(inj)); print('DUP',[v for v in used.values() if len(v)>1]); print('UNUSED',sorted(set(inj)-set(used)))
