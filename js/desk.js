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
let processingState = 'idle';

function deskLoad(){
  if(processingState === 'loading' || processingState === 'ready' || processingState === 'failed') return;
  processingState = 'loading';
  Promise.all([
    fetch('data/processing.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/crop_progress.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/yield_model.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/palm.json').then(r=>r.ok?r.json():null).catch(()=>null)
  ]).then(pair=>{
    PROCESSING = pair[0];
    CROP_PROGRESS = pair[1];
    YIELD_MODEL = pair[2];
    PALM = pair[3];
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
  const hasProcessing = comm==='Soybeans' || comm==='Corn' || comm==='Vegoils' || comm==='Meal';
  if(!hasProcessing) return '';
  if(!PROCESSING){
    return `<div class="sec-hdr"><span>Processing</span></div><p class="legend-line">${processingState==='failed'?na():'Loading…'}</p>`;
  }
  const blocks = [];
  const soy = PROCESSING.soy;
  const wasde = PROCESSING.wasde || {};
  const wasdeLine = wasde.wasde ? `WASDE-${wasde.wasde} ${wasde.month||''} ${wasde.year||''}`.trim() : 'WASDE';
  if(soy && comm==='Soybeans'){
    const crush = (soy.rows||[]).find(r=>r.label==='Soybeans crushed');
    const table = crush && deskRunTable(crush.months, 'Month', 9, false, crush.unit_note||'');
    if(table){
      const lines = [
        soy.source,
        'Release '+(soy.release||'—')+'.',
        'Monthly. Current marketing year only, September to August. Newest month first.',
        'The month is the published crush. MY cumulative adds the published months from September.',
        'Year ago is the same month last year. LY cumulative is that marketing year through the same month. A missing month is not filled in.',
        crush.unit_note||'',
        soy.url||''
      ];
      blocks.push(`<div class="sec-hdr"><span>Crush</span><span class="sec-asof">${escHtml(deskPeriod(crush.latest_period))}</span></div>`);
      if(typeof registerFlow==='function') registerFlow('crush:soy', seriesFlowSpec(crush.months, 9, false, crush.pace && crush.pace.forecast, 'million bu', 'Soybean crush'));
      blocks.push(deskPanel('Soybeans crushed', deskDay(soy.release), lines, table, false, 'crush:soy'));
    }
  }
  if(soy && (comm==='Vegoils' || comm==='Meal')){
    const want = {
      Vegoils: ['Crude soybean oil', 'Crude soybean oil stocks'],
      Meal: ['Soybean meal', 'Soybean meal stocks']
    }[comm];
    const rows = (soy.rows||[]).filter(r=>want.indexOf(r.label)>=0);
    if(rows.length){
      const lines = [
        soy.source,
        'Release '+ (soy.release||'—') +'.',
        'Monthly. Marketing year September to August.',
        'Pace is the implied full year: year to date divided by the average share of the year done by this month in up to five complete years, set against '+wasdeLine+'.',
        'A stocks row has no year-to-date and no pace.',
        soy.url || ''
      ];
      blocks.push(`<div class="sec-hdr"><span>Processing</span><span class="sec-asof">${escHtml(deskPeriod(rows[0].latest_period))}</span></div>`);
      blocks.push(deskPanel('NASS fats and oils', deskDay(soy.release), lines, deskFlowTable(rows, false), false));
    }
  }
  if(comm==='Corn'){
    const alcohol = PROCESSING.corn_alcohol;
    const row = alcohol && (alcohol.rows||[])[0];
    const ethanol = PROCESSING.ethanol || {};
    const grind = ethanol.implied_grind;
    const weeks = (ethanol.weeks||[]).map(w=>{
      if(!grind || grind.gallons_per_bushel==null || w.value==null) return {period:w.week, value:null};
      const millionBu = w.value * 7 * 1000 * 42 / grind.gallons_per_bushel / 1000000;
      return {period:w.week, value:millionBu};
    });
    const factor = grind ? Number(grind.gallons_per_bushel).toFixed(2) : '';
    const weekly = grind && deskRunTable(weeks, 'Week ending', 9, true, 'Converted. Factor '+factor+' gallons per bushel, from '+grind.basis_month+'.');
    if(weekly){
      const lines = [
        'Converted from EIA weekly fuel ethanol production.',
        'Factor '+factor+' gallons per bushel, from NASS corn for fuel alcohol in '+grind.basis_month+'.',
        'Each week is the published daily rate times 7 days, divided by that factor.',
        'Current marketing year only, September to August. Newest week first.',
        'MY cumulative adds the published weeks from 1 September.',
        'Year ago is the same marketing-year week last year, counted from the first Friday on or after 1 September. A missing week is not filled in.',
        ethanol.production_url||''
      ];
      blocks.push(`<div class="sec-hdr"><span>Fuel alcohol</span><span class="sec-asof">${escHtml(deskDay((ethanol.production||{}).week))}</span></div>`);
      const conv = 'Converted. Factor '+factor+' gallons per bushel, from '+grind.basis_month+'.';
      if(typeof registerFlow==='function') registerFlow('ethanol:week', seriesFlowSpec(weeks, 9, true, row && row.pace && row.pace.forecast, 'million bu', 'Corn for ethanol', conv));
      blocks.push(deskPanel('Weekly, converted', deskDay(ethanol.release), lines, weekly, false, 'ethanol:week'));
    }
    const monthly = row && deskRunTable(row.months, 'Month', 9, false, row.unit_note||'');
    if(monthly){
      const alines = [
        alcohol.source,
        'Release '+(alcohol.release||'—')+'.',
        'NASS monthly corn consumed for fuel alcohol. Current marketing year only, September to August.',
        'Newest month first. MY cumulative adds the published months from September.',
        'Year ago is the same month last year. LY cumulative is that marketing year through the same month. A missing month is not filled in.',
        row.unit_note||'',
        alcohol.url||''
      ];
      if(!weekly) blocks.push(`<div class="sec-hdr"><span>Fuel alcohol</span><span class="sec-asof">${escHtml(deskPeriod(row.latest_period))}</span></div>`);
      if(typeof registerFlow==='function') registerFlow('ethanol:month', seriesFlowSpec(row.months, 9, false, row.pace && row.pace.forecast, 'million bu', 'NASS corn for fuel alcohol'));
      blocks.push(deskPanel('NASS monthly', deskDay(alcohol.release), alines, monthly, false, 'ethanol:month'));
    }
  }
  return blocks.join('');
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
function renderPalm(){
  if(!PALM || !PALM.series) return '';
  const latest = PALM.latest_period;
  if(!latest) return '';
  const y = +latest.slice(0,4), m = +latest.slice(5,7);
  const prior = m>1 ? latest.slice(0,5)+String(m-1).padStart(2,'0') : (y-1)+'-12';
  const ago = (y-1)+'-'+latest.slice(5,7);
  const lines = [
    ['Production', 'production'],
    ['Exports', 'exports'],
    ['Imports', 'imports'],
    ['Closing stocks', 'stocks']
  ];
  let table = `<table class="term-table bal-table">${fitColgroup([1.8,1.1,1.1,1.1,0.9,0.9])}<thead><tr>`;
  table += `<th style="text-align:left">Item</th><th>${escHtml(deskPeriod(latest))}</th><th>${escHtml(deskPeriod(prior))}</th><th>Year ago</th><th>m/m</th><th>y/y</th></tr></thead><tbody>`;
  lines.forEach(([label, key])=>{
    const s = PALM.series[key]||{};
    const cur = palmPoint(s, latest), prev = palmPoint(s, prior), old = palmPoint(s, ago);
    const mom = (cur!=null && prev) ? (cur-prev)/prev*100 : null;
    const yoy = (cur!=null && old) ? (cur-old)/old*100 : null;
    table += `<tr><td style="text-align:left">${label}</td><td class="latest">${deskNum(cur,0)}</td><td>${deskNum(prev,0)}</td><td>${deskNum(old,0)}</td>`;
    table += `<td class="${chgClass(mom,1)}">${deskPct(mom)}</td><td class="${chgClass(yoy,1)}">${deskPct(yoy)}</td></tr>`;
  });
  table += `</tbody></table>`;
  const sourceLines = [
    PALM.source||'Malaysian Palm Oil Board',
    'Published monthly closing stocks, thousand tonnes. '+(PALM.note||''),
    'Lines: this year, last year, 5-yr avg. Band: 5-yr range.',
    'A month MPOB has not published is left blank.',
    PALM.url||''
  ];
  const prov = (typeof provMark==='function') ? provMark(sourceLines, false) : '';
  const chart = `<div class="panel"><div class="panel-hdr"><span class="panel-title">Closing stocks</span>${prov}</div><div id="palm-chart"></div></div>`;
  return `<div class="sec-hdr"><span>Palm oil</span><span class="sec-asof">${escHtml(deskPeriod(latest))}</span></div>`
    + deskPanel('MPOB Malaysia', deskDay(PALM.fetched_at), [
      PALM.source||'Malaysian Palm Oil Board',
      'Tonnes, as published. '+(PALM.note||''),
      PALM.url||''
    ], table, false)
    + chart;
}
function drawPalmStocks(){
  const box = document.getElementById('palm-chart');
  if(!box || !PALM || !PALM.series || typeof palmStockRows!=='function' || typeof drawSeasonalChart!=='function') return;
  const built = palmStockRows(PALM.series.stocks||{});
  drawSeasonalChart(box, {
    rows: built.rows,
    unit: 'thousand tonnes',
    label: 'Palm oil closing stocks',
    decimals: 3,
    tipId: 'palm-tip',
    guideId: 'palm-guide'
  });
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
  if(comm==='Vegoils') drawPalmStocks();
  if(typeof bindFlowPanels==='function') bindFlowPanels(box);
}
if(typeof module!=='undefined' && module.exports){
  module.exports = {deskCompareRows:deskCompareRows, deskWeekOn:deskWeekOn, deskWeekIndex:deskWeekIndex};
}
