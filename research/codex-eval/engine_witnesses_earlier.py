from pathlib import Path
import engine_witnesses as w
from gnomon.engine.conditions import Condition,Context
w.B=Path('src/gnomon/lab/blind/20261201-194454')
out=[]
e,c,ch=w.setup('01','P1','excel_sales');ch(1,**{'selection.range':'B8'})
assert e.mode=='done';out.append('Earlier 01 P1: B8 selection alone completes task through future changed(selection.range), before AutoSum.')
assert not Condition('contains(mixer.slots, "Delay")')(Context({'mixer.slots':['Fruity Delay 3']+[None]*9}))
out.append('Earlier 05 P3/P5: contains(list, Delay) is exact membership, so Fruity Delay 3 never satisfies it.')
e,c,ch=w.setup('11','P6','word_report');ch(1,**{'selection.start':10,'selection.end':10})
assert e.pos==0;out.append('Earlier 11 P6: clicking title leaves tab.selected None; positioning predicate cannot finish to show Home step.')
e,c,ch=w.setup('12','P5','word_report');ch(1,**{'selection.start':22,'selection.end':22});ch(2,**{'selection.start':23,'selection.end':23,'document.paragraphs':7,'document.length':381});ch(4,**{'tab.selected':'Insert'});c.t=4.5;e.tick(c.t)
assert e.pos==0;out.append('Earlier 12 P5: required Enter invalidates held cursor 22; subsequent Insert action regresses to positioning.')
e,c,ch=w.setup('12','P1','word_report');ch(1,**{'selection.start':22,'selection.end':22});ch(2,**{'tab.selected':'Insert'});ch(3,**{'menu.open':True});ch(4,**{'menu.open':False});c.t=4.5;e.tick(c.t)
assert e.pos==2;out.append('Earlier 12 P1: replacing Table popup with Insert Table dialog clears menu.open and regresses to Table-menu step before insertion.')
Path('../research/codex-eval/engine_witnesses_earlier.txt').write_text('\n'.join(out)+'\n',encoding='utf-8');print('\n'.join(out))
