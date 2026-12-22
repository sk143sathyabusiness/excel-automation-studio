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
 if(path==='bootstrap')r={version:'2.6.0',token:'mock',files:fs,windows:false};
 else if(path==='discover')r=[{name:'CSV',header:1,columns:3,rows:4}];
 else if(path==='sheet')r={headers,rows:3,sample:[],reader:'CSV'};
 else if(path==='grid-page')r={offset:0,total:3,unfiltered:3,rows:[{row:2,values:['A','15','RUNNING'],formulas:[]},{row:3,values:['B','25','DONE'],formulas:[]},{row:4,values:['C','35','RUNNING'],formulas:[]}]};
 else if(path==='grid-values')r={total:2,values:[{value:'RUNNING',count:2},{value:'DONE',count:1}]};
 else if(path==='values')r={total:2,values:[{value:'RUNNING',count:2},{value:'DONE',count:1}]};
 else if(path==='row-page')r={offset:0,total:3,rows:[{row:2,values:['5'],formulas:[]},{row:3,values:['10'],formulas:[]},{row:4,values:['5'],formulas:[2]}]};
 else if(path==='preview')r={id:'mock-run',run_date:'2026-12-11',outputs:d.config.outputs,pairs:[{sheet:'CSV',source:'source.csv',destination:'dest.csv',selected_date:'2026-12-10',summary:{updates:1}}]};
 else if(path.startsWith('page?'))r={rows:[{cell:'B2',old:5,new:15}],total:1};
 else if(path==='approve')r={status:'verified',verified_cells:1,files_saved:['dest.csv']};
 else throw Error('Unexpected mocked request '+path);
 return {ok:true,headers:{get:()=> '2.6.0'},json:async()=>r};};
 ''');p.add_script_tag(content=(ROOT/'web/eta.js').read_text());p.add_script_tag(content=(ROOT/'web/app.js').read_text());p.add_script_tag(content=(ROOT/'web/excel-view.js').read_text());p.wait_for_selector('.filebox')
 def ready():p.wait_for_function("!document.body.classList.contains('busy')")
 def choose(button,text):
  button.click();p.locator('#choiceOptions label').filter(has_text=text).locator('input').check();p.click('#choiceApply');ready()
 for i,f in enumerate(['source.csv','dest.csv']):
  p.locator('.filebox').nth(i).locator('select').first.select_option(f);ready();p.wait_for_function(f"document.querySelectorAll('.filebox')[{i}].textContent.includes('data rows')")
 p.click('#guideNext');ready();p.click('#suggest');p.locator('#choiceOptions label').filter(has_text='ID → ID').locator('input').check();p.click('#choiceApply')
 p.locator('#excelGrid').get_by_role('button',name='Status ▾',exact=True).click();ready();p.get_by_role('button',name='Sort Z → A / largest first').click();ready();assert p.evaluate("requests.filter(x=>x.path==='grid-page').at(-1).d.sort.direction")== 'desc';p.locator('#excelGrid').get_by_role('button',name='Status ▾ ↓',exact=True).click();ready();p.get_by_role('button',name='Deselect all values').click();p.locator('#gridValueOptions label').filter(has_text='RUNNING').locator('input').check();p.get_by_role('button',name='Apply checked values').click();ready();assert p.evaluate("requests.filter(x=>x.path==='grid-page').at(-1).d.filter.rules[0].value")==['RUNNING']
 p.click('#guideNext');p.click('#addOperation');choose(p.locator('#operations .mapping .choicebutton').nth(0),'Quantity');choose(p.locator('#operations .mapping .choicebutton').nth(1),'Quantity');p.locator('#operations .opcard select').nth(0).select_option('max')
 p.get_by_text('Optional: select exact rows or cells',exact=True).click();p.locator('#scopeControls .scopebox').nth(1).get_by_role('button',name='Choose cells (all)',exact=True).click();ready();assert p.locator('#scopeGrid tr').nth(3).locator('input').is_disabled();p.locator('#scopeGrid tr').nth(1).locator('input').check();p.click('#scopeApply');p.click('#guideNext');p.click('#scan');ready();p.wait_for_selector('#previewContent .metric')
 conf=p.evaluate("requests.find(x=>x.path==='preview').d.config");pair=conf['pairs'][0];assert pair['matches']==[{'source':1,'destination':1}],pair;assert pair['source_filter']['rules'][0]['value']==['RUNNING'];assert pair['destination_cells']==[[2,2]];assert pair['operations'][0]['op']=='max';assert p.locator('#approve').is_disabled();p.check('#confirm');p.click('#approve');ready();assert 'verified' in p.locator('#receipt').inner_text();assert not errors,errors
 print('PASS: Excel worksheet header sort and checklist filter + guided browser UI with mocked API; checklist mapping, filters, cell scope, formula disabled, review and approval payload; no JS errors')
 b.close()
