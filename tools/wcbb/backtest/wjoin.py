import json,gzip,re,unicodedata,numpy as np
from collections import defaultdict
from datetime import date,timedelta
R='/home/claude/prop-card/wcbb-raw/'
def nm(s):
    s=unicodedata.normalize('NFKD',str(s or '').lower());s=''.join(c for c in s if not unicodedata.combining(c));return re.sub(r'[^a-z]','',s.replace('state','st').replace('saint','st'))
E={g['id']:g for g in json.load(gzip.open('wd/espn_games.json.gz','rt'))};O={g['id']:g for g in json.load(open('wd/out.json'))['games']};L=json.load(open('wd/lines.json'))
idx=defaultdict(list)
for g in E.values():idx[g['day'],int(g['home']['pts'] or 0),int(g['away']['pts'] or 0)].append((g,1));idx[g['day'],int(g['away']['pts'] or 0),int(g['home']['pts'] or 0)].append((g,-1))
A=json.load(gzip.open(R+'an_games.json.gz','rt'));an={};m=0;flip=0
for a in A:
    if a['hp'] is None or a['status']!='complete':continue
    d=date.fromisoformat(a['day']);c=[]
    for k in(0,-1,1):
        q=[(g,f) for g,f in idx.get(((d+timedelta(k)).isoformat(),int(a['hp']),int(a['ap'])),[]) if nm((g['home'] if f>0 else g['away'])['name'])[:4]==nm(a['home'])[:4] or nm((g['away'] if f>0 else g['home'])['name'])[:4]==nm(a['away'])[:4]]
        if q:c=q;break
    if len({g['id'] for g,f in c})!=1:continue
    g,f=c[0];m+=1;flip+=f<0;r=an.setdefault(g['id'],dict(an=a['id'],f=f))
    for bk,v in a['m'].items():
        s=v.get('spread') or {};t=v.get('total') or {}
        h=s.get('home' if f>0 else 'away');w=s.get('away' if f>0 else 'home')
        if h and h[0] is not None:r['s'+bk]=-h[0];r['so'+bk]=[h[1],w[1] if w else None]
        if t.get('over') and t['over'][0] is not None:r['t'+bk]=t['over'][0]
print('AN',len(A),'matched',m,'flipped',flip)
json.dump(an,open('wd/an.json','w'))
