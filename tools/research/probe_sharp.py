import json,gzip,urllib.request,collections,datetime,time,re
def get(u,t=60):
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=t) as r:
        b=r.read(); return gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
j=lambda u:json.loads(get(u))
AN='https://api.actionnetwork.com/web/v2/scoreboard'
I={'3':'Pinnacle','78':'Circa','1':'BetOnline','34':'Bookmaker','5':'CRIS','16':'Heritage','14':'Westgate','31':'South Point','18':'Stations','21':'Bovada','5205':'ProphetX','5204':'Novig','4727':'Kalshi','5203':'PolymarketUS','68':'DraftKings','69':'FanDuel','49':'Caesars','2988':'Fanatics','75':'BetMGM','30':'Open'}
now=datetime.datetime.now(datetime.timezone.utc); D=[(now+datetime.timedelta(hours=-5+24*k)).strftime('%Y%m%d') for k in range(0,3)]
shown=False
for lg,x in (('ncaab','&division=D1'),('nba',''),('nfl',''),('ncaaf','post')):
    for d in (D if lg in('ncaab','nba') else [None]):
        u=f"{AN}/{lg}?bookIds={','.join(I)}&periods=event"+(f'{x}&date={d}' if d else '')+('&season=2026&week=1&seasonType=post' if lg=='ncaaf' else '')
        try: gs=j(u).get('games') or []
        except Exception as e: print('##',lg,d,'ERR',e); continue
        c=collections.Counter(); 
        for g in gs:
            for b,m in (g.get('markets') or {}).items():
                sp=(m.get('event') or {}).get('spread')
                if sp:
                    c[I.get(b,b)]+=1
                    if not shown: shown=True; print('outcome sample',json.dumps(sp[0])[:700])
        print('##AN',lg,d,'games',len(gs),c.most_common())
for n,u in (('unabated','https://content.unabated.com/markets/game-odds/b_gameodds.json'),):
    d=j(u); print('##',n,'keys',list(d)); ms=d.get('marketSources') or []
    nm={str(m['id']):m.get('name') for m in ms}; print('sources',len(ms),json.dumps(ms[0])[:400]); print([ (m['id'],m['name'],m.get('statusId')) for m in ms])
    for k,evs in (d.get('gameOddsEvents') or {}).items():
        c=collections.Counter(); last={}; t=None
        for e in evs:
            for sd,v in (e.get('gameOddsMarketSourcesLines') or {}).items():
                m=re.match(r'si(\d+):ms(\d+)',sd)
                if not m or m[1]!='0': continue
                L=(v or {}).get('bt2')
                if L:
                    c[nm.get(m[2],m[2])]+=1; t=t or L; last[nm.get(m[2],m[2])]=max(last.get(nm.get(m[2],m[2]),''),str(L.get('modifiedOn')))
        if c: print('##ev',k,len(evs),c.most_common(60)); print('   newest change',last)
        if t: print('   line sample',json.dumps(t)[:500])
    print('lastTimestamp',d.get('lastTimestamp'),now.isoformat())
