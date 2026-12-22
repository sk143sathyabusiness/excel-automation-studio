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
 else if(path==='preview')r={id:'mock-run',run_date:'2026-12-11',outputs:d.config.outputs,pairs:[{sheet:'CSV',source:'source.csv',destination:'dest.csv',selected_date:'2026-12-10',summary:{updates:1}}]};
 else if(path.startsWith('page?'))r={rows:[{cell:'B2',old:5,new:15}],total:1};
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
 def map_pair():
  p.click('#guideNext');ready();p.click('#suggest');p.locator('#choiceOptions label').filter(has_text='ID → ID').locator('input').check();p.click('#choiceApply');p.click('#guideNext');p.click('#addOperation');choose(p.locator('#operations .mapping .choicebutton').nth(0),'Quantity');choose(p.locator('#operations .mapping .choicebutton').nth(1),'Quantity');p.click('#guideNext')
 tick(0,'Sewing');tick(1,'Meeting');assert p.evaluate("requests.filter(x=>x.path==='sheet').map(x=>[x.d.sheet,x.d.header])")==[['Sewing ',3],['Meeting',2]]
 map_pair();p.get_by_role('button',name='Save & choose another sheet pair',exact=True).click();ready()
 assert p.locator('.sheet-picker input:checked').count()==0
 tick(0,'Cutting');tick(1,'Packing');map_pair();p.click('#scan');ready();p.wait_for_selector('#previewContent .metric')
 conf=p.evaluate("requests.find(x=>x.path==='preview').d.config");pairs=conf['pairs'];assert len(pairs)==2,pairs
 assert [(x['source_sheet'],x['destination_sheet'],x['source_header'],x['destination_header']) for x in pairs]==[('Sewing ','Meeting',3,2),('Cutting','Packing',2,1)]
 assert not errors,errors
 print('PASS: explicit checkbox selection, no automatic multi-sheet selection, exact sheet names/header rows, hidden sheet listing, and two separate sheet pairs in one approval payload (mocked Chromium API)')
 b.close()
