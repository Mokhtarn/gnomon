import csv,json,re,statistics,collections
from pathlib import Path
O=Path('../research/codex-eval');B=Path('src/gnomon/lab/blind/20261201-200923');R=Path('src/gnomon/lab/compare_runs/20261201-200221/results.jsonl')
rows=[json.loads(x) for x in R.read_text(encoding='utf-8').splitlines() if x.strip()]
scores={(r['request_id'],r['plan']):r for r in csv.DictReader((O/'scores.csv').open(encoding='utf-8'))}
canon=lambda p:json.dumps(p,sort_keys=True,ensure_ascii=False)
lookup=collections.defaultdict(list)
for d in sorted(B.iterdir()):
 if not d.is_dir():continue
 txt=(d/'plans.md').read_text(encoding='utf-8');request=re.search(r"\*\*User's request:\*\* (.*)",txt)[1]
 for label,section in re.findall(r'## Plan (P\d+)\n(.*?)(?=\n## Plan |\Z)',txt,re.S):
  raw=re.search(r'```json\n(.*?)\n```',section,re.S);plan=json.loads(raw[1]) if raw else None
  lookup[(request,canon(plan))].append(scores[(d.name,label)])
joined=[]
for r in rows:
 matches=lookup[(r['request'],canon(r['plan']))];assert matches,(r['model'],r['request'])
 assert len({tuple(s[k] for k in ['goal','conditions','targets','economy','clarity','bad_failure']) for s in matches})==1
 s=matches.pop(0);j={**s,'model':r['model'],'context':r['context'],'request':r['request'],'total_score':sum(int(s[k]) for k in ['goal','conditions','targets','economy','clarity']),'step1_ms':r['timings_ms'].get('step1',''),'total_ms':r['timings_ms'].get('total',''),'cost':r['cost'],'kind':r['plan']['kind'],'errors':r['errors'],'served_by':r['served_by'],'fast_flag':r['timings_ms'].get('speed')};joined.append(j)
with (O/'scores_unblinded.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=joined[0].keys());w.writeheader();w.writerows(joined)
summary=[]
for m in ['haiku','haiku_think','sonnet','sonnet_think','opus','opus_fast']:
 rs=[r for r in joined if r['model']==m];step=[r['step1_ms'] for r in rs if r['step1_ms']!=''];cost=sum(r['cost'] for r in rs)
 s={'model':m,'n':len(rs),'mean_quality':statistics.mean(r['total_score'] for r in rs),'bad_failures':sum(int(r['bad_failure']) for r in rs),'median_step1_ms':statistics.median(step),'n_step1':len(step),'median_total_ms':statistics.median(r['total_ms'] for r in rs),'mean_cost':cost/len(rs),'median_cost':statistics.median(r['cost'] for r in rs),'total_cost':cost,'median_first_response_ms':statistics.median(r['step1_ms'] or r['total_ms'] for r in rs),'errors':sum(r['errors'] or 0 for r in rs),'kinds':dict(collections.Counter(r['kind'] for r in rs)),'served_by':dict(collections.Counter(r['served_by'] for r in rs)),'fast_flags':dict(collections.Counter(r['fast_flag'] for r in rs))}
 summary.append(s);print(json.dumps(s))
(O/'metrics_new.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print('TOTAL COST',sum(r['cost'] for r in rows))
print('BAD FAILURES')
for r in joined:
 if r['bad_failure']=='1':print(r['model'],r['request_id'][:2],r['plan'],r['total_score'],r['notes'])
print('QUESTION COMPLETION')
for r in joined:
 if r['kind']=='question':print(r['model'],r['total_ms'])
