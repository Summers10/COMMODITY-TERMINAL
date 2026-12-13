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
function deskRunTable(points, header, startMonth, weekly, valueTitle){
  const dated = (points||[]).filter(p=>p && p.period);
  if(!dated.length) return '';
  const latest = dated.map(p=>p.period).sort().pop();
  const start = marketingStart(latest, startMonth);
  const endYear = +start.slice(0,4)+1;
  const end = endYear+'-'+start.slice(5,7);
  let inYear = dated.filter(p=>{
    const key = weekly ? p.period.slice(0,7) : p.period;
    return key>=start && key<end;
  });
  if(!weekly){
    const by = {};
    inYear.forEach(p=>{ if(p.period) by[p.period]=p.value; });
    const slots = [];
    let y = +start.slice(0,4), m = +start.slice(5,7);
    const endKey = String(latest).slice(0,7);
    while(slots.length<18){
      const key = y+'-'+String(m).padStart(2,'0');
      slots.push({period:key, value: by[key]==null ? null : by[key]});
      if(key===endKey) break;
      m += 1;
      if(m===13){ m = 1; y += 1; }
    }
    inYear = slots;
  }
  inYear.sort((a,b)=>a.period<b.period?-1:1);
  let gap = false;
  let run = 0;
  const rows = inYear.map(p=>{
    if(p.value==null || gap){ gap = true; return {period:p.period, value:p.value, ytd:null}; }
    run += Number(p.value);
    return {period:p.period, value:Number(p.value), ytd:run};
  }).reverse();
  let html = `<table class="term-table exp-table">${fitColgroup([1.4,1,1.2])}<thead><tr>`;
  html += `<th>${header}</th><th>Million bu</th><th title="Sum of published periods so far this marketing year. A missing period stops the sum.">MY cumulative</th></tr></thead><tbody>`;
  rows.forEach((r,k)=>{
    const label = weekly ? deskDay(r.period) : deskPeriod(r.period);
    html += `<tr class="${k===0?'exp-latest':''}"><td>${escHtml(label)}</td>`;
    html += `<td title="${escAttr(r.value==null?'Not available':(valueTitle||''))}">${r.value==null?na():deskNum(r.value,1)}</td>`;
    html += `<td title="${escAttr(r.ytd==null?'Not available':'Marketing-year cumulative, million bushels.')}">${r.ytd==null?na():deskNum(r.ytd,1)}</td></tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function deskPanel(title, asof, sourceLines, inner, stale){
  const sub = asof ? `<span class="sec-asof">${escHtml(asof)}</span>` : '';
  const prov = (typeof provMark==='function') ? provMark(sourceLines, stale) : '';
  return `<div class="panel"><div class="panel-hdr"><span class="panel-title">${escHtml(title)}</span>${sub}${prov}</div><div class="tbl-wrap">${inner}</div></div>`;
}

function renderProcessing(comm){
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
        crush.unit_note||'',
        soy.url||''
      ];
      blocks.push(`<div class="sec-hdr"><span>Crush</span><span class="sec-asof">${escHtml(deskPeriod(crush.latest_period))}</span></div>`);
      blocks.push(deskPanel('Soybeans crushed', deskDay(soy.release), lines, table, false));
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
        ethanol.production_url||''
      ];
      blocks.push(`<div class="sec-hdr"><span>Fuel alcohol</span><span class="sec-asof">${escHtml(deskDay((ethanol.production||{}).week))}</span></div>`);
      blocks.push(deskPanel('Weekly, converted', deskDay(ethanol.release), lines, weekly, false));
    }
    const monthly = row && deskRunTable(row.months, 'Month', 9, false, row.unit_note||'');
    if(monthly){
      const alines = [
        alcohol.source,
        'Release '+(alcohol.release||'—')+'.',
        'NASS monthly corn consumed for fuel alcohol. Current marketing year only, September to August.',
        'Newest month first. MY cumulative adds the published months from September.',
        row.unit_note||'',
        alcohol.url||''
      ];
      if(!weekly) blocks.push(`<div class="sec-hdr"><span>Fuel alcohol</span><span class="sec-asof">${escHtml(deskPeriod(row.latest_period))}</span></div>`);
      blocks.push(deskPanel('NASS monthly', deskDay(alcohol.release), alines, monthly, false));
    }
  }
  return blocks.join('');
}

function deskPctLevel(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  return n.toLocaleString(undefined, {minimumFractionDigits:1, maximumFractionDigits:1})+'%';
}

function renderProgress(comm){
  const crops = {Corn:['Corn'], Soybeans:['Soybeans'], Wheat:['Wheat','Soft wheat'], Cotton:['Cotton'], 'Rapeseed/Canola':['Rapeseed','Canola']}[comm];
  if(!crops) return '';
  if(!CROP_PROGRESS || !CROP_PROGRESS.origins){
    return processingState==='ready' ? '' : `<div class="sec-hdr"><span>Crop progress</span></div><p class="legend-line">${processingState==='failed'?na():'Loading…'}</p>`;
  }
  const rows = [];
  CROP_PROGRESS.origins.forEach(origin=>{
    (origin.rows||[]).forEach(row=>{
      if(crops.indexOf(row.crop)<0) return;
      rows.push(Object.assign({source: origin.source, release: origin.release, season_over: origin.season_over, url: origin.url}, row));
    });
  });
  if(!rows.length) return '';
  const weeks = rows.map(r=>r.week).filter(Boolean).sort();
  const asof = weeks.length ? deskDay(weeks[weeks.length-1]) : '';
  const over = rows.length>0 && rows.every(r=>r.season_over);
  const nassOver = rows.some(r=>r.origin==='United States' && r.season_over);
  let html = `<div class="sec-hdr"><span>Crop progress</span><span class="sec-asof">${over?'Last report ':''}${escHtml(asof)}</span></div>`;
  const weights = [1.5, 2.2, 1.15, 1, 1, 1, 0.9];
  let table = `<table class="term-table bal-table">${fitColgroup(weights)}<thead><tr>`;
  table += `<th style="text-align:left">Origin</th><th style="text-align:left">Item</th><th>Week</th><th>Latest</th><th title="Previous published week">Wk ago</th><th>Year ago</th><th title="Printed five-year average, where the report publishes one">5-yr</th></tr></thead><tbody>`;
  rows.forEach(row=>{
    const tip = [row.source, row.note, row.scope, row.avg_note].filter(Boolean).join(' ');
    table += `<tr><td style="text-align:left">${escHtml(row.origin)}</td><td style="text-align:left" title="${escAttr(tip)}">${escHtml(row.crop+' '+row.item)}</td>`;
    table += `<td title="${escAttr(row.week||'')}">${escHtml(deskDay(row.week))}</td>`;
    table += `<td class="latest">${deskPctLevel(row.current)}</td>`;
    table += `<td>${deskPctLevel(row.prev_week)}</td>`;
    table += `<td>${deskPctLevel(row.last_year)}</td>`;
    table += `<td title="${escAttr(row.avg_note||'')}">${deskPctLevel(row.avg5)}</td></tr>`;
  });
  table += `</tbody></table>`;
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
  html += deskPanel('Conditions and progress', asof, lines, table, false);
  return html;
}

function renderYield(comm){
  if(!YIELD_MODEL || !YIELD_MODEL.rows) return '';
  const rows = YIELD_MODEL.rows.filter(r=>r.commodity===comm);
  if(!rows.length) return '';
  let html = `<div class="sec-hdr" title="${escAttr(YIELD_MODEL.note||'')}"><span>Yield model</span><span class="sec-asof">model</span></div>`;
  const reports = comm==='Rapeseed/Canola';
  const weights = reports ? [1.4, 0.85, 0.75, 1.05, 0.85, 0.7, 1.05] : [1.6, 1, 1, 1, 1, 1.3];
  let table = `<table class="term-table bal-table">${fitColgroup(weights)}<thead><tr>`;
  table += `<th style="text-align:left">Origin</th><th title="Trend yield. USDA's May weather-adjusted trend where that sentence is published, otherwise a linear trend on the last 20 published yields.">Trend</th>`;
  table += `<th title="Condition-adjusted model yield. Blank when fewer than 7 same-week ratings were read.">Model</th>`;
  if(reports) table += `<th title="Provincial crop-report canola yield, weighted by StatCan harvested area when more than one province printed a figure.">Crop reports</th>`;
  table += `<th title="The department's latest published yield.">Official</th><th>vs off.</th>`;
  table += `<th title="Model or trend yield times the published harvested area.">Implied</th></tr></thead><tbody>`;
  rows.forEach(row=>{
    const dec = row.unit==='t/ha' ? 2 : 1;
    let trendTip = row.trend_source || '';
    if(row.trend_t_ha!=null) trendTip = 'Converted from '+Number(row.trend_t_ha).toFixed(2)+' t/ha. '+trendTip;
    if(row.trend_fit){
      const linear = 'R² '+row.trend_fit.r2+' on '+row.trend_fit.n+' years, '+row.trend_fit.from_year+'–'+row.trend_fit.to_year+'.';
      trendTip = row.trend_kind==='usda_weather_adjusted'
        ? trendTip+'. The linear trend on those years is not the base. '+linear
        : (trendTip+' '+linear).trim();
    }
    const modelTip = row.fit ? (row.fit.method+' n='+row.fit.n+', R² '+row.fit.r2+'. Week '+row.condition_week+'.') : 'Not enough same-week ratings to fit a condition adjustment.';
    const basis = row.model_yield!=null ? 'Model' : 'Trend';
    let offTip = row.official_source || 'Not available';
    if(row.official_converted && row.official_t_ha!=null) offTip = 'Converted from '+Number(row.official_t_ha).toFixed(2)+' t/ha. '+offTip;
    const impliedTip = row.implied_production==null ? 'Not available'
      : basis+' yield times '+(row.harvested_area==null?'':row.harvested_area+' ')+(row.area_unit||'')+'. '+(row.area_source?row.area_source+' ':'')+(row.production_unit||'')+'. Model estimate.';
    table += `<tr><td style="text-align:left" title="${escAttr(row.unit)}">${escHtml(row.country)}</td>`;
    table += `<td title="${escAttr(trendTip)}">${deskNum(row.trend_yield, dec)}</td>`;
    table += `<td title="${escAttr(modelTip)}">${deskNum(row.model_yield, dec)}</td>`;
    if(reports){
      const reportTip = row.crop_report_yield_bu_ac==null ? 'Not available' : (row.crop_report_note || 'Calculated.');
      table += `<td title="${escAttr(reportTip)}">${row.crop_report_yield_bu_ac==null?na():deskNum(row.crop_report_yield_bu_ac, dec)}</td>`;
    }
    table += `<td title="${escAttr(offTip)}">${deskNum(row.official_yield, dec)}</td>`;
    table += `<td class="${chgClass(row.difference, dec)}" title="${escAttr(basis+' yield minus the official yield.')}">${deskNum(row.difference, dec)}</td>`;
    table += `<td title="${escAttr(impliedTip)}">${deskNum(row.implied_production, 0)}</td></tr>`;
  });
  table += `</tbody></table>`;
  html += deskPanel('Yield', '', [
    YIELD_MODEL.note||'',
    'A dash means that input is missing or the fit was not made.'
  ], table, false);
  return html;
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
  const stocks = PALM.series.stocks||{};
  const years = [...new Set(Object.keys(stocks).map(p=>p.slice(0,4)))].sort().slice(-4);
  let chart = '';
  if(years.length){
    const w = 360, h = 88, pad = 4;
    const vals = Object.values(stocks);
    const max = Math.max.apply(null, vals);
    const min = Math.min.apply(null, vals);
    const span = (max-min)||1;
    chart = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="88" role="img" aria-label="Palm oil stocks by month">`;
    years.forEach((year, yi)=>{
      let d = '';
      for(let mo=1; mo<=12; mo++){
        const v = stocks[year+'-'+String(mo).padStart(2,'0')];
        if(v==null) continue;
        const x = pad + (mo-1)*(w-pad*2)/11;
        const yv = h-pad - (v-min)/span*(h-pad*2);
        d += (d?'L':'M')+x.toFixed(1)+' '+yv.toFixed(1);
      }
      const colour = ['#8a847c','#c4a574','#b83838','#f5a623'][yi]||'#f5a623';
      chart += `<path d="${d}" fill="none" stroke="${colour}" stroke-width="1.5"/>`;
    });
    chart += `</svg><p class="legend-line">Closing stocks by month, ${escHtml(years.join(', '))}. Tonnes, MPOB.</p>`;
  }
  return `<div class="sec-hdr"><span>Palm oil</span><span class="sec-asof">${escHtml(deskPeriod(latest))}</span></div>`
    + deskPanel('MPOB Malaysia', deskDay(PALM.fetched_at), [
      PALM.source||'Malaysian Palm Oil Board',
      'Tonnes, as published. '+(PALM.note||''),
      PALM.url||''
    ], table+chart, false);
}

function renderDesk(comm){
  const box = document.getElementById('comm-desk');
  if(!box) return;
  const show = comm==='Soybeans' || comm==='Vegoils' || comm==='Meal' || comm==='Corn' || comm==='Wheat' || comm==='Cotton' || comm==='Rapeseed/Canola';
  if(!show){ box.innerHTML = ''; return; }
  if(processingState!=='ready'){
    box.innerHTML = (comm==='Vegoils'?renderPalm():'') + renderProcessing(comm) + renderProgress(comm) + renderYield(comm);
    deskLoad();
    return;
  }
  box.innerHTML = (comm==='Vegoils'?renderPalm():'') + renderProcessing(comm) + renderProgress(comm) + renderYield(comm);
}
