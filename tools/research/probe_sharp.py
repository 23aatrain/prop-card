import json,gzip,urllib.request,collections,datetime,re,statistics as S
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=90) as r:
        b=r.read(); return gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
d=json.loads(get('https://content.unabated.com/markets/game-odds/b_gameodds.json')); now=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
nm={str(m['id']):m['name'] for m in d['marketSources']}; tm=d.get('teams') or {}
P=lambda s:datetime.datetime.fromisoformat(s[:26]) if s else None
SH=['Circa','Bookmaker','BetOnline','SouthPoint','Sharp Book Price','Bet105','Prophet Exchange','Pinnacle - 3838','Matchbook','Bovada','SuperBook']; MY=['FanDuel','BetMGM','Caesars','Fanatics','Novig','Kalshi']
print('leagues',[(k,len(v)) for k,v in d['gameOddsEvents'].items() if ':pt1:pregame' in k])
for lg,n in (('lg4','CBB'),('lg3','NBA'),('lg2','CFB'),('lg1','NFL')):
    ev=d['gameOddsEvents'].get(lg+':pt1:pregame') or []; c=collections.Counter(); blur=collections.Counter(); age=collections.defaultdict(list); gap=collections.defaultdict(list); ex=[]; G=0
    for e in ev:
        try: st=P(e.get('eventStart'))
        except Exception: st=None
        if not st or not (now<st<now+datetime.timedelta(hours=36 if lg in('lg4','lg3') else 400)): continue
        G+=1; L={}
        for k,v in (e.get('gameOddsMarketSourcesLines') or {}).items():
            m=re.match(r'si(\d+):ms(\d+)',k)
            if not m or m[1]!='1' or not v or not v.get('bt2'): continue
            b=v['bt2']; s=nm.get(m[2],m[2]); c[s]+=1; blur[s]+=bool(b.get('isBlurred'))
            if b.get('points') is None or b.get('isBlurred'): continue
            L[s]=(b['points'],b.get('americanPrice'),P(b.get('modifiedOn'))); age[s].append((now-L[s][2]).total_seconds()/60)
        sh=[L[x][0] for x in SH[:5] if x in L]
        if len(sh)>=2:
            m=S.median(sh)
            for b in MY:
                if b in L: gap[b].append(abs(L[b][0]-m))
            if any(b in L and abs(L[b][0]-m)>=1 for b in MY[:5]): ex.append((e.get('eventName') or e.get('eventId'),str(st),{x:L[x][0] for x in SH[:5]+MY if x in L}))
    print('##',n,'events',len(ev),'upcoming',G); print('  coverage',[(x,c[x]) for x in SH+MY+['DraftKings','Bet365'] if c[x]],'blurred',{k:v for k,v in blur.items() if v})
    print('  median minutes since last change',{k:round(S.median(v)) for k,v in age.items() if k in SH+MY})
    print('  vs sharp middle: share 1+ pt away',{b:f'{sum(x>=1 for x in v)}/{len(v)}' for b,v in gap.items()}, 'half+',{b:f'{sum(x>=.5 for x in v)}/{len(v)}' for b,v in gap.items()})
    print('  examples',ex[:6])
