/* Spreads page. SETTLE when the snapshot has it, otherwise LAST.
   A missing change or history point is a dash. Nothing is filled in. */
let SPREADS = null;
let spreadsMarket = 'canola';
let spreadsChartId = null;

const SPREAD_ORDER = ['canola','corn','soybeans','chicago_wheat','kc_wheat','minneapolis_wheat','soybean_meal','soybean_oil','oats','sugar','cotton','coffee','cocoa','wti','natural_gas','rbob','ulsd','live_cattle','lean_hogs','feeder_cattle'];
/* Restore the canola spread chart by setting this to true. The draw logic stays in drawSpreadChart. */
const SHOW_CANOLA_SPREAD_CHART = false;
/* Desktop split chart is one size for every commodity: canola calendar table plus its section header. */
const SPREADS_CURVE_DESKTOP = {w: 580, h: 345};
const SPREAD_SHORT = {
  canola: 'Canola',
  corn: 'Corn',
  soybeans: 'Soybeans',
  chicago_wheat: 'Chicago',
  kc_wheat: 'KC Wheat',
  minneapolis_wheat: 'Mpls',
  soybean_meal: 'Meal',
  soybean_oil: 'Oil',
  oats: 'Oats',
  sugar: 'Sugar',
  cotton: 'Cotton',
  coffee: 'Coffee',
  cocoa: 'Cocoa',
  wti: 'WTI',
  natural_gas: 'Nat Gas',
  rbob: 'RBOB',
  ulsd: 'ULSD',
  live_cattle: 'Live Cattle',
  lean_hogs: 'Lean Hogs',
  feeder_cattle: 'Feeder Cattle'
};

function spreadsDay(iso){
  if(!iso) return '';
  const d = typeof parseAnyDate==='function' ? parseAnyDate(iso) : null;
  if(d && typeof fmtCaDate==='function') return fmtCaDate(d);
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso));
  if(!m) return String(iso);
  const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  return Number(m[3])+' '+months[Number(m[2])-1]+' '+m[1];
}
function spreadsDigits(market){
  return market && market.decimals!=null ? Number(market.decimals) : 2;
}
function spreadsNum(v, d){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  const digits = d==null ? 2 : d;
  return n.toFixed(digits);
}
function spreadsChg(v, d){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  const digits = d==null ? 2 : d;
  const t = (n>0?'+':'') + n.toFixed(digits);
  return t;
}
function spreadsChgClass(v){
  if(v===null || v===undefined || isNaN(v) || Number(v)===0) return '';
  return Number(v)>0 ? 'up' : 'dn';
}
function spreadsChangeTip(row, kind){
  const value = kind==='week' ? row.week_change : row.day_change;
  if(value===null || value===undefined || isNaN(value)) return 'Not available';
  const start = kind==='week' ? row.week_change_from : row.day_change_from;
  const end = kind==='week' ? row.week_change_to : row.day_change_to;
  if(start && end) return 'Change from '+spreadsDay(start)+' to '+spreadsDay(end)+'.';
  return row.change_source || 'Not available';
}
function carryMeasure(row){
  if(row && row.carry_pct!=null && !isNaN(row.carry_pct)) return Number(row.carry_pct);
  if(row && row.pct_carry!=null && !isNaN(row.pct_carry)) return -Number(row.pct_carry);
  return null;
}
function carryBoxClass(row){
  const carry = carryMeasure(row);
  if(carry===null) return '';
  if(carry>=70) return 'spreads-carry-box spreads-carry-high';
  if(carry<=30) return 'spreads-carry-box spreads-carry-low';
  return '';
}
function spreadsMarketDoc(){
  return SPREADS && SPREADS.markets && SPREADS.markets[spreadsMarket];
}
function spreadsHasCarry(market){
  return !!(market && market.storage && market.storage.rate!=null);
}
function spreadsGrabClock(iso){
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})/.exec(String(iso||''));
  if(!m) return '';
  return m[2]+':'+m[3]+' UTC';
}
function spreadsWhen(market){
  if(!market || !market.snapshot_date) return '';
  const day = spreadsDay(market.snapshot_date);
  if(market.snapshot_time && market.snapshot_zone) return day+', '+market.snapshot_time+' '+market.snapshot_zone;
  const grab = spreadsGrabClock(market.grabbed_at || (SPREADS && SPREADS.updated));
  if(grab) return day+', '+grab;
  return day;
}
function spreadsAsof(market){
  if(!market) return '';
  const bits = [];
  const when = spreadsWhen(market);
  if(when) bits.push(when);
  if(market.price_field) bits.push(market.price_field);
  return bits.join(' · ');
}
const STORAGE_SOURCE = {
  canola: 'ICE delivery fee schedule',
  corn: 'CBOT rule 10108',
  soybeans: 'CBOT rule 11108',
  chicago_wheat: 'CME SER 9879',
  kc_wheat: 'CME SER 9879',
  minneapolis_wheat: 'CME SER 9809',
  soybean_meal: 'CBOT rule 13108',
  soybean_oil: 'CBOT rule 12108',
  oats: 'CBOT rule 15108'
};
function spreadsProv(market){
  if(!spreadsHasCarry(market)) return ['Spread is nearby minus deferred.'];
  const interest = SPREADS && SPREADS.interest && SPREADS.interest[market.interest_key];
  const store = market.storage || {};
  const storage = store.rate!=null ? store.rate+' '+spreadsRateUnit(store.unit) : 'not available';
  const source = STORAGE_SOURCE[market.id] || 'not available';
  const rate = interest && interest.rate!=null ? interest.rate+'%' : 'not available';
  const rateSource = market.interest_key==='boc_prime' ? 'Bank of Canada prime' : 'SOFR';
  const asOf = interest && interest.as_of ? ', as of '+spreadsDay(interest.as_of) : '';
  return [
    'Storage '+storage+' ('+source+').',
    'Interest '+rate+' ('+rateSource+')'+asOf+'.',
    'Full carry = storage per day × days + nearby price × interest × days / 365.',
    'Days run from the first delivery day of the nearby contract to the first delivery day of the deferred contract. Once the nearby is in delivery, days count from the snapshot date to the first delivery day of the deferred contract.',
    'Spread is nearby minus deferred.'
  ];
}
function spreadsToggle(){
  return `<div class="toggle" id="spreads-toggle">${SPREAD_ORDER.map(id=>{
    const on = id===spreadsMarket ? ' active' : '';
    return `<button type="button" class="tbtn${on}" data-m="${id}">${SPREAD_SHORT[id]}</button>`;
  }).join('')}</div>`;
}
const CARRY_NOTE = 'Green is 30% of full carry or lower, including inverted. Red is 70% or higher.';
function carryDaysTip(row){
  const start = spreadsDay(row.start_date);
  const end = spreadsDay(row.end_date);
  return [
    'Start date: '+(start || 'not available')+'.',
    'End date: '+(end || 'not available')+'.',
    'Day count: '+(row.days==null ? 'not available' : row.days)+'.',
    'Once the nearby is in delivery, days count from the snapshot date to the first delivery day of the deferred contract.'
  ];
}
function spreadDayTip(row, text, extraClass){
  const items = carryDaysTip(row).map(t=>`<li>${escHtml(t)}</li>`).join('');
  return `<span class="spreads-daytip${extraClass||''}" tabindex="0">${text}<span class="prov-card" role="tooltip"><ul>${items}</ul></span></span>`;
}
function spreadTable(market, kind, title, limit, opts){
  let rows = (market.spreads||[]).filter(r=>r.kind===kind);
  if(limit!=null) rows = rows.slice(0, limit);
  const carry = spreadsHasCarry(market);
  const digits = spreadsDigits(market);
  const cols = carry ? 7 : 5;
  const selectable = !opts || opts.select !== false;
  let html = carry
    ? `<table class="term-table bal-table spreads-table"><thead><tr><th>Spread</th><th>Value</th><th>Day</th><th>Week</th><th>Full carry</th><th>% carry ${provMark([CARRY_NOTE], null, '')}</th><th>Per month</th></tr></thead><tbody>`
    : `<table class="term-table bal-table spreads-table spreads-price"><thead><tr><th>Spread</th><th>Value</th><th>Day</th><th>Week</th><th>Per month</th></tr></thead><tbody>`;
  if(!rows.length){
    html += `<tr><td colspan="${cols}">${na()}</td></tr>`;
  }
  rows.forEach((row,i)=>{
    if(row.old_to_new){
      html += `<tr class="spreads-crop-div"><td colspan="${cols}"></td></tr>`;
    }
    const sel = selectable && spreadsChartId===row.id ? ' spreads-sel' : '';
    html += `<tr class="spreads-row${sel}${i%2?' row-alt':''}" data-spread="${escAttr(row.id)}" tabindex="0">`;
    const spreadLabel = escHtml(row.near)+'−'+escHtml(row.far);
    const valueLabel = spreadsNum(row.value, digits);
    if(carry && row.start_date && row.end_date && row.days!=null){
      html += `<td>${spreadDayTip(row, spreadLabel)}</td>`;
      html += `<td class="latest">${spreadDayTip(row, valueLabel, ' spreads-daytip-value')}</td>`;
    } else {
      html += `<td>${spreadLabel}</td>`;
      html += `<td class="latest">${valueLabel}</td>`;
    }
    html += `<td title="${escAttr(spreadsChangeTip(row, 'day'))}">${spreadsChg(row.day_change, digits)}</td>`;
    html += `<td title="${escAttr(spreadsChangeTip(row, 'week'))}">${spreadsChg(row.week_change, digits)}</td>`;
    if(carry){
      html += `<td>${row.full_carry==null?na():spreadsNum(-Math.abs(Number(row.full_carry)))}</td>`;
      const carryPct = carryMeasure(row);
      html += `<td class="${carryBoxClass(row)}">${carryPct==null?na():spreadsNum(carryPct,1)+'%'}</td>`;
    }
    html += `<td>${spreadsNum(row.carry_per_month, digits)}</td>`;
    html += `</tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function drawSpreadChart(box, market){
  if(!box) return;
  const rows = market.spreads || [];
  if(!spreadsChartId || !rows.some(r=>r.id===spreadsChartId)){
    spreadsChartId = rows[0] ? rows[0].id : null;
  }
  const pts = ((market.spread_history||{})[spreadsChartId] || []).filter(p=>p && p.value!=null);
  let html = `<div class="cftc-chart-hdr"><div class="cftc-chart-title"><span class="cftc-chart-name">${escHtml(market.label)} ${escHtml(spreadsChartId||'')} <small>${escHtml(market.unit)} · nearby minus deferred</small></span></div>`;
  if(rows.length){
    html += `<div class="toggle" id="spreads-chart-toggle">${rows.slice(0,8).map(r=>`<button type="button" class="tbtn${r.id===spreadsChartId?' active':''}" data-spread="${escAttr(r.id)}">${escHtml(r.near)}−${escHtml(r.far)}</button>`).join('')}</div>`;
  }
  html += `</div>`;
  if(pts.length < 2){
    box.innerHTML = html + `<div class="legend-line">${na()} Not enough history to chart.</div>`;
    return;
  }
  let lo = pts[0].value, hi = pts[0].value;
  pts.forEach(p=>{ lo = Math.min(lo, p.value); hi = Math.max(hi, p.value); });
  const pad = (hi-lo)*0.08 || 1; lo -= pad; hi += pad;
  const W = 1300, H = 280, M = {l:64, r:24, t:16, b:36};
  const plotW = W-M.l-M.r, plotH = H-M.t-M.b;
  const x = i => M.l + (pts.length===1 ? plotW/2 : i/(pts.length-1)*plotW);
  const y = v => M.t + (hi-v)/(hi-lo)*plotH;
  const line = pts.map((p,i)=>`${i?'L':'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
  const ticks = 4;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escAttr(market.label+' '+spreadsChartId+' spread')}">`;
  for(let i=0;i<=ticks;i++){
    const v = lo + (hi-lo)*i/ticks;
    const yy = y(v);
    svg += `<line x1="${M.l}" x2="${W-M.r}" y1="${yy}" y2="${yy}" stroke="var(--border)" />`;
    svg += `<text x="${M.l-8}" y="${yy+4}" text-anchor="end" fill="var(--text3)" font-size="12">${v.toFixed(1)}</text>`;
  }
  svg += `<path d="${line}" fill="none" stroke="var(--amber)" stroke-width="2.2"/>`;
  svg += `<text x="${M.l}" y="${H-10}" fill="var(--text3)" font-size="12">${escHtml(spreadsDay(pts[0].date))}</text>`;
  svg += `<text x="${W-M.r}" y="${H-10}" text-anchor="end" fill="var(--text3)" font-size="12">${escHtml(spreadsDay(pts[pts.length-1].date))}</text>`;
  svg += `</svg>`;
  box.innerHTML = html + `<div class="flow-chart" id="spreads-chart">${svg}</div>`;
}
function curveNote(market){
  const missing = ((market.curves||{}).missing || []).filter(Boolean);
  if(!missing.length) return '';
  const names = missing.map(label=>String(label).replace(/ ago$/, ''));
  const text = names.length===1 ? missing[0] : names.slice(0, -1).join(', ')+' and '+missing[missing.length-1];
  return text+' not available yet.';
}
function curveContracts(market){
  const contracts = market.contracts || [];
  const snap = /^(\d{4})-(\d{2})/.exec(String(market.snapshot_date || ''));
  if(!snap) return contracts;
  const snapIndex = Number(snap[1]) * 12 + Number(snap[2]);
  return contracts.filter(c => (Number(c.year) * 12 + Number(c.month) - snapIndex) <= 24);
}
function curveFront(contracts, prices){
  for(const contract of contracts){
    const price = prices[contract.key];
    if(price!=null && !isNaN(price)) return {contract, price: Number(price)};
  }
  return null;
}
function curveShape(contracts, curve){
  const prices = (curve && curve.prices) || {};
  const front = curveFront(contracts, prices);
  if(!front) return null;
  const chartFront = contracts[0];
  const shifted = !chartFront || front.contract.key !== chartFront.key;
  const points = contracts.map(contract=>{
    const price = prices[contract.key];
    if(price==null || isNaN(price)) return null;
    return Number(price) - front.price;
  });
  return {front, shifted, points};
}
function curveLegend(label, shape, market){
  const digits = spreadsHasCarry(market) ? 1 : spreadsDigits(market);
  const price = shape.front.price.toFixed(digits);
  if(shape.shifted) return `${label}, front ${shape.front.contract.label} ${price}`;
  return `${label}, front ${price}`;
}
function drawCurveChart(box, market, size){
  if(!box) return;
  const contracts = curveContracts(market);
  const curves = market.curves || {};
  const series = [
    ['today', 'Today', 'var(--amber)', curves.today],
    ['week', '1 week ago', 'var(--text)', curves.week],
    ['month', '1 month ago', 'var(--text2)', curves.month],
    ['year', '1 year ago', 'var(--ref-color)', curves.year],
  ].map(item=>{
    const shape = item[3] ? curveShape(contracts, item[3]) : null;
    return shape ? item.concat([shape]) : null;
  }).filter(Boolean);
  const note = curveNote(market);
  let html = `<div class="cftc-chart-hdr"><div class="cftc-chart-title"><span class="cftc-chart-name">${escHtml(market.label)} forward curve <small>${escHtml(market.unit)}</small></span>${note ? provMark([note], null, '') : ''}</div>`;
  html += `<div class="cftc-legend">${series.map(item=>`<span><i class="lg-line" style="border-top-color:${item[2]}"></i>${escHtml(curveLegend(item[1], item[4], market))}</span>`).join('')}</div>`;
  html += `</div>`;
  const values = [];
  series.forEach(item=>item[4].points.forEach(v=>{ if(v!=null) values.push(v); }));
  if(contracts.length < 2 || values.length < 2){
    box.innerHTML = html + `<div class="legend-line">${na()} Not enough prices to chart.</div>`;
    return;
  }
  let lo = Math.min(...values), hi = Math.max(...values);
  const pad = (hi-lo)*0.08 || 1; lo -= pad; hi += pad;
  const split = size ? true : spreadsDesktopSplit();
  const W = size && size.w ? size.w : (split ? SPREADS_CURVE_DESKTOP.w : 1300);
  const H = size && size.h ? size.h : (split ? SPREADS_CURVE_DESKTOP.h : 384);
  const tight = !!(size && H < 180);
  const M = split ? (tight ? {l:70, r:20, t:10, b:28} : {l:78, r:28, t:16, b:40}) : {l:78, r:24, t:18, b:50};
  const plotW = W-M.l-M.r, plotH = H-M.t-M.b;
  const x = i => M.l + (contracts.length===1 ? plotW/2 : i/(contracts.length-1)*plotW);
  const y = v => M.t + (hi-v)/(hi-lo)*plotH;
  const axisX = split ? 12 : 16;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escAttr(market.label+' forward curve, difference from the front month')}">`;
  svg += `<text class="curve-axis" x="${axisX}" y="${(M.t+plotH/2).toFixed(1)}" text-anchor="middle" transform="rotate(-90 ${axisX} ${(M.t+plotH/2).toFixed(1)})">vs front</text>`;
  for(let i=0;i<=4;i++){
    const v = lo + (hi-lo)*i/4;
    const yy = y(v);
    svg += `<line x1="${M.l}" x2="${W-M.r}" y1="${yy}" y2="${yy}" stroke="var(--border)" />`;
    svg += `<text class="curve-y" x="${M.l-8}" y="${yy+4}" text-anchor="end">${v.toFixed(spreadsHasCarry(market)?1:spreadsDigits(market))}</text>`;
  }
  series.forEach(item=>{
    let d = '';
    let started = false;
    item[4].points.forEach((v,i)=>{
      if(v==null){ started = false; return; }
      d += `${started?'L':'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `;
      started = true;
    });
    if(d) svg += `<path d="${d.trim()}" fill="none" stroke="${item[2]}" stroke-width="${item[0]==='today'?2.4:1.6}"/>`;
  });
  const labelStep = Math.ceil(contracts.length/(split?6:8));
  const lastIndex = contracts.length-1;
  const labelPx = label => String(label).length * (split ? 7.4 : 7.2);
  contracts.forEach((c,i)=>{
    const last = i===lastIndex;
    if(i%labelStep!==0 && !last) return;
    if(split && !last){
      const gap = x(lastIndex) - x(i);
      const need = labelPx(c.label)/2 + labelPx(contracts[lastIndex].label) + 8;
      if(gap < need) return;
    }
    const anchor = split && i===0 ? 'start' : (split && last ? 'end' : 'middle');
    svg += `<text class="curve-x" x="${x(i)}" y="${H-(tight?12:split?16:18)}" text-anchor="${anchor}">${escHtml(c.label)}</text>`;
  });
  svg += `</svg>`;
  box.innerHTML = html + `<div class="flow-chart spreads-curve">${svg}</div>`;
}
function spreadsRateUnit(unit){
  const text = String(unit||'');
  if(/CAD per tonne/i.test(text)) return 'CAD/t/day';
  if(/cents per bushel/i.test(text)) return '¢/bu/day';
  if(/cents per pound/i.test(text)) return '¢/lb/day';
  if(/USD per ton/i.test(text)) return '$/t/day';
  return text || '';
}
function spreadsRateLine(market){
  const store = market && market.storage;
  const interest = SPREADS && SPREADS.interest && market && SPREADS.interest[market.interest_key];
  const storage = store && store.rate!=null ? store.rate+' '+spreadsRateUnit(store.unit) : 'not available';
  const rate = interest && interest.rate!=null ? interest.rate+'%' : 'not available';
  return 'Storage '+storage+' · Interest '+rate;
}
function renderSpreads(){
  const root = document.getElementById('spreads-root');
  const meta = document.getElementById('spreads-meta');
  if(!root) return;
  if(!SPREADS || !SPREADS.markets){
    root.innerHTML = `<p class="legend-line">${na()}</p>`;
    return;
  }
  const market = spreadsMarketDoc() || SPREADS.markets.canola;
  spreadsMarket = market.id;
  if(meta) meta.textContent = market.label+' · '+spreadsAsof(market);
  const toggle = document.getElementById('spreads-toggle');
  if(toggle) toggle.outerHTML = spreadsToggle();
  const rates = spreadsHasCarry(market) ? `<span class="spreads-rates">${escHtml(spreadsRateLine(market))}</span>` : '';
  let html = `<div class="sec-hdr"><span class="sec-title">${escHtml(market.label)}</span><span class="sec-hdr-end">${provMark(spreadsProv(market), null, spreadsAsof(market))}</span>${rates}</div>`;
  html += `<div class="spreads-split">`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Calendar spreads</span><span class="panel-sub">Nearby minus deferred</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div>`;
  html += spreadTable(market, 'calendar', 'Consecutive months') + `</div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Forward curve</span><span class="panel-sub">${escHtml(market.unit)}</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div><div id="spreads-curve-box"></div></div>`;
  html += `</div>`;
  if(SHOW_CANOLA_SPREAD_CHART && market.id==='canola'){
    html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Canola spread chart</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div><div id="spreads-chart-box"></div></div>`;
  }
  root.innerHTML = html;
  root.classList.toggle('spreads-split-on', spreadsDesktopSplit());
  drawCurveChart(document.getElementById('spreads-curve-box'), market);
  if(SHOW_CANOLA_SPREAD_CHART && market.id==='canola') drawSpreadChart(document.getElementById('spreads-chart-box'), market);
  wireSpreads();
  fitSpreadsBlock();
  requestAnimationFrame(fitSpreadsBlock);
  setTimeout(fitSpreadsBlock, 80);
  setTimeout(fitSpreadsBlock, 280);
  setTimeout(fitSpreadsBlock, 620);
}
function spreadsDesktopSplit(){
  return window.innerWidth >= 1100;
}
function spreadsCurveViewBox(){
  if(spreadsDesktopSplit()) return '0 0 '+SPREADS_CURVE_DESKTOP.w+' '+SPREADS_CURVE_DESKTOP.h;
  return '0 0 1300 384';
}
function fitSpreadsBlock(){
  const root = document.getElementById('spreads-root');
  if(!root) return;
  const table = root.querySelector('table.spreads-table');
  if(!table) return;
  const split = spreadsDesktopSplit();
  root.classList.toggle('spreads-split-on', split);
  root.classList.remove('spreads-hdr-line');
  const style = getComputedStyle(root);
  const max = Math.floor(root.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
  const width = split ? max : Math.min(720, max || 720);
  const titleNeed = spreadsOneLineWidth(root.querySelector('.sec-hdr .sec-title')) + spreadsOneLineWidth(root.querySelector('.sec-hdr .sec-hdr-end')) + 24;
  const calendarHdr = root.querySelector('.spreads-split .panel-hdr');
  const curveHdr = root.querySelectorAll('.spreads-split .panel-hdr')[1];
  const calendarNeed = spreadsOneLineWidth(calendarHdr);
  const curveNeed = curveHdr ? spreadsOneLineWidth(curveHdr) : 0;
  const calendarCol = split && calendarHdr ? calendarHdr.getBoundingClientRect().width : width;
  const curveCol = split && curveHdr ? curveHdr.getBoundingClientRect().width : width;
  if(titleNeed <= width && calendarNeed <= calendarCol && curveNeed <= curveCol) root.classList.add('spreads-hdr-line');
  root.style.setProperty('--spreads-block', width+'px');
  const box = document.getElementById('spreads-curve-box');
  const svg = box && box.querySelector('svg');
  if(box && svg && svg.getAttribute('viewBox') !== spreadsCurveViewBox()){
    const market = spreadsMarketDoc();
    if(market) drawCurveChart(box, market);
  }
}
function spreadsOneLineWidth(el){
  const clone = el.cloneNode(true);
  clone.querySelectorAll('.prov-card').forEach(node=>node.remove());
  clone.style.cssText = 'position:absolute;left:-9999px;top:0;width:max-content;max-width:none;flex-wrap:nowrap;height:auto;';
  clone.querySelectorAll('*').forEach(node=>{
    node.style.whiteSpace = 'nowrap';
    node.style.flexWrap = 'nowrap';
    node.style.width = 'auto';
    node.style.maxWidth = 'none';
  });
  const host = document.getElementById('spreads-root') || document.body;
  host.appendChild(clone);
  const width = Math.ceil(clone.getBoundingClientRect().width);
  clone.remove();
  return width;
}
function wireSpreads(){
  document.querySelectorAll('#spreads-toggle .tbtn').forEach(btn=>{
    btn.addEventListener('click', ()=>{ spreadsMarket = btn.dataset.m; spreadsChartId = null; renderSpreads(); });
  });
  document.querySelectorAll('#spreads-root tr.spreads-row').forEach(tr=>{
    tr.addEventListener('click', ()=>{ spreadsChartId = tr.dataset.spread; renderSpreads(); });
  });
  document.querySelectorAll('#spreads-chart-toggle .tbtn').forEach(btn=>{
    btn.addEventListener('click', ()=>{ spreadsChartId = btn.dataset.spread; renderSpreads(); });
  });
  document.querySelectorAll('#spreads-root .prov-i').forEach(btn=>{
    btn.addEventListener('click', event=>{
      event.stopPropagation();
      const mark = btn.closest('.prov');
      document.querySelectorAll('#spreads-root .prov.is-open').forEach(el=>{ if(el!==mark) el.classList.remove('is-open'); });
      document.querySelectorAll('#spreads-root .spreads-daytip.is-open').forEach(el=>el.classList.remove('is-open'));
      if(mark) mark.classList.toggle('is-open');
    });
  });
}
const FUNDAMENTALS_SPREAD_LIMIT = 8;
const FUNDAMENTALS_SPREADS = {
  'Rapeseed/Canola': 'canola',
  Corn: 'corn',
  Soybeans: 'soybeans',
  Oats: 'oats',
  Meal: 'soybean_meal',
  Vegoils: 'soybean_oil',
  Sugar: 'sugar',
  Cotton: 'cotton',
  Coffee: 'coffee'
};
const FUNDAMENTALS_SPREAD_CHOICES = {
  Energy: ['wti', 'natural_gas', 'rbob', 'ulsd'],
  Cattle: ['live_cattle', 'lean_hogs', 'feeder_cattle']
};
let fundamentalsSpreadPick = {};
function wheatSpreadMarketId(){
  if(typeof usWheatClass==='undefined' || !usWheatClass) return 'chicago_wheat';
  const key = String(typeof wheatClassPick==='undefined' ? '' : wheatClassPick);
  if(/soft red winter|\bSRW\b/i.test(key)) return 'chicago_wheat';
  if(/hard red winter|\bHRW\b/i.test(key)) return 'kc_wheat';
  if(/hard red spring|\bHRS\b/i.test(key)) return 'minneapolis_wheat';
  return null;
}
function fundamentalsSpreadMarketId(comm){
  if(comm==='Wheat') return wheatSpreadMarketId();
  const choices = FUNDAMENTALS_SPREAD_CHOICES[comm];
  if(choices){
    const pick = fundamentalsSpreadPick[comm];
    return pick && choices.indexOf(pick)>=0 ? pick : choices[0];
  }
  return FUNDAMENTALS_SPREADS[comm] || null;
}
function fundamentalsSpreadMarket(comm){
  const id = fundamentalsSpreadMarketId(comm);
  if(!id || !SPREADS || !SPREADS.markets) return null;
  const market = SPREADS.markets[id];
  if(!market || !(market.spreads||[]).some(r=>r && r.kind==='calendar')) return null;
  return market;
}
function fundamentalsSpreadsHtml(comm){
  const market = fundamentalsSpreadMarket(comm);
  if(!market) return `<p class="legend-line">${typeof na==='function'?na():'—'}</p>`;
  const choices = FUNDAMENTALS_SPREAD_CHOICES[comm] || [];
  let html = '';
  if(choices.length){
    html += `<div class="toggle" id="fund-spreads-market">${choices.map(id=>{
      const on = id===market.id ? ' active' : '';
      return `<button type="button" class="tbtn${on}" data-m="${id}">${SPREAD_SHORT[id]}</button>`;
    }).join('')}</div>`;
  }
  html += `<div class="fund-spreads-split">`;
  html += `<div class="tbl-wrap fund-spreads-table">${spreadTable(market, 'calendar', 'Calendar spreads', FUNDAMENTALS_SPREAD_LIMIT, {select:false})}</div>`;
  html += `<div class="fund-spreads-curve" id="fund-spreads-curve-box"></div>`;
  html += `</div>`;
  return html;
}
function fundamentalsCurveSize(box, tableH){
  const hdr = box.querySelector('.cftc-chart-hdr');
  const style = getComputedStyle(box);
  const pad = (parseFloat(style.paddingTop)||0) + (parseFloat(style.paddingBottom)||0);
  const border = (parseFloat(style.borderTopWidth)||0) + (parseFloat(style.borderBottomWidth)||0);
  const hdrH = hdr ? hdr.getBoundingClientRect().height + (parseFloat(getComputedStyle(hdr).marginBottom)||0) : 0;
  const width = Math.max(240, Math.floor(box.clientWidth - (parseFloat(style.paddingLeft)||0) - (parseFloat(style.paddingRight)||0)));
  const height = Math.max(72, Math.round(tableH - pad - border - hdrH));
  return {w: width, h: height};
}
function drawFundamentalsCurve(){
  const view = document.querySelector('.cal-cot-view[data-view="spreads"]');
  const box = document.getElementById('fund-spreads-curve-box');
  if(!view || view.classList.contains('is-off') || !box) return;
  const comm = typeof currentComm==='undefined' ? null : currentComm;
  const market = fundamentalsSpreadMarket(comm);
  if(!market) return;
  const table = view.querySelector('table.spreads-table');
  const tableH = table ? table.getBoundingClientRect().height : 0;
  if(tableH < 8){
    if((drawFundamentalsCurve.tries||0) < 8){
      drawFundamentalsCurve.tries = (drawFundamentalsCurve.tries||0) + 1;
      requestAnimationFrame(drawFundamentalsCurve);
    }
    return;
  }
  drawFundamentalsCurve.tries = 0;
  box.style.height = '';
  drawCurveChart(box, market, {w: Math.max(240, Math.floor(box.clientWidth) || 480), h: 160});
  const matchedH = Math.round(table.getBoundingClientRect().height);
  box.style.height = matchedH + 'px';
  let size = fundamentalsCurveSize(box, matchedH);
  drawCurveChart(box, market, size);
  size = fundamentalsCurveSize(box, table.getBoundingClientRect().height);
  drawCurveChart(box, market, size);
}
function wireFundamentalsSpreads(comm){
  document.querySelectorAll('#fund-spreads-market .tbtn').forEach(btn=>{
    btn.addEventListener('click', ()=>{
      fundamentalsSpreadPick[comm] = btn.dataset.m;
      if(typeof refreshCalCotSpreads==='function') refreshCalCotSpreads();
    });
  });
}
function loadSpreadsData(done){
  if(SPREADS){ if(done) done(); return; }
  fetch('data/spreads.json').then(r=>r.ok?r.json():null).then(d=>{ SPREADS = d; if(done) done(); }).catch(()=>{ if(done) done(); });
}
function ensureSpreads(){
  const draw = ()=>renderSpreads();
  if(SPREADS){ draw(); return; }
  loadSpreadsData(draw);
}
window.addEventListener('resize', ()=>{
  const page = document.getElementById('spreads-page');
  if(!page || page.style.display==='none') return;
  fitSpreadsBlock();
  setTimeout(fitSpreadsBlock, 80);
  setTimeout(fitSpreadsBlock, 280);
  setTimeout(fitSpreadsBlock, 620);
});
