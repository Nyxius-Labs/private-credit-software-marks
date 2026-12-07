"""Quantity test with a time-consistent classification: software = the filing's own industry header says 'software'.
Only BDCs whose headers carry industry names in every quarter. Run from the repo root: python3 code/k2_quantity.py > output/spreads_k2.log"""
import pathlib
import pandas as pd, numpy as np, statsmodels.formula.api as smf
ROOT=pathlib.Path(__file__).resolve().parent.parent
d=pd.read_csv(ROOT/'data/positions.csv.gz')
d=d[~d.ticker.isin(['HLEND','OCIC','ADS','ASIF','GCRED'])]  # non-traded BDCs added only for long_panel.py
d=d[d.period>='2025-03-31']  # most BDCs print industry headers every quarter only in this window
d['q']=pd.PeriodIndex(pd.to_datetime(d.period),freq='Q')
h=d.hdr1.str.lower()
d['sw_hdr']=h.str.contains('software')
cov=d.groupby(['ticker','q']).sw_hdr.mean().unstack()
keep=cov.index[(cov>0.05).all(axis=1)]
print('BDCs with industry headers every quarter:',list(keep))
d=d[d.ticker.isin(keep)&(d.lien=='first_lien')&d.usd_par].copy()
pair_first=d.groupby(['ticker','bkey']).q.min().rename('pair_first'); d=d.join(pair_first,on=['ticker','bkey'])
bfirst=d.groupby('ticker').q.min().rename('bdc_first'); d=d.join(bfirst,on='ticker')
# borrower-level software flag at the row's own filing (majority over its rows in that filing)
nb=d[(d.q==d.pair_first)&(d.q>d.bdc_first)].groupby(['ticker','q','bkey']).agg(sw=('sw_hdr','max'),par=('par','sum'),spread=('spread','mean')).reset_index()
t=nb.groupby(['q','sw']).agg(n=('bkey','size'),par_bn=('par',lambda x:x.sum()/1e9)).unstack()
t[('share_n','sw')]=t[('n',True)]/(t[('n',True)]+t[('n',False)])
t[('share_par','sw')]=t[('par_bn',True)]/(t[('par_bn',True)]+t[('par_bn',False)])
print('\nNew borrowers at a BDC (first-lien), software by own-filing header:'); print(t.round(3).to_string())
# by BDC
bt=nb.groupby(['ticker',nb.q>=pd.Period('2026Q1')]).sw.agg(['mean','size']).unstack(); bt.columns=['sw_share_pre','sw_share_post','n_pre','n_post']
print('\nBy BDC:'); print(bt.round(3).to_string())
nb['post']=(nb.q>=pd.Period('2026Q1')).astype(int); nb['swi']=nb.sw.astype(int)
m=smf.ols('swi ~ post + C(ticker)',data=nb).fit(cov_type='cluster',cov_kwds={'groups':pd.factorize(nb.ticker)[0]})
print(f"\nLPM: software share of new borrowers, post-2026Q1 change within BDC: {m.params['post']:.3f} (se {m.bse['post']:.3f}, BDC-clustered, {nb.ticker.nunique()} BDCs), n={int(m.nobs)}")
# stock of exposure: software share of first-lien par by quarter
s=d.groupby(['q','sw_hdr']).par.sum().unstack(); print('\nSoftware share of first-lien par (stock):'); print((s[True]/s.sum(axis=1)).round(3).to_string())
# exits: borrower-BDC pairs present in q-1 but gone in q
pairs=d.groupby(['ticker','bkey','q']).agg(sw=('sw_hdr','max')).reset_index()
pres=set(zip(pairs.ticker,pairs.bkey,pairs.q))
qs=sorted(d.q.unique()); rows=[]
for q0,q1 in zip(qs[:-1],qs[1:]):
    p0=pairs[pairs.q==q0]
    gone=[(tk,b) for tk,b in zip(p0.ticker,p0.bkey) if (tk,b,q1) not in pres]
    g=p0.set_index(['ticker','bkey']).loc[gone]
    rows.append(dict(q=str(q1),exit_rate_sw=len(g[g.sw])/max(1,p0.sw.sum()),exit_rate_non=len(g[~g.sw])/max(1,(~p0.sw).sum())))
print('\nExit rates of BDC-borrower pairs:'); print(pd.DataFrame(rows).round(3).to_string())
# quarter by quarter after the shock (added in the 2026-12-07 audit): 2026Q1 lending was largely committed before the shock
for k in ['2026Q1','2026Q2','2026Q3']:
    nb['d'+k]=(nb.q==pd.Period(k)).astype(int)
rows=[]
for w in [None,'par']:
    f='swi ~ d2026Q1 + d2026Q2 + d2026Q3 + C(ticker)'
    mq=(smf.wls(f,data=nb,weights=nb.par) if w else smf.ols(f,data=nb)).fit(cov_type='cluster',cov_kwds={'groups':pd.factorize(nb.ticker)[0]})
    for k in ['2026Q1','2026Q2','2026Q3']:
        rows.append(dict(weights=w or 'count',quarter=k,b=mq.params['d'+k],se=mq.bse['d'+k],n=int(mq.nobs),bdcs=nb.ticker.nunique()))
qq=pd.DataFrame(rows)
qq.round(6).to_csv(ROOT/'output/k2_quantity_by_quarter.csv',index=False)
print('\nSoftware share of new borrowers, each 2026 quarter vs 2025Q2-Q4, within BDC (BDC-clustered; few clusters):'); print(qq.round(3).to_string(index=False))
nb.to_csv(ROOT/'output/spreads_new_borrowers.csv',index=False)
