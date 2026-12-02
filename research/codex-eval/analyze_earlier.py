import csv,json,os,statistics,collections
from pathlib import Path
O=Path('../research/codex-eval');scores=list(csv.DictReader((O/'scores_earlier.csv').open(encoding='utf-8')))
key=json.loads((Path(os.environ['LOCALAPPDATA'])/'Gnomon/blind_keys/20261201-194454.json').read_text(encoding='utf-8'))
joined=[]
for s in scores:
 info=key[s['request_id']][s['plan']];joined.append({**s,**info,'total_score':sum(int(s[d]) for d in ['goal','conditions','targets','economy','clarity'])})
with (O/'scores_earlier_unblinded.csv').open('w',newline='',encoding='utf-8') as f:
 fields=[k for k in joined[0] if k!='timings_ms']+['step1_ms','total_ms'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
 for r in joined:w.writerow({**{k:v for k,v in r.items() if k!='timings_ms'},'step1_ms':(r.get('timings_ms') or {}).get('step1',''),'total_ms':(r.get('timings_ms') or {}).get('total','')})
summary=[]
for model,run in sorted({(r['model'],r['run']) for r in joined}):
 rs=[r for r in joined if (r['model'],r['run'])==(model,run)];step=[r['timings_ms']['step1'] for r in rs if 'step1' in (r.get('timings_ms') or {})]
 s={'model':model,'run':run,'n':len(rs),'mean':statistics.mean(r['total_score'] for r in rs),'bad':sum(int(r['bad_failure']) for r in rs),'median_step1':statistics.median(step) if step else None,'n_step1':len(step),'median_total':statistics.median(r['timings_ms']['total'] for r in rs),'mean_cost':statistics.mean(r['cost'] for r in rs),'dimensions':{d:statistics.mean(int(r[d]) for r in rs) for d in ['goal','conditions','targets','economy','clarity']}}
 summary.append(s);print(json.dumps(s))
(O/'metrics_earlier.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print('PER REQUEST')
for rid in sorted({r['request_id'] for r in joined}):
 print(rid)
 for r in sorted([r for r in joined if r['request_id']==rid],key=lambda r:(r['model'],r['run'])):print(' ',r['model'],r['run'],r['plan'],r['total_score'],'BAD' if r['bad_failure']=='1' else '')
