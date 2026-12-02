import json,re
from pathlib import Path
from gnomon.brain.context import Context
from gnomon.brain.checks import check
from gnomon.engine.engine import Engine
from gnomon.core.types import Change
B=Path('src/gnomon/lab/blind/20261201-200923')
class Stage:
 def show(self,v):pass
class Clock:
 t=0
 def __call__(self):return self.t
def setup(rid,label,context):
 folder=next(B.glob(rid+'_*')); txt=(folder/'plans.md').read_text(encoding='utf-8')
 section=re.search(r'## Plan '+label+r'\n(.*?)(?=\n## Plan |\Z)',txt,re.S)[1]
 plan=json.loads(re.search(r'```json\n(.*?)\n```',section,re.S)[1]);ctx=Context.load(Path('src/gnomon/lab/contexts')/context)
 checked=check(plan,ctx); assert not checked.errors
 clock=Clock();e=Engine(Stage(),clock=clock);e.state.update(ctx.facts);e.on_start(checked.recipe)
 def change(t,**facts):clock.t=t;e.on_change(Change(t=t,changed=facts,source='synthetic witness'))
 return e,clock,change
out=[]
e,c,ch=setup('01','P3','excel_sales');ch(1,**{'selection.range':'B2:B7'})
assert e.mode=='done';out.append('01 P3: completes immediately on selecting B2:B7 while menu.open remains False; no format action occurred.')
e,c,ch=setup('02','P1','excel_sales');ch(1,**{'selection.range':'A1:B7'});ch(2,**{'tab.selected':'Insert'});ch(3,**{'menu.open':True});ch(4,**{'menu.open':False,'selection.range':None,'sheet.charts':1})
assert e.mode=='done';out.append('02 P1 control: chart insertion completes despite selection loss, using 400ms grace; no false hold penalty.')
e,c,ch=setup('03','P2','excel_sales');ch(1,**{'selection.range':'B8'});ch(2,**{'sheet.last_edit':'B8#1','selection.range':'B9'})
assert e.mode=='step' and e.pos==1;c.t=2.5;e.tick(c.t);assert e.pos==0
out.append('03 P2: correct first edit B8#1 cannot satisfy changed from None and returns to B8 selection after grace.')
e,c,ch=setup('03','P6','excel_sales');ch(1,**{'selection.range':'B8'});ch(2,**{'sheet.last_edit':'B8#1','selection.range':'B9'});c.t=2.5;e.tick(c.t)
assert e.mode=='step' and e.pos==0;out.append('03 P6: necessary screenshot step has not completed before held B8 selection regresses after Enter; assumes advertised screenshot verification takes >400ms.')
e,c,ch=setup('11','P3','word_report');ch(1,**{'selection.text':'Highlights','selection.start':154,'selection.end':164});ch(2,**{'tab.selected':'Home'});ch(3,**{'selection.style':'Heading 1','paragraph.styles':['Normal','Normal','Heading 1','Normal','Normal','Normal']});ch(4,**{'selection.text':'Next steps','selection.start':280,'selection.end':290,'selection.style':'Normal'});ch(6,**{'selection.style':'Heading 1','paragraph.styles':['Normal','Normal','Heading 1','Normal','Heading 1','Normal']});c.t=6.5;e.tick(c.t)
assert e.pos==0;out.append('11 P3: moving from styled Highlights to normal Next steps returns to Highlights selection after 400ms.')
e,c,ch=setup('11','P6','word_report');ch(1,**{'tab.selected':'Home'});ch(2,**{'selection.style':'Title','paragraph.styles':['Title','Normal','Normal','Normal','Normal','Normal']});ch(3,**{'selection.start':154,'selection.end':154,'selection.style':'Normal'})
assert e.pos==3;out.append('11 P6: cursor in actual Highlights (beyond offset 90) cannot satisfy its fabricated position range; position step remains current.')
e,c,ch=setup('12','P6','word_report');ch(1,**{'selection.start':10,'selection.end':10,'selection.text':''})
assert e.pos==0;out.append('12 P6: instructed single click inside title cannot complete a predicate requiring selected text or already-applied Title style.')
Path('../research/codex-eval/engine_witnesses.txt').write_text('\n'.join(out)+'\n',encoding='utf-8');print('\n'.join(out))

