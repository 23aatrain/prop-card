import json,urllib.request,collections,datetime
UA={'User-Agent':'Mozilla/5.0','Accept':'application/json'}
def get(u,t=30):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=t) as r: return r.read()
AN='https://api.actionnetwork.com/web'
def j(u): return json.loads(get(u))
names={}
for u in (AN+'/v1/books',AN+'/v2/books'):
    try:
        d=j(u); bs=d.get('books') if isinstance(d,dict) else d
        print(u,'books',len(bs)); print(json.dumps(bs[0])[:600])
        for b in bs: names[str(b.get('id'))]=(b.get('display_name') or b.get('name') or '')+(f" [{b.get('parent_name')}]" if b.get('parent_name') else '')
        for i,n in names.items():
            if any(k in n.lower() for k in ('pinn','circa','betonline','bookmaker','cris','bovada','heritage','prophet','sporttrade','westgate','south point','superbook','consensus','open','novig','kalshi','polymarket','wynn','station','mybookie','5dimes')): print('  ',i,n)
        break
    except Exception as e: print(u,'ERR',e)
day=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d'); tom=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=1)).strftime('%Y%m%d')
ids=list(names) or [str(i) for i in range(1,400)]
for lg,x in (('ncaab','&division=D1'),('nba',''),('nfl','')):
    cnt=collections.Counter(); ng=0
    for k in range(0,len(ids),40):
        for d in ((day,tom) if lg!='nfl' else (None,)):
            try: r=j(f"{AN}/v2/scoreboard/{lg}?bookIds={','.join(ids[k:k+40])}&periods=event{x}"+(f'&date={d}' if d else ''))
            except Exception as e: print(lg,k,'ERR',e); break
            gs=r.get('games') or []; ng=max(ng,len(gs))
            for g in gs:
                for b,m in (g.get('markets') or {}).items():
                    if ((m.get('event') or {}).get('spread')): cnt[b]+=1
    print('##',lg,'games',ng,[(b,names.get(b,'?'),c) for b,c in cnt.most_common(60)])
for n,u in (('bovada cbb','https://www.bovada.lv/services/sports/event/coupon/events/A/description/basketball/college-basketball?marketFilterId=def&preMatchOnly=true&lang=en'),
            ('unabated no key','https://content.unabated.com/markets/game-odds/b_gameodds.json'),
            ('sbr','https://www.sportsbookreview.com/betting-odds/ncaa-basketball/'),
            ('polymarket','https://gamma-api.polymarket.com/sports')):
    try: b=get(u); print('##',n,len(b),b[:250])
    except Exception as e: print('##',n,'ERR',e)
