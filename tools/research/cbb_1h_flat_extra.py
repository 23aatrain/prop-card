"""CBB 1H Unders: what the flat 48% rule adds beyond the moving-cutoff Discord plays (Aidan, Dec 29 2026). One-off.
  python3 tools/research/cbb_1h_flat_extra.py an.json.gz thescore.json.gz"""
import sys,io,contextlib
with contextlib.redirect_stdout(io.StringIO()): exec(open('tools/research/cbb_1h_thescore.py').read())
al=[x for x in R if x['b'] in ('69','75','49','2988')]+X
def grp(f): 
    D={}
    for x in al:
        if f(x): D.setdefault(x['g'],[]).append(x)
    return D
okp=lambda x: ok(x,-130)
mvp=lambda x: x['ex']>=.012-1e-9 and okp(x); fl=lambda x: x['sh']>=.48-1e-9 and okp(x)
nf=lambda x: x['b']!='2988'
mvs={g for g in grp(lambda x:mvp(x) and nf(x))}; mva=set(grp(mvp))
line('flat all books',best([x for x in al if fl(x)]))
T={x['g'] for x in al if fl(x) and nf(x)}
F=best([x for x in al if fl(x) and x['g'] in T]); line('flat, nonFan trigger',F)
line('  also mv discord',[x for x in F if x['g'] in mvs]); E=[x for x in F if x['g'] not in mvs]; line('  NOT mv discord',E)
line('  not mv even at Fanatics',[x for x in F if x['g'] not in mva])
for a,b in ((0,7),(7,15),(15,99)): line(f'  extra, spread {a}-{b}',[x for x in E if a<=x['sp']<b])
line('flat Fanatics only',best([x for x in al if fl(x) and x['g'] not in T]))
line('  Fanatics only & not mv',[x for x in best([x for x in al if fl(x) and x['g'] not in T]) if x['g'] not in mva])
line('mv nonFan',best([x for x in al if mvp(x) and x['g'] in mvs]))
