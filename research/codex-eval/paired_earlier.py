import csv,statistics,json
from pathlib import Path
O=Path('../research/codex-eval');rs=list(csv.DictReader((O/'scores_earlier_unblinded.csv').open(encoding='utf-8')))
def subset(model,run=None):return {r['request_id'][:2]:r for r in rs if r['model']==model and (run is None or r['run']==run)}
a=subset('opus_fast')
for model,run in [('opus',None),('sonnet_think',None),('sonnet','20261201-190241'),('sonnet','20261201-190907'),('haiku',None),('haiku_think',None)]:
 b=subset(model,run);ds=[int(a[k]['total_score'])-int(b[k]['total_score']) for k in a]
 print('FAST versus',model,run,'mean gap',statistics.mean(ds),'wins/losses/ties',sum(d>0 for d in ds),sum(d<0 for d in ds),sum(d==0 for d in ds))
for model,run in sorted({(r['model'],r['run']) for r in rs}):
 ss=[r for r in rs if (r['model'],r['run'])==(model,run)];print('ZERO TIMING',model,run,statistics.median(float(r['step1_ms'] or 0) for r in ss))
print('BAD FLAGS TOTAL',sum(int(r['bad_failure']) for r in rs))
