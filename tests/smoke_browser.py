"""Optional full guided UI test with Playwright/Chromium."""
import sys,subprocess,time,urllib.request,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];port=18765
src=ROOT/'Input'/'studio-smoke-source.csv';dst=ROOT/'Input'/'studio-smoke-destination.csv'
src.write_text('ID,Quantity,Status\na,15,RUNNING\nb,25,RUNNING\nc,30,DONE\n');dst.write_text('ID,Quantity,Status\na,5,RUNNING\nb,10,RUNNING\nc,5,RUNNING\n')
proc=subprocess.Popen([sys.executable,str(ROOT/'backend'/'studio.py'),'--port',str(port),'--no-browser'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
 for _ in range(30):
  try:urllib.request.urlopen(f'http://127.0.0.1:{port}/api/bootstrap',timeout=1);break
  except Exception:time.sleep(.3)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}');page.wait_for_selector('.filebox');page.set_default_timeout(10000)
  def ready():page.wait_for_function("!document.body.classList.contains('busy')")
  def choose(button,text):
   button.click();page.locator('#choiceOptions label').filter(has_text=text).locator('input').check();page.click('#choiceApply');ready()
  page.locator('.filebox').nth(0).locator('select').first.select_option(str(src));ready();page.wait_for_function("document.querySelectorAll('.filebox')[0].textContent.includes('data rows')")
  page.locator('.filebox').nth(1).locator('select').first.select_option(str(dst));ready();page.wait_for_function("document.querySelectorAll('.filebox')[1].textContent.includes('data rows')")
  page.click('#guideNext');page.click('#suggest');page.locator('#choiceOptions label').filter(has_text='ID → ID').locator('input').check();page.click('#choiceApply')
  page.locator('#sourceFilters').get_by_role('button',name='+ Filter',exact=True).click();choose(page.locator('#sourceFilters .filterrow .choicebutton').first,'Status');page.locator('#sourceFilters').get_by_role('button',name='Choose distinct values…').click();page.wait_for_selector('#valueOptions label');ready();page.locator('#valueOptions label').filter(has_text='RUNNING').locator('input').check();page.click('#useValues')
  page.click('#guideNext');page.click('#addOperation');choose(page.locator('#operations .mapping .choicebutton').nth(0),'Quantity');choose(page.locator('#operations .mapping .choicebutton').nth(1),'Quantity');page.locator('#operations .opcard select').nth(0).select_option('max')
  page.get_by_text('Optional: select exact rows or cells',exact=True).click();page.locator('#scopeControls .scopebox').nth(1).get_by_role('button',name='Choose cells (all)',exact=True).click();ready();page.wait_for_selector('#scopeGrid input');page.locator('#scopeGrid tr').nth(1).locator('input').check();page.click('#scopeApply');page.click('#guideNext');page.click('#scan');ready();page.wait_for_selector('#previewContent .metric');assert 'Awaiting approval' in page.locator('#previewContent').inner_text();assert '15' in page.locator('#reviewTable').inner_text();assert ',5,' in dst.read_text()
  page.check('#confirm');page.click('#approve');ready();page.wait_for_function("document.querySelector('#receipt').textContent.includes('verified')");assert ',15.0,' in dst.read_text() or ',15,' in dst.read_text();assert ',10,' in dst.read_text();assert not errors,errors
  print('PASS: guided UI, checkbox mapping, value filter, physical cell restriction, preview, approval, verified save; no JS errors')
  browser.close()
finally:
 proc.terminate();proc.wait(timeout=10);src.unlink(missing_ok=True);dst.unlink(missing_ok=True)
