import csv,json,hashlib,re,datetime
from pathlib import Path
O=Path('../research/codex-eval')
checks={}
for filename,hashfile,count in [('scores.csv','scores_frozen.sha256.txt',72),('scores_earlier.csv','scores_earlier_frozen.sha256.txt',84)]:
 p=O/filename; expected=re.search(r'\b[A-Fa-f0-9]{64}\b',(O/hashfile).read_text(encoding='utf-8-sig'))[0].lower();actual=hashlib.sha256(p.read_bytes()).hexdigest();assert actual==expected,filename
 rows=list(csv.DictReader(p.open(encoding='utf-8')));assert len(rows)==count and len({(r['request_id'],r['plan']) for r in rows})==count
 caps={'goal':25,'conditions':40,'targets':15,'economy':10,'clarity':10}
 for r in rows:
  assert all(0<=int(r[k])<=cap for k,cap in caps.items()) and r['notes']
 checks[filename]={'rows':len(rows),'bad_flags':sum(int(r['bad_failure']) for r in rows),'frozen_hash_matches':True,'sha256':actual}
frozen=(O/'report_part1_frozen.md').read_text(encoding='utf-8');report=(O/'report.md').read_text(encoding='utf-8');assert report.startswith(frozen)
expected=(O/'report_part1_frozen.sha256.txt').read_text().strip();assert hashlib.sha256(frozen.encode()).hexdigest()==expected
checks['report']={'part1_unchanged':True,'part2_present':'## Part 2' in report,'bytes':(O/'report.md').stat().st_size,'part1_normalized_lf_text_sha256':expected,'part1_file_bytes_sha256':hashlib.sha256((O/'report_part1_frozen.md').read_bytes()).hexdigest()}
original_hashes=(O/'frozen_hashes.txt').read_text(encoding='utf-8-sig')
for path in [O/'rubric.md',Path('src/gnomon/lab/requests_codex.yaml')]:
 digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest.upper() in original_hashes.upper();checks[path.name]={'frozen_hash_matches':True,'sha256':digest}
checks['api_comparison_runs_launched']=1;checks['new_api_recorded_cost']=sum(m['total_cost'] for m in json.loads((O/'metrics_new.json').read_text()))
(O/'verification.json').write_text(json.dumps(checks,indent=2),encoding='utf-8');print(json.dumps(checks,indent=2))
