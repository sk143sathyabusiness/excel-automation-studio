"""Read-only prompt-to-plan regression on the actual historical Atlas workbook pair."""
import sys,subprocess,json,hashlib
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'backend'))
import workbooks as W, engine as E
paths=[Path(x) for x in sys.argv[1:]];assert len(paths)==2
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=[sha(p) for p in paths]
cfg=json.loads((ROOT/'templates/atlas-ppc.json').read_text());p=cfg['pairs'][0];p['calendar']=cfg['calendar']
tables=[W.load(f,p[s+'_sheet'],p[s+'_header']) for f,s in zip(paths,['source','destination'])]
# Read the exact example string from the shipped frontend; JS parses it on the loaded headers.
js="""const fs=require('fs'),parser=require('./web/prompt-parser.js');let h=JSON.parse(fs.readFileSync(0,'utf8'));let script=fs.readFileSync('./web/prompt-assistant.js','utf8');let m=script.match(/const atlas='([^']*)';/);if(!m)throw Error('Atlas example missing');let prompt=m[1].replace(/\\\\n/g,'\\n');console.log(JSON.stringify(parser.parse(prompt,h)));"""
h={s:t['headers'] for s,t in zip(['source','destination'],tables)}
parsed=json.loads(subprocess.check_output(['node','-e',js],input=json.dumps(h).encode(),cwd=ROOT));p.update(parsed['plan']);r=E.plan(*tables,p,date(2026,12,9));expected={1222:605,2783:2750,2915:1250,3422:150,3693:1005,3708:125,3710:700,3718:650,3734:925,4020:300};assert r['summary']['source_rows']==23 and {c['row']:c['new'] for c in r['changes']}==expected and all(c['col']==87 for c in r['changes']),r['summary'];assert [sha(x) for x in paths]==before
print('PASS: actual workbook headers + shipped Atlas prompt -> 23 previous-workday source rows -> exact 10 expected CI updates; original file hashes unchanged.')
