/* Processing tables: NASS crush, EIA ethanol, flour milling.
   Figures are the published ones. A dash is a month the report did not print. */
let CROP_PROGRESS = null;
let processingState = 'idle';

function deskLoad(){
  if(processingState === 'loading' || processingState === 'ready' || processingState === 'failed') return;
  processingState = 'loading';
  Promise.all([
    fetch('data/processing.json').then(r=>r.ok?r.json():null).catch(()=>null),
    fetch('data/crop_progress.json').then(r=>r.ok?r.json():null).catch(()=>null)
  ]).then(pair=>{
    PROCESSING = pair[0];
    CROP_PROGRESS = pair[1];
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
  if(soy && (comm==='Soybeans' || comm==='Vegoils' || comm==='Meal')){
    const want = {
      Soybeans: ['Soybeans crushed'],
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
  if(comm==='Corn' && PROCESSING.ethanol){
    const e = PROCESSING.ethanol;
    const p = e.production || {};
    const s = e.stocks || {};
    const g = e.implied_grind;
    const weights = [2.2, 1.1, 1.1, 0.9, 1.1, 0.9, 1.1];
    let html = `<table class="term-table bal-table">${fitColgroup(weights)}<thead><tr>`;
    html += `<th style="text-align:left">Item</th><th>Latest</th><th>Prior week</th><th title="Change from the published prior week">w/w</th><th>Year ago</th><th title="Change from the published week 52 weeks earlier">y/y</th><th title="Average of the last four published weeks">4-wk</th></tr></thead><tbody>`;
    function eiaRow(label, unit, rec, dec){
      if(!rec) return `<tr><td>${escHtml(label)}</td><td colspan="6">${na()}</td></tr>`;
      return `<tr><td title="${escAttr(unit)}">${escHtml(label)}</td>`
        + `<td class="latest" title="${escAttr(rec.week||'')}">${deskNum(rec.value, dec)}</td>`
        + `<td title="${escAttr(rec.prior_week||'')}">${deskNum(rec.prior, dec)}</td>`
        + `<td class="${chgClass(rec.wow, dec)}">${deskNum(rec.wow, dec)}</td>`
        + `<td title="${escAttr(rec.year_ago_week||'')}">${deskNum(rec.year_ago, dec)}</td>`
        + `<td class="${chgClass(rec.yoy, dec)}">${deskNum(rec.yoy, dec)}</td>`
        + `<td>${deskNum(rec.avg4, dec)}</td></tr>`;
    }
    html += eiaRow('Fuel ethanol production', e.production_unit, p, 0);
    html += eiaRow('Fuel ethanol stocks', e.stocks_unit, s, 0);
    if(g){
      html += `<tr><td title="${escAttr(g.note)}">Implied corn grind, million bu</td>`
        + `<td class="latest">${deskNum(g.week_million_bu, 1)}</td>`
        + `<td>${na()}</td><td>${na()}</td><td>${na()}</td><td>${na()}</td>`
        + `<td title="${escAttr(g.note)}">${deskNum(g.avg4_million_bu, 1)}</td></tr>`;
    } else {
      html += `<tr><td title="Not available">Implied corn grind</td><td colspan="6">${na()}</td></tr>`;
    }
    html += `</tbody></table>`;
    const lines = [
      'EIA Weekly Petroleum Status Report.',
      'Production is thousand barrels per day. Stocks are thousand barrels.',
      'Release '+(e.release||'—')+'. Week of '+(p.week||'—')+'.',
      'w/w and y/y are the change between published weeks. The 4-week average is the last four published production or stock figures.',
      g ? g.note : 'Implied corn grind is not available.',
      g ? ('Factor '+Number(g.gallons_per_bushel).toFixed(2)+' gallons per bushel, from '+g.basis_month+'.') : '',
      e.production_url
    ];
    blocks.push(`<div class="sec-hdr"><span>Ethanol</span><span class="sec-asof">${escHtml(p.week||'')}</span></div>`);
    blocks.push(deskPanel('EIA weekly ethanol', deskDay(e.release), lines, html, false));
    const alcohol = PROCESSING.corn_alcohol;
    if(alcohol && alcohol.rows && alcohol.rows.length){
      const alines = [
        alcohol.source,
        'Release '+(alcohol.release||'—')+'.',
        'Corn consumed for fuel alcohol. Marketing year September to August.',
        'Pace is set against the WASDE ethanol and by-products line ('+wasdeLine+', '+deskNum(wasde.ethanol_m_bu, 0)+' million bushels).',
        'NASS fuel alcohol and the WASDE ethanol line are published separately.',
        alcohol.url||''
      ];
      blocks.push(deskPanel('NASS corn for fuel alcohol', deskDay(alcohol.release), alines, deskFlowTable(alcohol.rows, false), false));
    }
  }
  if(comm==='Wheat' && PROCESSING.flour && PROCESSING.flour.rows){
    const f = PROCESSING.flour;
    const lines = [
      f.source,
      'Release '+(f.release||'—')+'.',
      'Quarterly all-wheat grind and flour production, United States.',
      'Marketing-year sum is June to May and leaves out April to June, which crosses 1 June.',
      'No WASDE flour-grind forecast is published, so there is no pace column value.',
      f.url||''
    ];
    const q = f.rows[0] ? deskQuarter(f.rows[0].latest_period) : '';
    blocks.push(`<div class="sec-hdr"><span>Flour milling</span><span class="sec-asof">${escHtml(q)}</span></div>`);
    blocks.push(deskPanel('NASS flour milling', deskDay(f.release), lines, deskFlowTable(f.rows, true), false));
  }
  return blocks.join('');
}

function deskPctLevel(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  return n.toLocaleString(undefined, {minimumFractionDigits:1, maximumFractionDigits:1})+'%';
}

function progressIsCondition(item){
  return /good to excellent/i.test(item||'');
}
const PROGRESS_CROP = {Corn:0, Soybeans:1, Wheat:2, 'Soft wheat':3, Durum:4, 'Winter barley':5, Cotton:6};
const PROGRESS_STAGE = {Planted:0, 'Planted, 1st crop':1, Emerged:2, Tillering:3, Harvested:4};
function progressSort(a, b){
  const ca = PROGRESS_CROP[a.crop], cb = PROGRESS_CROP[b.crop];
  const c = (ca==null?50:ca) - (cb==null?50:cb);
  if(c) return c;
  const sa = PROGRESS_STAGE[a.item], sb = PROGRESS_STAGE[b.item];
  const s = (sa==null?20:sa) - (sb==null?20:sb);
  if(s) return s;
  return String(a.item).localeCompare(String(b.item));
}
function progressDataRows(list){
  let html = '';
  list.slice().sort(progressSort).forEach(row=>{
    const tip = [row.source, row.note, row.scope, row.avg_note].filter(Boolean).join(' ');
    html += `<tr class="prog-row"><td title="${escAttr(tip)}">${escHtml(row.crop+' '+row.item)}</td>`;
    html += `<td title="${escAttr(row.week||'')}">${escHtml(deskDay(row.week))}</td>`;
    html += `<td class="latest">${deskPctLevel(row.current)}</td>`;
    html += `<td>${deskPctLevel(row.prev_week)}</td>`;
    html += `<td>${deskPctLevel(row.last_year)}</td>`;
    html += `<td title="${escAttr(row.avg_note||'')}">${deskPctLevel(row.avg5)}</td></tr>`;
  });
  return html;
}

function renderProgress(comm){
  const crops = {Corn:['Corn'], Soybeans:['Soybeans'], Wheat:['Wheat','Soft wheat','Durum','Winter barley'], Cotton:['Cotton']}[comm];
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
  const weights = [2.6, 1.15, 1, 1, 1, 0.9];
  const cols = weights.length;
  let table = `<table class="term-table bal-table">${fitColgroup(weights)}<thead><tr>`;
  table += `<th style="text-align:left">Item</th><th>Week</th><th>Latest</th><th title="Previous published week">Wk ago</th><th>Year ago</th><th title="Printed five-year average, where the report publishes one">5-yr</th></tr></thead><tbody>`;
  const groups = [];
  const seenOrigin = {};
  rows.forEach(row=>{
    if(seenOrigin[row.origin]==null){
      seenOrigin[row.origin] = groups.length;
      groups.push({origin: row.origin, rows: []});
    }
    groups[seenOrigin[row.origin]].rows.push(row);
  });
  groups.forEach((group, i)=>{
    if(i) table += `<tr class="prog-gap"><td colspan="${cols}"></td></tr>`;
    table += `<tr class="row-section prog-country"><td colspan="${cols}">${escHtml(group.origin)}</td></tr>`;
    const progress = group.rows.filter(r=>!progressIsCondition(r.item));
    const condition = group.rows.filter(r=>progressIsCondition(r.item));
    if(progress.length){
      table += `<tr class="prog-sub"><td colspan="${cols}">Progress</td></tr>`;
      table += progressDataRows(progress);
    }
    if(condition.length){
      table += `<tr class="prog-sub"><td colspan="${cols}">Condition</td></tr>`;
      table += progressDataRows(condition);
    }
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

function renderDesk(comm){
  const box = document.getElementById('comm-desk');
  if(!box) return;
  const show = comm==='Soybeans' || comm==='Vegoils' || comm==='Meal' || comm==='Corn' || comm==='Wheat' || comm==='Cotton';
  if(!show){ box.innerHTML = ''; return; }
  if(processingState!=='ready'){
    box.innerHTML = renderProcessing(comm) + renderProgress(comm);
    deskLoad();
    return;
  }
  box.innerHTML = renderProcessing(comm) + renderProgress(comm);
}
