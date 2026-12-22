"""In-memory Chromium UI test for grouped mode and the compare tab (mocked API)."""
import re,shutil,json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
html=re.sub(r'<script\b[^>]*>.*?</script>','', (ROOT/'web/index.html').read_text(),flags=re.S);html=re.sub(r'<link\b[^>]*>','',html)
VERSION=re.search(r"const CLIENT_VERSION='([^']+)'",(ROOT/'web/app.js').read_text()).group(1)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.set_default_timeout(5000)
 p.set_content(html);p.add_style_tag(content=(ROOT/'web/style.css').read_text())
 p.add_script_tag(content=f'''
 window.requests=[];
 const fs=[{{path:'source.csv',name:'source.csv',size:200}},{{path:'dest.csv',name:'dest.csv',size:200}}];
 const headers=['Buyer','PO','Qty'].map((name,i)=>({{name,col:i+1,letter:'ABC'[i]}}));
 window.fetch=async(url,opt)=>{{let path=url.split('/api/')[1],d=opt.body?JSON.parse(opt.body):null,r;window.requests.push({{path,d}});
 if(path==='bootstrap')r={{version:'{VERSION}',token:'mock',files:fs,windows:false}};
 else if(path==='workflows')r=[{{name:'A5 Towel — Sum by key copy',config:{{pairs:[{{source:'source.csv',destination:'dest.csv',source_sheet:'WIP-2026',destination_sheet:'NOV',source_header:3,destination_header:2,mode:'grouped',matches:[{{source:1,destination:1}},{{source:2,destination:2}}],operations:[{{source:3,destination:3,op:'replace',aggregate:'sum',blank:'keep'}}],duplicate_guard:[],append_fields:[],source_filter:{{logic:'AND',rules:[]}},destination_filter:{{logic:'AND',rules:[]}}}}],outputs:['original'],calendar:{{days:[0,1,2,3,4,5],holidays:[]}}}}}}];
 else if(path==='discover')r=d.path==='source.csv'?[{{name:'WIP-2026',header:3,columns:3}}]:[{{name:'NOV',header:2,columns:3}}];
 else if(path==='sheet')r={{headers,rows:3,sample:[],reader:'CSV'}};
 else if(path==='latest')r={{path:d.pattern.startsWith('WIP')?'source.csv':'dest.csv'}};
 else if(path==='compare')r={{run_date:'2026-12-21',read_only:true,pairs:[{{source:'source.csv',destination:'dest.csv',source_sheet:'WIP-2026',destination_sheet:'NOV',mode:'row',summary:{{old:{{updates:1,matched:1,exceptions:1}},new:{{updates:2,matched:2,exceptions:0}},diff:{{same:0,only_old:0,only_new:1,value_differs:1}}}},diff:[{{cell:'C2',field:'Qty',status:'only_new',destination:'1',old_plan:null,new_plan:30,old_source_row:null,new_source_rows:[2,3],aggregate:'sum'}},{{cell:'C3',field:'Qty',status:'value_differs',destination:'2',old_plan:'7',new_plan:7,old_source_row:4,new_source_rows:[4],aggregate:'sum'}}],diff_total:2}}]}};
 else throw Error('Unexpected mocked request '+path);
 return {{ok:true,headers:{{get:()=>'{VERSION}'}},json:async()=>r}};}};
 ''');p.add_script_tag(content=(ROOT/'web/eta.js').read_text());p.add_script_tag(content=(ROOT/'web/app.js').read_text());p.wait_for_selector('.filebox')
 def ready():p.wait_for_function("!document.body.classList.contains('busy')")
 p.click('#loadA5');ready()
 assert p.locator('#copyMode').input_value()=='grouped'
 assert p.locator('#operations select').count()>=2
 agg=p.locator('#operations select').nth(1).input_value();assert agg=='sum',agg
 p.click('[data-tab="compare"]');p.click('#runCompare');ready();p.wait_for_selector('#compareResult .opcard')
 text=p.locator('#compareResult').inner_text();assert 'Old plan: 1 updates' in text and 'New plan: 2 updates' in text,text
 assert 'C2' in text and '30' in text
 req=p.evaluate("requests.find(x=>x.path==='compare').d.config");assert req['pairs'][0]['mode']=='grouped' and req['pairs'][0]['operations'][0]['aggregate']=='sum',req
 assert p.locator('#compareResult table tbody tr').count()==2
 assert not errors,errors
 print('PASS: A5 sum-by-key template loads in grouped mode, aggregate picker appears, compare tab renders summary and diff table, compare request carries mode/aggregate (mocked Chromium API)')
 b.close()
