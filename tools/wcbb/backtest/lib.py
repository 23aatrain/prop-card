import numpy as np,pandas as pd
def power(*o):
    P=1/np.column_stack(o).astype(float);lo=np.full(len(P),.5);hi=np.full(len(P),2.)
    for _ in range(45):
        m=(lo+hi)/2;s=(P**m[:,None]).sum(1);hi=np.where(s<1,m,hi);lo=np.where(s<1,lo,m)
    return P**((lo+hi)/2)[:,None]
def rep(p,by=None,lab=''):
    p=np.asarray(p,float);n=len(p)
    if n<2:return f'{lab} n={n}'
    return f'{lab:34s} n={n:6d} ROI={100*p.mean():+6.2f}% t={p.mean()/p.std(ddof=1)*n**.5:+.2f}'
