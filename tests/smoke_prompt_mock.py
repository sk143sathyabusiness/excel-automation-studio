"""In-memory Chromium UI test using mocked API responses (no browser navigation/network)."""
import re,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
html=re.sub(r'<script\b[^>]*>.*?</script>','', (ROOT/'web/index.html').read_text(),flags=re.S);html=re.sub(r'<link\b[^>]*>','',html)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.set_default_timeout(5000)
 p.set_content(html);p.add_style_tag(content=(ROOT/'web/style.css').read_text())
 p.add_script_tag(content=r'''
 window.requests=[];
 const fs=[{path:'source.csv',name:'source.csv',size:200},{path:'dest.csv',name:'dest.csv',size:200}];
 const headers=['ID','Quantity','Status'].map((name,i)=>({name,col:i+1,letter:'ABC'[i]}));
 window.fetch=async(url,opt)=>{let path=url.split('/api/')[1],d=opt.body?JSON.parse(opt.body):null,r;window.requests.push({path,d});
 if(path==='bootstrap')r={version:'2.8.0',token:'mock',files:fs,windows:false};
 else if(path==='discover')r=d.path==='source.csv'?[{name:'Cutting',header:2,columns:3},{name:'Sewing ',header:3,columns:3},{name:'Archive',header:1,columns:3,hidden:true}]:[{name:'Meeting',header:2,columns:3},{name:'Packing',header:1,columns:3}];
 else if(path==='sheet')r={headers,rows:3,sample:[],reader:'CSV'};
 else if(path==='grid-page')r={offset:0,total:3,unfiltered:3,rows:[{row:2,values:['A','15','RUNNING'],formulas:[]},{row:3,values:['B','25','DONE'],formulas:[]},{row:4,values:['C','35','RUNNING'],formulas:[]}]};
 else if(path==='grid-values')r={total:2,values:[{value:'RUNNING',count:2},{value:'DONE',count:1}]};
 else if(path==='values')r={total:2,values:[{value:'RUNNING',count:2},{value:'DONE',count:1}]};
 else if(path==='row-page')r={offset:0,total:3,rows:[{row:2,values:['5'],formulas:[]},{row:3,values:['10'],formulas:[]},{row:4,values:['5'],formulas:[2]}]};
 else if(path==='prompt-library')r=[];
 else if(path==='preview')r={id:'mock-run',run_date:'2026-12-11',outputs:d.config.outputs,pairs:[{sheet:'CSV',source:'source.csv',destination:'dest.csv',selected_date:'2026-12-10',summary:{updates:1},selection_options:{rows:[2],columns:[{col:2,name:'Quantity'}],appends:[]}}]};
 else if(path.startsWith('page?'))r={rows:[{cell:'B2',row:2,col:2,old:5,new:15}],total:1};
 else if(path==='revise')r={id:'revised-run',run_date:'2026-12-11',outputs:d.outputs,pairs:[{sheet:'Meeting',source:'source.csv',destination:'dest.csv',selected_date:'2026-12-10',summary:{updates:0},selection_options:{rows:[],columns:[],appends:[]}}]};
 else if(path==='approve')r={status:'verified',verified_cells:1,files_saved:['dest.csv']};
 else throw Error('Unexpected mocked request '+path);
 return {ok:true,headers:{get:()=> '2.8.0'},json:async()=>r};};
 ''');p.add_script_tag(content=(ROOT/'web/eta.js').read_text());p.add_script_tag(content=(ROOT/'web/app.js').read_text());p.add_script_tag(content=(ROOT/'web/excel-view.js').read_text());p.wait_for_selector('.filebox')
 def ready():p.wait_for_function("!document.body.classList.contains('busy')")
 def choose(button,text):
  button.click();p.locator('#choiceOptions label').filter(has_text=text).locator('input').check();p.click('#choiceApply');ready()
 for i,f in enumerate(['source.csv','dest.csv']):
  p.locator('.filebox').nth(i).locator('select').first.select_option(f);ready()
 assert p.locator('.filebox').nth(0).locator('.sheet-picker input').count()==3
 assert p.locator('.filebox').nth(1).locator('.sheet-picker input').count()==2
 assert p.evaluate("requests.filter(x=>x.path==='sheet').length")==0
 p.click('#guideNext');assert 'Select and load both' in p.locator('#message').inner_text()
 def tick(i,name):
  p.locator('.filebox').nth(i).locator('.sheet-picker label').filter(has_text=name).locator('input').check();ready()
 tick(0,'Sewing');tick(1,'Meeting');p.add_script_tag(content=(ROOT/'web/prompt-parser.js').read_text());p.add_script_tag(content=(ROOT/'web/prompt-assistant.js').read_text());p.locator('#promptAssistant summary').first.click()
 p.add_script_tag(content=(ROOT/'web/review-selection.js').read_text());
 p.fill('#promptText','Match by ID\nDelete all sheets');p.click('#promptAnalyze');ready();assert 'Unsupported' in p.locator('#promptResult').inner_text();assert not p.evaluate("requests.some(x=>x.path==='preview')")
 p.fill('#promptText','Match by ID\nFilter destination Status = RUNNING\nKeep highest Amount -> Quantity\nOutput original, csv');p.click('#promptAnalyze');ready();assert 'Choose the intended source field' in p.locator('#promptResult').inner_text();p.locator('#promptResult .clarify-list label').filter(has_text='Quantity').locator('input').check();p.get_by_role('button',name='Use selected field & retry').click();ready();p.wait_for_selector('#previewContent .metric');conf=p.evaluate("requests.find(x=>x.path==='preview').d.config");assert conf['pairs'][0]['destination_filter']['rules'][0]['value']=='RUNNING';assert conf['pairs'][0]['operations'][0]['op']=='max';assert conf['outputs']==['original','csv'];assert p.evaluate('model.matches.length')==1;assert not p.evaluate("requests.some(x=>x.path==='approve')")
 p.locator('#reviewTable tbody input').uncheck();assert p.locator('#approve').is_disabled();p.click('#reviewApply');ready();assert p.evaluate("requests.find(x=>x.path==='revise').d.selection[0].exclude_cells[0]")=='B2';assert p.locator('#approve').is_disabled();assert not p.evaluate("requests.some(x=>x.path==='approve')");assert not errors,errors
 # Saved sheet-pair blocks and follow-up editing are exercised on the same mocked UI.
 p.evaluate("pairs.push({...structuredClone(pairs[0]),source_sheet:'Cutting',source_header:2,destination_sheet:'Packing',destination_header:1})")
 p.click('#openPromptPage');p.fill('#promptText','Pair 1:\nMatch by ID\nKeep highest Quantity -> Quantity\nOutput csv\nPair 2:\nMatch by ID\nCopy Quantity -> Quantity\nOutput csv');p.click('#promptAnalyze');ready();conf2=p.evaluate("requests.filter(x=>x.path==='preview').at(-1).d.config");assert len(conf2['pairs'])==2;assert conf2['pairs'][1]['source_sheet']=='Cutting';assert conf2['pairs'][1]['destination_sheet']=='Packing';assert conf2['pairs'][1]['operations'][0]['op']=='replace';assert conf2['outputs']==['csv'];assert not p.evaluate("requests.some(x=>x.path==='approve')");assert not errors,errors
 print('PASS: Chromium multi-pair basic-English block workflow (mock API)')
 print('PASS: Chromium basic-English prompt, ambiguity clarification, automatic actual-data preview request, manual sync, selective revision, no automatic approval (mock API)');b.close()
