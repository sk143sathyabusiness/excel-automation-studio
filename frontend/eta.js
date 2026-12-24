/* Loading ETA: measured per request, never represents actual completion percentage. */
(function(root){
  'use strict';
  const base={xlsx:{discover:[7680269,.16],sheet:[7680269,2.89]},xlsb:{discover:[6200977,.69],sheet:[6200977,8.79]}};
  const labels={bootstrap:'Connecting to the Studio server',files:'Refreshing workbook list',upload:'Uploading workbook',latest:'Finding latest workbook',discover:'Discovering worksheets',sheet:'Reading worksheet fields and rows',values:'Collecting selectable values','row-page':'Loading selectable rows and cells','grid-page':'Loading filtered worksheet','grid-values':'Loading column filter values',preview:'Filtering, matching and preparing preview',compare:'Comparing old and new plans',approve:'Saving approved changes and verifying',restore:'Restoring verified backup',page:'Loading preview rows',workflows:'Loading saved workflows',history:'Loading run history',schedules:'Loading schedules','save-workflow':'Saving workflow',schedule:'Saving schedule',cancel:'Cancelling preview'};
  function route(p){return p.split('?')[0]}
  function meta(p,path,size){const ext=(String(path||'').match(/\.([a-z0-9]+)$/i)||[])[1]?.toLowerCase()||'';return {op:route(p),ext:ext==='xlsm'||ext==='xltm'||ext==='xltx'?'xlsx':ext,size:Number(size)||0}}
  function key(m){return [m.op,m.ext, m.size?Math.floor(Math.log2(m.size)):0].join(':')}
  function estimate(m,history){const h=history[key(m)];if(Array.isArray(h)&&h.length){const a=h.filter(x=>Number.isFinite(x)&&x>0).sort((a,b)=>a-b);if(a.length)return {seconds:Math.max(.5,a[Math.floor(a.length/2)]),basis:'Recent loads on this computer'}}const b=base[m.ext]?.[m.op];if(b&&m.size>0)return {seconds:Math.max(.5,b[1]*Math.max(.25,m.size/b[0])),basis:'Initial estimate from benchmark; workbook complexity may vary'};return null}
  function record(m,history,seconds){if(!Number.isFinite(seconds)||seconds<=0)return history;const k=key(m),next={...history,[k]:[...(Array.isArray(history[k])?history[k]:[]),seconds].slice(-7)};return Object.fromEntries(Object.entries(next).slice(-100))}
  function remaining(est,elapsed){if(!est)return 'Estimating…';const left=est.seconds-elapsed;if(left<=0)return 'Taking longer than estimated — still waiting for server';return `About ${Math.max(1,Math.ceil(left))} sec remaining in this step`}
  function duration(s){s=Math.max(0,Math.floor(s));return s>=60?`${Math.floor(s/60)}m ${s%60}s`:`${s}s`}
  const api={labels,meta,key,estimate,record,remaining,duration};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.StudioETA=api;
})(typeof globalThis!=='undefined'?globalThis:this);
