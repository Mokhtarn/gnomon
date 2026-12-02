"""Read only blind bundle plans; validate frozen scores. No model metadata is used here."""
import csv, json, re, sys
from pathlib import Path
DIMS={'goal':25,'conditions':40,'targets':15,'economy':10,'clarity':10}
cmd=sys.argv[1]
if cmd=='compact':
 bundle=Path(sys.argv[2]); wanted=set(sys.argv[3:])
 for folder in sorted(p for p in bundle.iterdir() if p.is_dir()):
  if wanted and folder.name[:2] not in wanted: continue
  text=(folder/'plans.md').read_text(encoding='utf-8-sig')
  print('\nREQUEST',folder.name, re.search(r"\*\*User's request:\*\* (.*)",text)[1])
  for label, section in re.findall(r'## Plan (P\d+)\n(.*?)(?=\n## Plan |\Z)',text,re.S):
   raw=re.search(r'```json\n(.*?)\n```',section,re.S)
   if not raw: print(label,section.strip()); continue
   p=json.loads(raw[1]); print(label,'KIND',p['kind'],p.get('recipe') or p.get('question') or p.get('title'),p.get('choices') or '')
   if p.get('params'): print('PARAMS',p['params'])
   if p.get('watch'): print('WATCH',p['watch'])
   for n,s in enumerate(p.get('steps',[]),1):
    t=s.get('target') or {}
    print(n,s['caption'],'| done',s['done_when'] or 'SCREENSHOT','| hold',s['hold'],'| needs',s.get('needs') or '-', '| target',json.dumps(t,ensure_ascii=False))
    if s.get('why'): print(' WHY',s['why'])
    if s.get('mistakes'): print(' MISTAKES',s['mistakes'])
   if p.get('mistakes'): print('GLOBAL MISTAKES',p['mistakes'])
   checks=re.search(r'Local checks: (.*)',section)
   if checks: print('CHECKS',checks[1])
elif cmd=='validate':
 bundle=Path(sys.argv[2]); scores=Path(sys.argv[3]); rows=list(csv.DictReader(scores.open(encoding='utf-8-sig')))
 expected={(r['request_id'],r['plan']) for r in csv.DictReader((bundle/'scores_template.csv').open(encoding='utf-8-sig'))}
 assert len(rows)==len(expected) and {(r['request_id'],r['plan']) for r in rows}==expected
 for r in rows:
  for k,cap in DIMS.items(): assert 0<=int(r[k])<=cap,(r,k)
  assert r['notes'] and r['bad_failure'] in ['0','1'],r
 print('Validated',len(rows),'complete blind scores; total',sum(sum(int(r[k]) for k in DIMS) for r in rows))
elif cmd=='record':
 scores=Path(sys.argv[2]); rows=list(csv.DictReader(scores.open(encoding='utf-8-sig')))
 for line in sys.stdin:
  if not line.strip(): continue
  left,notes=line.rstrip('\n').split('|',1)
  rid,plan,*values=left.split()
  matches=[r for r in rows if r['request_id'].startswith(rid+'_') and r['plan']==plan]
  assert len(matches)==1,(rid,plan)
  r=matches[0]; assert not r['goal'],('already scored',rid,plan)
  assert len(values)==6
  for k,v in zip([*DIMS,'bad_failure'],values): r[k]=v
  r['notes']=notes.strip()
 fields=['request_id','plan',*DIMS,'notes','bad_failure']
 with scores.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
 print('Recorded',sum(bool(r['goal']) for r in rows),'of',len(rows))
