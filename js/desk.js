/* Processing tables: NASS crush and corn for fuel alcohol.
   Figures are the published ones. A dash is a month the report did not print. */
let REGION_SHARES = null;
let shareState = 'idle';
function ensureShares(){
  if(shareState!=='idle') return;
  shareState = 'loading';
  fetch('data/region_shares.json').then(r=>r.ok?r.json():null).catch(()=>null).then(data=>{
    REGION_SHARES = data || {crops:{}};
    shareState = 'ready';
    if(typeof render==='function') render();
  });
}
function shareCell(comm, region){
  ensureShares();
  const row = REGION_SHARES && REGION_SHARES.crops && REGION_SHARES.crops[comm] && REGION_SHARES.crops[comm][region];
  if(!row || row.pct==null) return `<td title="Not available">${na()}</td>`;
  const tip = region+', '+Number(row.pct).toFixed(1)+'% of '+row.of+' '+comm+' production, '+row.year+'. '+row.source+'.';
  return `<td title="${escAttr(tip)}">${Number(row.pct).toLocaleString(undefined,{minimumFractionDigits:1,maximumFractionDigits:1})}%</td>`;
}

let CROP_PROGRESS = null;
let PALM = null;
let ABS_CANOLA = null;
let processingState = 'idle';

function deskLoad(){
  if(processingState === 'loading' || processingState === 'ready' || processingState === 'failed') return;
  processingState = 'loading';
  Promise.all([
    fetch('data/processing.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/crop_progress.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/yield_model.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/palm.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/abs_canola.json').then(r=>r.ok?r.json():null).catch(()=>null)
  ]).then(pair=>{
    PROCESSING = pair[0];
    CROP_PROGRESS = pair[1];
    YIELD_MODEL = pair[2];
    PALM = pair[3];
    ABS_CANOLA = pair[4];
    processingState = (PROCESSING || CROP_PROGRESS) ? 'ready' : 'failed';
    if(typeof render==='function') render();
  });
}

function deskDay(iso){
  if(!iso) return '';
  const us = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(iso).trim());
  const m = us ? [0, us[3], String(us[1]).padStart(2,'0'), String(us[2]).padStart(2,'0')] : /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if(!m) return String(iso);
  const names = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  return (+m[3])+' '+names[+m[2]-1]+' '+m[1];
}

function deskPeriod(iso){
  if(!iso) return '';
  const m = /^(\d{4})-(\d{2})/.exec(iso);
  if(!m) return iso;
  const names = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  return names[+m[2]-1]+' '+m[1];
}

function deskQuarter(iso){
  if(!iso) return '';
  const m = /^(\d{4})-(\d{2})/.exec(iso);
  if(!m) return deskPeriod(iso);
  const end = +m[2];
  const start = {3:'Jan', 6:'Apr', 9:'Jul', 12:'Oct'}[end];
  if(!start) return deskPeriod(iso);
  const names = {3:'Mar', 6:'Jun', 9:'Sep', 12:'Dec'};
  return start+'–'+names[end]+' '+m[1];
}

function deskNum(v, dec){
  if(v===null || v===undefined || isNaN(v)) return na();
  return Number(v).toLocaleString(undefined, {minimumFractionDigits:dec, maximumFractionDigits:dec});
}

function deskPct(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const s = v>0 ? '+' : '';
  return s+v.toFixed(1)+'%';
}

function deskPaceCell(row){
  const pace = row.pace;
  if(!pace || pace.implied==null) return `<td>${na()}</td>`;
  const years = (pace.share_years||[]).join(', ');
  const share = pace.avg_share==null ? na() : (pace.avg_share*100).toFixed(1)+'%';
  const pct = pace.pct_of_forecast==null ? na() : (pace.pct_of_forecast*100).toFixed(1)+'%';
  const vs = pace.vs_forecast;
  const tip = [
    'Model of the full marketing year.',
    'Year to date divided by the average share of the year that was done by this month in complete years.',
    'Years: '+(years||'none')+'.',
    'Average share '+share+'.',
    'Share of the WASDE forecast done: '+pct+'.',
    'WASDE forecast '+deskNum(pace.forecast, 0)+' '+row.unit+'.',
    'Nothing is filled in when a month was not published.'
  ].join(' ');
  const cls = (typeof chgClass==='function') ? chgClass(vs, 1) : '';
  return `<td class="${cls}" title="${escAttr(tip)}">${deskNum(pace.implied, 1)}</td>`;
}

function deskFlowTable(rows, quarter){
  const headLatest = quarter ? 'quarter' : 'month';
  const showPace = rows.some(r=>r.pace && r.pace.implied!=null);
  const weights = showPace ? [2.4, 1.15, 1.15, 1.15, 0.9, 0.9, 1.15, 1.05, 1.15] : [2.6, 1.2, 1.2, 1.2, 0.9, 0.9, 1.2, 1.1];
  let html = `<table class="term-table bal-table">${fitColgroup(weights)}<thead><tr>`;
  html += `<th style="text-align:left">Item</th>`;
  html += `<th title="Latest published ${headLatest}">Latest</th>`;
  html += `<th title="Previous published ${headLatest}">Prior</th>`;
  html += `<th title="Same ${headLatest} a year earlier">Year ago</th>`;
  html += `<th title="Latest versus prior, from the published levels">${quarter?'q/q':'m/m'}</th>`;
  html += `<th title="Latest versus a year earlier, from the published levels">y/y</th>`;
  html += `<th title="Sum of published periods so far this marketing year">MYTD</th>`;
  html += `<th title="Marketing year to date versus the same periods last year">vs LY</th>`;
  if(showPace) html += `<th title="Implied full year. Year to date divided by the five-year average share done by this month.">Pace</th>`;
  html += `</tr></thead><tbody>`;
  rows.forEach(row=>{
    const label = quarter ? deskQuarter(row.latest_period) : deskPeriod(row.latest_period);
    const prior = quarter ? deskQuarter(row.prior_period) : deskPeriod(row.prior_period);
    const ago = quarter ? deskQuarter(row.year_ago_period) : deskPeriod(row.year_ago_period);
    const tip = escAttr(row.unit_note||row.unit||'');
    const dec = row.unit === 'million bu' || row.unit === 'million lb' || row.unit === 'million cwt' ? 1 : 1;
    html += `<tr><td title="${tip}">${escHtml(row.label)}<br><span class="sec-asof">${escHtml(row.unit)}</span></td>`;
    html += `<td class="latest" title="${escAttr(label)}">${deskNum(row.latest, dec)}</td>`;
    html += `<td title="${escAttr(prior)}">${deskNum(row.prior, dec)}</td>`;
    html += `<td title="${escAttr(ago)}">${deskNum(row.year_ago, dec)}</td>`;
    html += `<td class="${chgClass(row.mom_pct, 1)}">${deskPct(row.mom_pct)}</td>`;
    html += `<td class="${chgClass(row.yoy_pct, 1)}">${deskPct(row.yoy_pct)}</td>`;
    html += `<td>${deskNum(row.ytd, dec)}</td>`;
    html += `<td class="${chgClass(row.ytd_yoy_pct, 1)}">${deskPct(row.ytd_yoy_pct)}</td>`;
    if(showPace) html += deskPaceCell(row);
    html += `</tr>`;
  });
  html += `</tbody></table>`;
  return html;
}

function marketingStart(latest, startMonth){
  const y = +String(latest).slice(0,4);
  const m = +String(latest).slice(5,7);
  const startYear = m>=startMonth ? y : y-1;
  return startYear+'-'+String(startMonth).padStart(2,'0');
}
function deskPad(n){ return String(n).padStart(2,'0'); }
function deskIso(d){
  return d.getUTCFullYear()+'-'+deskPad(d.getUTCMonth()+1)+'-'+deskPad(d.getUTCDate());
}
function deskFirstFriday(year, month){
  const d = new Date(Date.UTC(year, month-1, 1));
  d.setUTCDate(d.getUTCDate() + (5 - d.getUTCDay() + 7) % 7);
  return d;
}
function deskWeekIndex(period, startMonth){
  const y = +period.slice(0,4), m = +period.slice(5,7);
  const startYear = m>=startMonth ? y : y-1;
  const first = deskFirstFriday(startYear, startMonth);
  const d = new Date(period.slice(0,10)+'T00:00:00Z');
  const diff = Math.round((d - first) / 86400000);
  if(diff<0 || diff%7) return null;
  return {startYear:startYear, index:diff/7};
}
function deskWeekOn(startYear, startMonth, index){
  const d = deskFirstFriday(startYear, startMonth);
  d.setUTCDate(d.getUTCDate() + index*7);
  return deskIso(d);
}
function deskMonthKeys(startKey, throughKey){
  const keys = [];
  let y = +startKey.slice(0,4), m = +startKey.slice(5,7);
  while(keys.length<18){
    const key = y+'-'+deskPad(m);
    keys.push(key);
    if(key===throughKey) return keys;
    m += 1;
    if(m===13){ m = 1; y += 1; }
  }
  return null;
}
function deskSumThrough(keys, by){
  if(!keys) return null;
  let run = 0;
  for(let i=0;i<keys.length;i++){
    const v = by[keys[i]];
    if(v==null || isNaN(v)) return null;
    run += Number(v);
  }
  return run;
}
function deskSignedPct(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const s = v>=0 ? '+' : '';
  return s+Number(v).toFixed(1)+'%';
}
function deskCompareRows(points, startMonth, weekly){
  const dated = (points||[]).filter(p=>p && p.period);
  if(!dated.length) return [];
  const by = {};
  dated.forEach(p=>{ by[p.period] = p.value==null || isNaN(p.value) ? null : Number(p.value); });
  const latest = dated.map(p=>p.period).sort().pop();
  const start = marketingStart(latest, startMonth);
  const end = (+start.slice(0,4)+1)+'-'+start.slice(5,7);
  let inYear = dated.filter(p=>{
    const key = weekly ? p.period.slice(0,7) : p.period;
    return key>=start && key<end;
  });
  if(!weekly){
    const have = {};
    inYear.forEach(p=>{ have[p.period] = by[p.period]; });
    const slots = deskMonthKeys(start, String(latest).slice(0,7)) || [];
    inYear = slots.map(key=>({period:key, value: have[key]==null ? null : have[key]}));
  }
  inYear.sort((a,b)=>a.period<b.period?-1:1);
  let gap = false, run = 0;
  return inYear.map(p=>{
    const value = p.value==null || isNaN(p.value) ? null : Number(p.value);
    let ytd = null;
    if(value==null || gap) gap = true;
    else { run += value; ytd = run; }
    let ly = null, lyYtd = null, lyPeriod = null, weekNo = null;
    if(!weekly){
      lyPeriod = (+p.period.slice(0,4)-1)+p.period.slice(4);
      ly = by[lyPeriod]==null ? null : by[lyPeriod];
      const lyStart = (+start.slice(0,4)-1)+start.slice(4);
      lyYtd = deskSumThrough(deskMonthKeys(lyStart, lyPeriod), by);
    } else {
      const info = deskWeekIndex(p.period, startMonth);
      if(info){
        weekNo = info.index+1;
        lyPeriod = deskWeekOn(info.startYear-1, startMonth, info.index);
        ly = by[lyPeriod]==null ? null : by[lyPeriod];
        const keys = [];
        for(let i=0;i<=info.index;i++) keys.push(deskWeekOn(info.startYear-1, startMonth, i));
        lyYtd = deskSumThrough(keys, by);
      }
    }
    const yoy = (ytd==null || lyYtd==null || lyYtd===0) ? null : (ytd-lyYtd)/lyYtd*100;
    return {period:p.period, value:value, ytd:ytd, ly:ly, lyYtd:lyYtd, lyPeriod:lyPeriod, weekNo:weekNo, yoy:yoy};
  }).reverse();
}
function deskLevelCell(v, title){
  if(v==null || isNaN(v)) return `<td>${na()}</td>`;
  return `<td title="${escAttr(title)}">${deskNum(v,1)}</td>`;
}
function deskRunTable(points, header, startMonth, weekly, valueTitle){
  const rows = deskCompareRows(points, startMonth, weekly);
  if(!rows.length) return '';
  let html = `<table class="term-table exp-table">${fitColgroup([1.45,1,1,1.15,1.15,1.05])}<thead><tr>`;
  html += `<th>${header}</th><th>Million bu</th>`;
  html += `<th title="${weekly?'Same marketing-year week last year. Weeks are counted from the first Friday on or after 1 September.':'Same month last year.'}">Year ago</th>`;
  html += `<th title="Sum of published periods so far this marketing year. A missing period stops the sum.">MY cumulative</th>`;
  html += `<th title="Marketing-year cumulative last year, through the same month or marketing-year week. A missing period stops the sum.">LY cumulative</th>`;
  html += `<th title="This marketing-year cumulative versus last year's cumulative.">MY cumulative YoY</th></tr></thead><tbody>`;
  rows.forEach((r,k)=>{
    const label = weekly ? deskDay(r.period) : deskPeriod(r.period);
    const lyTitle = r.ly==null ? '' : (weekly
      ? 'Marketing-year week '+r.weekNo+', week ending '+deskDay(r.lyPeriod)+'. Converted with the same factor as this table.'
      : 'Same month last year, '+deskPeriod(r.lyPeriod)+'.');
    const lyYtdTitle = r.lyYtd==null ? '' : 'Marketing-year cumulative last year, million bushels.';
    html += `<tr class="${k===0?'exp-latest':''}"><td>${escHtml(label)}</td>`;
    html += `<td title="${escAttr(r.value==null?'Not available':(valueTitle||''))}">${r.value==null?na():deskNum(r.value,1)}</td>`;
    html += deskLevelCell(r.ly, lyTitle);
    html += `<td title="${escAttr(r.ytd==null?'Not available':'Marketing-year cumulative, million bushels.')}">${r.ytd==null?na():deskNum(r.ytd,1)}</td>`;
    html += deskLevelCell(r.lyYtd, lyYtdTitle);
    html += r.yoy==null ? `<td>${na()}</td>` : `<td class="${r.yoy>=0?'cftc-up':'cftc-dn'}" title="This marketing-year cumulative versus last year's cumulative.">${deskSignedPct(r.yoy)}</td>`;
    html += `</tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function deskWowClass(cur, prev){
  if(cur==null || prev==null || isNaN(cur) || isNaN(prev) || Number(cur)===Number(prev)) return '';
  return Number(cur)>Number(prev) ? 'cftc-up' : 'cftc-dn';
}
function demandRowsTable(rows, periodHeader, unit, yoyTitle){
  const yoyTip = yoyTitle || "This marketing-year cumulative versus last year's cumulative.";
  let html = `<table class="term-table exp-table">${fitColgroup([1.45,1.05,1,1.15,1.15,1.05])}<thead><tr>`;
  html += `<th>${periodHeader}</th><th>${unit}</th>`;
  html += `<th title="Same period last year.">Year ago</th>`;
  html += `<th title="Sum of published periods so far this marketing year. A missing period stops the sum.">MY cumulative</th>`;
  html += `<th title="Marketing-year cumulative last year. A missing period is not filled in.">LY cumulative</th>`;
  html += `<th title="${escAttr(yoyTip)}">YoY</th></tr></thead><tbody>`;
  if(!rows.length){
    html += `<tr><td colspan="6">${na()}</td></tr></tbody></table>`;
    return html;
  }
  rows.forEach((r,k)=>{
    const prev = rows[k+1];
    const prevValue = (r.prev!=null && !isNaN(r.prev)) ? r.prev : (prev && prev.value);
    const lyTitle = r.ly==null ? '' : (r.lyLabel ? 'Same period last year, '+r.lyLabel+'.' : 'Same period last year.');
    const rowYoyTip = r.yoyTitle || yoyTip;
    html += `<tr class="${k===0?'exp-latest':''}"><td>${escHtml(r.label)}</td>`;
    html += `<td class="${deskWowClass(r.value, prevValue)}" title="${escAttr(r.value==null?'Not available':(r.valueTitle||''))}">${r.value==null?na():deskNum(r.value, r.dec==null?0:r.dec)}</td>`;
    html += `<td title="${escAttr(r.ly==null?'Not available':lyTitle)}">${r.ly==null?na():deskNum(r.ly, r.dec==null?0:r.dec)}</td>`;
    html += `<td class="${deskWowClass(r.ytd, prev && prev.ytd)}" title="${escAttr(r.ytd==null?'Not available':'Marketing-year cumulative.')}">${r.ytd==null?na():deskNum(r.ytd, r.dec==null?0:r.dec)}</td>`;
    html += `<td title="${escAttr(r.lyYtd==null?'Not available':'Marketing-year cumulative last year.')}">${r.lyYtd==null?na():deskNum(r.lyYtd, r.dec==null?0:r.dec)}</td>`;
    html += r.yoy==null ? `<td>${na()}</td>` : `<td class="${r.yoy>=0?'cftc-up':'cftc-dn'}" title="${escAttr(rowYoyTip)}">${deskSignedPct(r.yoy)}</td>`;
    html += `</tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function deskPrevMonth(period){
  if(!period || String(period).length<7) return '';
  let y = +String(period).slice(0,4), m = +String(period).slice(5,7);
  if(!y || !m) return '';
  m -= 1;
  if(m===0){ m = 12; y -= 1; }
  return y+'-'+deskPad(m);
}
function historyRows(points, startMonth, weekly, dec, valueTitle, stocks){
  const by = {};
  (points||[]).forEach(p=>{
    if(p && p.period) by[p.period] = p.value==null || isNaN(p.value) ? null : Number(p.value);
  });
  return deskCompareRows(points, startMonth, weekly).map(r=>{
    const monthlyYoy = (r.value==null || r.ly==null || r.ly===0) ? null : (r.value-r.ly)/r.ly*100;
    let prev = null;
    if(!weekly && r.period){
      const prevKey = deskPrevMonth(r.period);
      prev = by[prevKey]==null ? null : by[prevKey];
    }
    return {
      label: weekly ? deskDay(r.period) : deskPeriod(r.period),
      value: r.value, ly: r.ly,
      ytd: stocks ? null : r.ytd,
      lyYtd: stocks ? null : r.lyYtd,
      yoy: stocks ? monthlyYoy : r.yoy,
      yoyTitle: stocks
        ? 'This month versus the same month last year, from the published levels.'
        : "This marketing-year cumulative versus last year's cumulative.",
      prev: prev,
      lyLabel: r.lyPeriod ? (weekly ? ('week '+r.weekNo+', '+deskDay(r.lyPeriod)) : deskPeriod(r.lyPeriod)) : '',
      dec: dec, valueTitle: valueTitle || ''
    };
  });
}
function deskPanel(title, asof, sourceLines, inner, stale, flowId){
  const sub = asof ? `<span class="sec-asof">${escHtml(asof)}</span>` : '';
  const prov = (typeof provMark==='function') ? provMark(sourceLines, stale) : '';
  const toggle = flowId && typeof flowToggleHtml==='function' ? flowToggleHtml(flowId) : '';
  const end = `<span class="hdr-end">${toggle}${prov}</span>`;
  const body = flowId ? `<div class="flow-body" data-flow-body="${escAttr(flowId)}"><div class="flow-table">${inner}</div></div>` : `<div class="tbl-wrap">${inner}</div>`;
  const mark = flowId ? ` data-flow="${escAttr(flowId)}"` : '';
  return `<div class="panel"${mark}><div class="panel-hdr"><span class="panel-title">${escHtml(title)}</span>${sub}${end}</div>${body}</div>`;
}

function renderProcessing(comm){
  return '';
}

function deskPctLevel(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  return n.toLocaleString(undefined, {minimumFractionDigits:1, maximumFractionDigits:1})+'%';
}

function cropConditionsBundle(comm){
  const crops = {Corn:['Corn'], Soybeans:['Soybeans'], Wheat:['Wheat','Soft wheat'], Cotton:['Cotton'], 'Rapeseed/Canola':['Rapeseed','Canola']}[comm];
  if(!crops){
    return {covered:false, ready:true, rows:[], lines:[], asof:'', reason:'Crop conditions cover corn, soybeans, wheat, canola, and cotton.'};
  }
  if(!CROP_PROGRESS || !CROP_PROGRESS.origins){
    if(processingState==='ready' || processingState==='failed'){
      return {covered:true, ready:true, rows:[], lines:[], asof:'', reason:'Not available. No weekly crop-conditions row is published for this crop.'};
    }
    return {covered:true, ready:false, rows:[], lines:[], asof:'', reason:''};
  }
  const rows = [];
  CROP_PROGRESS.origins.forEach(origin=>{
    (origin.rows||[]).forEach(row=>{
      if(crops.indexOf(row.crop)<0) return;
      rows.push(Object.assign({source: origin.source, release: origin.release, season_over: origin.season_over, url: origin.url}, row));
    });
  });
  if(!rows.length){
    return {covered:true, ready:true, rows:[], lines:[], asof:'', reason:'Not available. No weekly crop-conditions row is published for this crop.'};
  }
  const weeks = rows.map(r=>r.week).filter(Boolean).sort();
  const asof = weeks.length ? deskDay(weeks[weeks.length-1]) : '';
  const nassOver = rows.some(r=>r.origin==='United States' && r.season_over);
  const lines = [];
  const seen = {};
  rows.forEach(row=>{
    if(seen[row.origin]) return;
    seen[row.origin] = 1;
    lines.push(row.source+(row.url?': '+row.url:''));
  });
  lines.push('A dash is a comparison the report did not print.');
  lines.push('United States good to excellent is the published good column plus the published excellent column.');
  if(nassOver) lines.push('The NASS weekly season has ended. A United States row is the last report that still published that item, with its week.');
  return {covered:true, ready:true, rows:rows, lines:lines, asof:asof, reason:''};
}
function cropConditionsTable(bundle){
  const rows = bundle.rows || [];
  const weights = [1.5, 2.2, 1.15, 1, 1, 1, 0.9];
  let table = `<table class="term-table bal-table cond-table">${fitColgroup(weights)}<thead><tr>`;
  table += `<th style="text-align:left">Origin</th><th style="text-align:left">Item</th><th>Week</th><th>Latest</th><th title="Previous published week">Wk ago</th><th>Year ago</th><th title="Printed five-year average, where the report publishes one">5-yr</th></tr></thead><tbody>`;
  rows.forEach(row=>{
    const tip = [row.source, row.note, row.scope, row.avg_note].filter(Boolean).join(' ');
    const cell = (v, cls, title)=>{
      const missing = v===null || v===undefined || v==='' || (typeof v==='number' && isNaN(v));
      const tipText = missing ? (title || 'Not available') : (title || '');
      return `<td class="${cls||''}"${tipText?` title="${escAttr(tipText)}"`:''}>${deskPctLevel(v)}</td>`;
    };
    table += `<tr><td style="text-align:left">${escHtml(row.origin)}</td><td style="text-align:left" title="${escAttr(tip)}">${escHtml(row.crop+' '+row.item)}</td>`;
    table += `<td title="${escAttr(row.week||'Not available')}">${row.week?escHtml(deskDay(row.week)):na()}</td>`;
    table += cell(row.current, 'latest', '');
    table += cell(row.prev_week, '', '');
    table += cell(row.last_year, '', '');
    table += cell(row.avg5, '', row.avg_note||'');
    table += `</tr>`;
  });
  table += `</tbody></table>`;
  return table;
}
function renderProgress(){
  return '';
}

function palmPoint(series, period){
  if(!series || !period) return null;
  const v = series[period];
  return v==null ? null : v;
}
const PALM_METRICS = [
  {id:'production', label:'Production'},
  {id:'exports', label:'Exports'},
  {id:'imports', label:'Imports'},
  {id:'stocks', label:'Closing stocks'}
];
function palmMetric(){
  try{
    const v = localStorage.getItem('palm-metric');
    return PALM_METRICS.some(m=>m.id===v) ? v : 'production';
  }catch(e){ return 'production'; }
}
function palmPoints(key){
  const series = (PALM && PALM.series && PALM.series[key]) || {};
  return Object.keys(series).sort().map(period=>({period:period, value: series[period]==null ? null : Number(series[period])}));
}
function renderPalm(){
  if(!PALM || !PALM.series) return '';
  const latest = PALM.latest_period;
  if(!latest) return '';
  const metric = palmMetric();
  const stocks = metric==='stocks';
  const points = palmPoints(metric);
  const rows = historyRows(points, 1, false, 0, 'Tonnes, as published by MPOB.', stocks);
  const yoyTitle = stocks
    ? 'This month versus the same month last year, from the published levels.'
    : "This marketing-year cumulative versus last year's cumulative.";
  const table = demandRowsTable(rows, 'Month', 'Tonnes', yoyTitle);
  const toggle = `<span class="toggle flow-toggle" id="palm-metric">${PALM_METRICS.map(m=>`<button type="button" class="tbtn${m.id===metric?' active':''}" data-metric="${m.id}">${m.label}</button>`).join('')}</span>`;
  const lines = [
    PALM.source||'Malaysian Palm Oil Board',
    'Tonnes, as published. '+(PALM.note||''),
    'One metric at a time. Month over month is the published month versus the previous published month.',
    stocks
      ? 'Year ago is the same month last year. Year-on-year is this month versus the same month last year. Cumulative stocks are left blank. A missing month is not filled in.'
      : 'Year ago is the same month last year. Calendar-year cumulative. Year-on-year is this calendar-year cumulative versus last year. A missing month is not filled in.',
    PALM.url||''
  ];
  const prov = (typeof provMark==='function') ? provMark(lines, false, deskPeriod(latest)) : '';
  return `<div class="sec-hdr"><span>Palm oil</span><span class="sec-asof">${escHtml(deskPeriod(latest))}</span></div>`
    + `<div class="panel bal-panel palm-panel"><div class="panel-hdr"><span class="panel-title">MPOB Malaysia</span><span class="hdr-end">${toggle}${prov}</span></div><div class="tbl-wrap">${table}</div></div>`;
}
function bindPalmMetric(box){
  if(!box) return;
  box.querySelectorAll('#palm-metric .tbtn').forEach(b=>b.addEventListener('click', ()=>{
    if(b.classList.contains('active')) return;
    try{ localStorage.setItem('palm-metric', b.dataset.metric); }catch(e){}
    if(typeof renderDesk==='function' && typeof currentComm!=='undefined') renderDesk(currentComm);
  }));
}

function demandLineItems(comm){
  const series = (typeof FAS_SERIES!=='undefined' && FAS_SERIES[comm]) || [];
  const hasExports = series.some(name=>typeof EXPORTS_DATA!=='undefined' && EXPORTS_DATA && EXPORTS_DATA.commodities && EXPORTS_DATA.commodities[name]);
  if(comm==='Soybeans') return [{id:'exports', label:'Exports'}, {id:'crush', label:'Crush'}];
  if(comm==='Corn') return [{id:'exports', label:'Exports'}, {id:'ethanol', label:'Ethanol'}, {id:'ethanol-nass', label:'Ethanol (NASS)'}];
  if(comm==='Meal' && hasExports) return [{id:'exports', label:'Exports'}, {id:'meal', label:'Meal'}, {id:'meal-stocks', label:'Meal stocks'}];
  if(comm==='Vegoils' && hasExports) return [{id:'exports', label:'Exports'}, {id:'oil', label:'Oil'}, {id:'oil-stocks', label:'Oil stocks'}];
  if(comm==='Rapeseed/Canola') return [{id:'cgc', label:'CGC'}, {id:'australia', label:'Australia'}];
  if(hasExports && (comm==='Wheat' || comm==='Cotton')) return [{id:'exports', label:'Exports'}];
  return [];
}
function absCanolaPoints(){
  const months = (typeof ABS_CANOLA!=='undefined' && ABS_CANOLA && ABS_CANOLA.months) || [];
  return months.map(row=>({period: row.period, value: row.tonnes==null ? null : Number(row.tonnes)}));
}
function cgcPrevYear(year){
  const m = /^(\d{4})-(\d{4})$/.exec(String(year||''));
  if(!m) return '';
  return (Number(m[1])-1)+'-'+(Number(m[2])-1);
}
function cgcDemandRows(){
  if(typeof CGC==='undefined' || !CGC || !CGC.current) return [];
  const cur = CGC.current;
  const prev = cgcPrevYear(cur);
  const dates = (CGC.dates||{})[cur] || [];
  const prevDates = (CGC.dates||{})[prev] || [];
  const series = (((CGC.grains||{}).canola)||{})[cur] || {};
  const prior = (((CGC.grains||{}).canola)||{})[prev] || {};
  const n = CGC.latest_week || dates.length;
  const rows = [];
  for(let w=n; w>=1; w--){
    const i = w-1;
    const value = series.exp_wk && series.exp_wk[i]!=null ? Number(series.exp_wk[i]) : null;
    const ytd = series.exp_cy && series.exp_cy[i]!=null ? Number(series.exp_cy[i]) : null;
    const ly = prior.exp_wk && prior.exp_wk[i]!=null ? Number(prior.exp_wk[i]) : null;
    const lyYtd = prior.exp_cy && prior.exp_cy[i]!=null ? Number(prior.exp_cy[i]) : null;
    const yoy = (ytd==null || lyYtd==null || lyYtd===0) ? null : (ytd-lyYtd)/lyYtd*100;
    rows.push({
      label: dates[i] ? deskDay(dates[i]) : '',
      value: value, ly: ly, ytd: ytd, lyYtd: lyYtd, yoy: yoy,
      lyLabel: prevDates[i] ? ('week '+w+', '+deskDay(prevDates[i])) : '',
      dec: 1, valueTitle: 'Thousand tonnes, CGC Grain Statistics Weekly.'
    });
  }
  return rows;
}
function demandStored(comm, key, fallback){
  try{
    const v = localStorage.getItem('demand-'+key+':'+comm);
    return v || fallback;
  }catch(e){ return fallback; }
}
function demandRemember(comm, key, value){
  try{ localStorage.setItem('demand-'+key+':'+comm, value); }catch(e){}
}
function demandChoice(comm, items){
  const ids = items.map(it=>it.id);
  let item = demandStored(comm, 'item', ids[0]);
  if(ids.indexOf(item)<0){
    item = ids[0];
    demandRemember(comm, 'item', item);
  }
  demandRemember(comm, 'mode', 'table');
  return {item:item, mode:'table'};
}
function demandSlice(comm){
  let slice = demandStored(comm, 'slice', 'weeks');
  if(slice!=='destinations' && slice!=='weeks'){
    slice = 'weeks';
    demandRemember(comm, 'slice', slice);
  }
  return slice;
}
function renderDemand(comm){
  const box = document.getElementById('comm-exports');
  if(!box) return;
  try{
  if(typeof ensureExportHistory==='function') ensureExportHistory();
  const items = demandLineItems(comm);
  if(!items.length){ box.innerHTML = ''; return; }
  if(typeof processingState!=='undefined' && processingState==='idle' && typeof deskLoad==='function') deskLoad();
  const series = ((typeof FAS_SERIES!=='undefined' && FAS_SERIES[comm]) || []).filter(name=>EXPORTS_DATA && EXPORTS_DATA.commodities && EXPORTS_DATA.commodities[name]);
  if(typeof commExportPick!=='undefined' && series.length && series.indexOf(commExportPick[comm])<0) commExportPick[comm] = series[0];
  const pick = series.length ? ((typeof commExportPick!=='undefined' && commExportPick[comm]) || series[0]) : '';
  const choice = demandChoice(comm, items);
  let item = choice.item;
  let mode = choice.mode;
  const views = [];
  const metas = [];
  function add(id, seriesName, table, spec, lines, asof){
    const flowId = 'demand:'+comm+':'+id+(seriesName?':'+seriesName:'');
    if(spec && typeof registerFlow==='function') registerFlow(flowId, spec);
    const sAttr = seriesName ? ` data-series="${escAttr(seriesName)}"` : '';
    views.push(`<div class="demand-view" data-item="${escAttr(id)}" data-mode="table"${sAttr}>${table||''}</div>`);
    if(!metas.some(m=>m.id===id)) metas.push({id:id, html:(typeof provMark==='function') ? provMark(lines, false, asof) : ''});
  }
  function pushExport(name, slice, mode, html){
    const sAttr = series.length>1 ? ` data-series="${escAttr(name)}"` : '';
    views.push(`<div class="demand-view" data-item="exports" data-mode="${mode}" data-slice="${slice}"${sAttr}>${html||''}</div>`);
  }
  series.forEach(name=>{
    const historyFailed = typeof exportHistoryState!=='undefined' && exportHistoryState==='failed';
    const fas = typeof buildExportsWowTable==='function' ? buildExportsWowTable(name) : '';
    const dest = typeof buildExportsCountryTable==='function' ? buildExportsCountryTable(name) : '';
    const note = historyFailed ? `<p class="legend-line" id="demand-err">Earlier weeks did not load.</p>` : '';
    const flowId = 'demand:'+comm+':exports'+(series.length>1?':'+name:'');
    if(typeof exportFlowSpec==='function' && typeof registerFlow==='function') registerFlow(flowId, exportFlowSpec(name));
    pushExport(name, 'destinations', 'table', dest);
    pushExport(name, 'weeks', 'table', `<div class="flow-body"><div class="flow-table">${fas}</div></div>${note}`);
    const st = (typeof exportsStatus==='function') ? exportsStatus() : {parts:[]};
    if(!metas.some(m=>m.id==='exports')) metas.push({id:'exports', html:(typeof provMark==='function') ? provMark(st.parts.concat([
      'Metric tons (cotton: running bales). Current marketing year.',
      'Destinations are the published country rows, largest accumulated exports first.',
      'Week over week is one row per weekly report: net sales, outstanding sales, accumulated exports and total commitment.',
      'Net sales are new sales this week, net of cancellations. Outstanding is sold and not yet shipped. Accumulated exports are shipped year to date. Total commitment is accumulated plus outstanding.',
      'Week-over-week colour is green when the figure is higher than the previous week and red when it is lower. Year-ago columns stay as published.'
    ]), false, deskDay((EXPORTS_DATA.commodities[name].total||{}).period_ending)) : ''});
  });
  if(comm==='Soybeans' && typeof PROCESSING!=='undefined' && PROCESSING && PROCESSING.soy){
    const crush = (PROCESSING.soy.rows||[]).find(r=>r.label==='Soybeans crushed');
    if(crush){
      const compared = deskCompareRows(crush.months, 9, false).map(r=>({
        label: deskPeriod(r.period), value:r.value, ly:r.ly, ytd:r.ytd, lyYtd:r.lyYtd, yoy:r.yoy,
        lyLabel: r.lyPeriod ? deskPeriod(r.lyPeriod) : '', dec:1, valueTitle: crush.unit_note||''
      }));
      add('crush', '', demandRowsTable(compared, 'Month', 'Million bu'),
        (typeof seriesFlowSpec==='function') ? seriesFlowSpec(crush.months, 9, false, crush.pace && crush.pace.forecast, 'million bu', 'Soybean crush') : null,
        [PROCESSING.soy.source, 'Release '+(PROCESSING.soy.release||'—')+'.', 'Monthly crush, September to August.', 'Year ago is the same month last year. A missing month is not filled in.', crush.unit_note||'', PROCESSING.soy.url||''],
        deskPeriod(crush.latest_period)+(PROCESSING.soy.release ? ', released '+deskDay(PROCESSING.soy.release) : ''));
    }
  }
  if(comm==='Corn' && typeof PROCESSING!=='undefined' && PROCESSING){
    const alcohol = PROCESSING.corn_alcohol;
    const row = alcohol && (alcohol.rows||[])[0];
    const ethanol = PROCESSING.ethanol || {};
    const grind = ethanol.implied_grind;
    if(grind && grind.gallons_per_bushel!=null){
      const factor = Number(grind.gallons_per_bushel).toFixed(2);
      const conv = 'Converted. Factor '+factor+' gallons per bushel, from '+grind.basis_month+'.';
      const weeks = (ethanol.weeks||[]).map(w=>{
        if(w.value==null) return {period:w.week, value:null};
        return {period:w.week, value:w.value * 7 * 1000 * 42 / grind.gallons_per_bushel / 1000000};
      });
      const compared = deskCompareRows(weeks, 9, true).map(r=>({
        label: deskDay(r.period), value:r.value, ly:r.ly, ytd:r.ytd, lyYtd:r.lyYtd, yoy:r.yoy,
        lyLabel: r.lyPeriod ? ('week '+r.weekNo+', '+deskDay(r.lyPeriod)) : '', dec:1, valueTitle: conv
      }));
      add('ethanol', '', demandRowsTable(compared, 'Week ending', 'Million bu'),
        (typeof seriesFlowSpec==='function') ? seriesFlowSpec(weeks, 9, true, row && row.pace && row.pace.forecast, 'million bu', 'Corn for ethanol', conv) : null,
        ['Converted from EIA weekly fuel ethanol production.', conv, 'Year ago is the same marketing-year week, counted from the first Friday on or after 1 September.', 'A missing week is not filled in.', ethanol.production_url||''],
        deskDay(weeks.map(w=>w.period).filter(Boolean).sort().pop()));
    }
    if(row){
      const compared = deskCompareRows(row.months, 9, false).map(r=>({
        label: deskPeriod(r.period), value:r.value, ly:r.ly, ytd:r.ytd, lyYtd:r.lyYtd, yoy:r.yoy,
        lyLabel: r.lyPeriod ? deskPeriod(r.lyPeriod) : '', dec:1, valueTitle: row.unit_note||''
      }));
      add('ethanol-nass', '', demandRowsTable(compared, 'Month', 'Million bu'),
        (typeof seriesFlowSpec==='function') ? seriesFlowSpec(row.months, 9, false, row.pace && row.pace.forecast, 'million bu', 'NASS corn for fuel alcohol') : null,
        [alcohol.source, 'Release '+(alcohol.release||'—')+'.', 'NASS monthly corn consumed for fuel alcohol.', 'Year ago is the same month last year. A missing month is not filled in.', row.unit_note||'', alcohol.url||''],
        deskPeriod(row.latest_period)+(alcohol.release ? ', released '+deskDay(alcohol.release) : ''));
    }
  }
  if((comm==='Meal' || comm==='Vegoils') && typeof PROCESSING!=='undefined' && PROCESSING && PROCESSING.soy){
    const want = comm==='Meal'
      ? [['meal','Soybean meal', false], ['meal-stocks','Soybean meal stocks', true]]
      : [['oil','Crude soybean oil', false], ['oil-stocks','Crude soybean oil stocks', true]];
    want.forEach(([id, label, stocks])=>{
      const row = (PROCESSING.soy.rows||[]).find(r=>r.label===label);
      if(!row) return;
      const unit = row.unit==='million lb' ? 'Million lb' : (row.unit || '');
      add(id, '', demandRowsTable(historyRows(row.months, 9, false, 1, row.unit_note||'', stocks), 'Month', unit, stocks ? 'This month versus the same month last year, from the published levels.' : ''),
        null,
        [PROCESSING.soy.source, 'Release '+(PROCESSING.soy.release||'—')+'.', 'Monthly, September to August.', stocks ? 'A stocks row has no year-to-date. Year-on-year is this month versus the same month last year.' : 'Year ago is the same month last year. A missing month is not filled in.', 'Period-over-period colour is green when the figure is higher than the previous month and red when it is lower.', row.unit_note||'', PROCESSING.soy.url||''],
        deskPeriod(row.latest_period)+(PROCESSING.soy.release ? ', released '+deskDay(PROCESSING.soy.release) : ''));
    });
  }
  if(comm==='Rapeseed/Canola'){
    const cgcReady = typeof CGC!=='undefined' && CGC && CGC.latest_date;
    add('cgc', '', cgcReady ? demandRowsTable(cgcDemandRows(), 'Week ending', '000 t') : `<p class="legend-line">${(typeof CGC!=='undefined' && CGC===null) ? na() : 'Loading…'}</p>`,
      null,
      ['Canadian Grain Commission Grain Statistics Weekly, canola exports.', 'Thousand tonnes, as published.', 'Year ago and the cumulative columns are the published crop-year figures for the same week.', 'A missing week is not filled in.', 'Week-over-week colour is green when the figure is higher than the previous week and red when it is lower.'],
      cgcReady ? deskDay(CGC.latest_date) : '');
    const absReady = typeof ABS_CANOLA!=='undefined' && ABS_CANOLA && ABS_CANOLA.months;
    add('australia', '', absReady ? demandRowsTable(historyRows(absCanolaPoints(), 1, false, 0, ABS_CANOLA.unit_note||'', false), 'Month', 'Tonnes') : `<p class="legend-line">${processingState==='failed' || (processingState==='ready' && !ABS_CANOLA) ? na() : 'Loading…'}</p>`,
      null,
      absReady ? [ABS_CANOLA.source, 'SITC '+ABS_CANOLA.sitc+', '+ABS_CANOLA.sitc_name+'.', ABS_CANOLA.unit_note, 'Calendar-year cumulative. A missing month is not filled in.', 'Month-over-month colour is green when the figure is higher than the previous month and red when it is lower.', ABS_CANOLA.url||''] : ['Australian canola exports.'],
      absReady ? deskPeriod(ABS_CANOLA.latest_period) : '');
  }
  const slice = demandSlice(comm);
  const lineToggle = items.length>1
    ? `<span class="toggle flow-toggle demand-items">${items.map(it=>`<button type="button" class="tbtn${it.id===item?' active':''}" data-item="${escAttr(it.id)}">${escHtml(it.label)}</button>`).join('')}</span>`
    : '';
  const slices = [{id:'destinations', label:'Destinations'}, {id:'weeks', label:'Week over week'}];
  const sliceToggle = series.length
    ? `<span class="toggle flow-toggle demand-slice">${slices.map(s=>`<button type="button" class="tbtn${item==='exports'&&slice===s.id?' active':''}" data-slice="${s.id}">${s.label}</button>`).join('')}</span>`
    : '';
  const meta = metas.map(m=>`<span class="demand-meta${m.id===item?'':' is-off'}" data-item="${escAttr(m.id)}">${m.html}</span>`).join('');
  let seriesRow = '';
  if(comm==='Wheat' && series.length>1 && typeof wheatClassLabel==='function'){
    seriesRow = `<div class="toggle" id="exp-series" style="flex-wrap:wrap;overflow:visible;margin:8px 14px">`;
    series.forEach(s=>{
      const pair = wheatClassLabel(s);
      seriesRow += `<button type="button" class="tbtn exp-series-btn${s===pick?' active':''}" data-series="${escAttr(s)}" title="${escAttr(pair[1])}" style="text-transform:none">${escHtml(pair[0])}</button>`;
    });
    seriesRow += `</div>`;
  }
  box.innerHTML = `<div class="panel bal-panel demand-panel"><div class="panel-hdr"><span class="panel-title">Demand</span><span class="hdr-end">${lineToggle}${sliceToggle}<span class="demand-metas">${meta}</span></span></div>${seriesRow}<div class="demand-stack">${views.join('')}</div></div>`;
  function seriesOf(view){ return view.dataset.series || ''; }
  function apply(){
    const picked = demandChoice(comm, items);
    item = picked.item;
    mode = picked.mode;
    const sliceNow = demandSlice(comm);
    const chosen = (typeof commExportPick!=='undefined' && commExportPick[comm]) || pick;
    box.querySelectorAll('.demand-items .tbtn').forEach(b=>b.classList.toggle('active', b.dataset.item===item));
    box.querySelectorAll('.demand-slice').forEach(el=>{ el.style.visibility = item==='exports' ? '' : 'hidden'; });
    box.querySelectorAll('.demand-slice .tbtn').forEach(b=>b.classList.toggle('active', item==='exports' && b.dataset.slice===sliceNow));
    box.querySelectorAll('.demand-meta').forEach(el=>el.classList.toggle('is-off', el.dataset.item!==item));
    box.querySelectorAll('.demand-view').forEach(view=>{
      const seriesOk = !view.dataset.series || view.dataset.series===chosen;
      let on = view.dataset.item===item && seriesOk;
      if(view.dataset.item==='exports'){
        on = on && view.dataset.mode==='table' && view.dataset.slice===sliceNow;
      }else{
        on = on && view.dataset.mode==='table';
      }
      view.classList.toggle('is-off', !on);
    });
    if(!box.querySelector('.demand-view:not(.is-off)')){
      const fallback = box.querySelector('.demand-view[data-mode="table"]');
      if(fallback){
        item = fallback.dataset.item;
        mode = 'table';
        demandRemember(comm, 'item', item);
        demandRemember(comm, 'mode', mode);
        fallback.classList.remove('is-off');
        box.querySelectorAll('.demand-items .tbtn').forEach(b=>b.classList.toggle('active', b.dataset.item===item));
        box.querySelectorAll('.demand-meta').forEach(el=>el.classList.toggle('is-off', el.dataset.item!==item));
      }
    }
  }
  box.querySelectorAll('.demand-items .tbtn').forEach(b=>b.addEventListener('click', ()=>{
    if(b.classList.contains('active')) return;
    demandRemember(comm, 'item', b.dataset.item);
    apply();
  }));
  box.querySelectorAll('.demand-slice .tbtn').forEach(b=>b.addEventListener('click', ()=>{
    if(b.classList.contains('active')) return;
    demandRemember(comm, 'item', 'exports');
    demandRemember(comm, 'slice', b.dataset.slice);
    apply();
  }));
  box.querySelectorAll('.exp-series-btn').forEach(b=>b.addEventListener('click', ()=>{
    if(typeof commExportPick!=='undefined') commExportPick[comm] = b.dataset.series;
    box.querySelectorAll('.exp-series-btn').forEach(x=>x.classList.toggle('active', x===b));
    apply();
  }));
  apply();
  }catch(err){
    box.innerHTML = `<div class="panel bal-panel demand-panel"><div class="panel-hdr"><span class="panel-title">Demand</span></div><p class="legend-line" id="demand-err">Demand could not be drawn. ${escHtml(err && err.message ? err.message : err)}</p></div>`;
  }
}
function renderDesk(comm){
  const box = document.getElementById('comm-desk');
  if(!box) return;
  const show = comm==='Soybeans' || comm==='Vegoils' || comm==='Meal' || comm==='Corn' || comm==='Wheat' || comm==='Cotton' || comm==='Rapeseed/Canola';
  if(!show){ box.remove(); return; }
  const html = (comm==='Vegoils'?renderPalm():'') + renderProcessing(comm) + renderProgress(comm);
  if(processingState!=='ready'){
    box.innerHTML = html;
    deskLoad();
    return;
  }
  if(!html){ box.remove(); return; }
  box.innerHTML = html;
  if(comm==='Vegoils') bindPalmMetric(box);
}
if(typeof renderCommExports==='function' && typeof currentComm!=='undefined'){
  try{ renderCommExports(currentComm); }catch(e){}
}
if(typeof module!=='undefined' && module.exports){
  module.exports = {deskCompareRows:deskCompareRows, deskWeekOn:deskWeekOn, deskWeekIndex:deskWeekIndex, historyRows:historyRows, deskPrevMonth:deskPrevMonth};
}
