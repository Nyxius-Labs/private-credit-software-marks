"""Kill test: did BDCs charge software borrowers more on NEW first-lien loans after the early-2026 AI launches?
Uses data/positions.csv.gz and data/borrower_class.csv. Run from the repo root: python3 code/k1_new_loan_spreads.py > output/spreads_k1.log"""
import pathlib
import pandas as pd, numpy as np, statsmodels.formula.api as smf
ROOT=pathlib.Path(__file__).resolve().parent.parent
P=str(ROOT/'data')+'/'
d=pd.read_csv(P+'positions.csv.gz'); d=d[~d.ticker.isin(['HLEND','OCIC','ADS','ASIF','GCRED'])]; c=pd.read_csv(P+'borrower_class.csv')
d=d[(d.lien=='first_lien')&d.usd_par&d.spread.between(0.01,0.15)].copy()
d=d.merge(c[['bkey','software','targeted','placebo_sector']],on='bkey',how='left')
d['software']=d.software.fillna(False).astype(bool)
d['q']=pd.PeriodIndex(pd.to_datetime(d.period),freq='Q')
qs=sorted(d.q.unique())
# position key: BDC x identifier (identifier carries maturity/tranche text)
d['pkey']=d.ticker+'|'+d.identifier
first=d.groupby('pkey').q.min().rename('q_first')
d=d.join(first,on='pkey')
bdcq=d.groupby('ticker').q.min().rename('bdc_first')
d=d.join(bdcq,on='ticker')
d['new']=(d.q==d.q_first)&(d.q>d.bdc_first)
# also require new to the BDC-borrower pair (no prior loan of same borrower at that BDC) for "new relationship" subset
pair_first=d.groupby(['ticker','bkey']).q.min().rename('pair_first')
d=d.join(pair_first,on=['ticker','bkey'])
d['new_pair']=d.new&(d.q==d.pair_first)
d['cost_par']=d.cost/d.par
d['post']=d.q>=pd.Period('2026Q1')
out=[]
for sub,lab in [(d[d.new],'new tranche'),(d[d.new_pair],'new borrower at BDC'),(d[d.new&d.cost_par.between(0.95,1.0)],'new tranche, cost/par 0.95-1.0')]:
    g=sub.groupby(['q','software']).agg(n=('spread','size'),spread_bp=('spread',lambda x:1e4*x.mean()),med_bp=('spread',lambda x:1e4*x.median()),par_bn=('par',lambda x:x.sum()/1e9)).unstack()
    print('\n=== '+lab); print(g.round(1).to_string())
    s=sub.copy(); s['sp']=1e4*s.spread; s['bq']=s.ticker+s.q.astype(str); s['sw']=s.software.astype(int); s['pst']=s.post.astype(int)
    m=smf.ols('sp ~ sw + sw:pst + C(bq)',data=s).fit(cov_type='cluster',cov_kwds={'groups':pd.factorize(s.bkey)[0]})
    print(f"DiD software x post (BDC-quarter FE, cluster borrower): {m.params['sw:pst']:.1f} bp (se {m.bse['sw:pst']:.1f}); software pre gap {m.params['sw']:.1f} (se {m.bse['sw']:.1f}); n={int(m.nobs)}")
    # event-study by quarter
    for q in qs[1:]:
        s[f'sw_{q}']=((s.q==q)&s.software).astype(int)
    terms=' + '.join(f'sw_{q}' for q in qs[1:] if str(q)!='2025Q4' and s[f'sw_{q}'].sum()>0)
    m2=smf.ols(f'sp ~ sw + {terms} + C(bq)',data=s).fit(cov_type='cluster',cov_kwds={'groups':pd.factorize(s.bkey)[0]})
    print('event study (ref 2025Q4): '+'; '.join(f"{t[3:]}: {m2.params[t]:.1f} ({m2.bse[t]:.1f})" for t in terms.split(' + ')))
    out.append(dict(sample=lab,did=m.params['sw:pst'],se=m.bse['sw:pst'],n=int(m.nobs)))
pd.DataFrame(out).to_csv(ROOT/'output/spreads_k1_did.csv',index=False)
# repricing of existing positions: same pkey, spread change q-1 -> q
d=d.sort_values(['pkey','q']); d['dsp']=d.groupby('pkey').spread.diff()*1e4; d['qprev']=d.groupby('pkey').q.shift()
r=d[d.dsp.notna()&d.qprev.notna()]; r=r[(r.q-r.qprev).apply(lambda x:x.n)==1]
print('\n=== existing tranches: share with spread change != 0, and mean change (bp)')
print(r.groupby(['q','software']).agg(n=('dsp','size'),share_up=('dsp',lambda x:(x>0.5).mean()),share_down=('dsp',lambda x:(x<-0.5).mean()),mean_bp=('dsp','mean')).unstack().round(3).to_string())
