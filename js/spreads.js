/* Spreads page. SETTLE when the snapshot has it, otherwise LAST.
   A missing change or history point is a dash. Nothing is filled in. */
let SPREADS = null;
let spreadsMarket = 'canola';
let spreadsChartId = null;

const SPREAD_ORDER = ['canola','corn','soybeans','chicago_wheat','kc_wheat','minneapolis_wheat','soybean_meal','soybean_oil','oats'];
/* Restore the canola spread chart by setting this to true. The draw logic stays in drawSpreadChart. */
const SHOW_CANOLA_SPREAD_CHART = false;
const SPREAD_SHORT = {
  canola: 'Canola',
  corn: 'Corn',
  soybeans: 'Soybeans',
  chicago_wheat: 'Chicago',
  kc_wheat: 'KC',
  minneapolis_wheat: 'Mpls',
  soybean_meal: 'Meal',
  soybean_oil: 'Oil',
  oats: 'Oats'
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
function spreadsNum(v, d){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  const digits = d==null ? 2 : d;
  return n.toFixed(digits);
}
function spreadsChg(v){
  if(v===null || v===undefined || isNaN(v)) return na();
  const n = Number(v);
  const t = (n>0?'+':'') + n.toFixed(2);
  return t;
}
function spreadsChgClass(v){
  if(v===null || v===undefined || isNaN(v) || Number(v)===0) return '';
  return Number(v)>0 ? 'up' : 'dn';
}
function carryMeasure(row){
  if(row && row.carry_pct!=null && !isNaN(row.carry_pct)) return Number(row.carry_pct);
  if(row && row.pct_carry!=null && !isNaN(row.pct_carry)) return -Number(row.pct_carry);
  return null;
}
function carryBoxClass(row){
  const carry = carryMeasure(row);
  if(carry===null) return '';
  if(carry>=80) return 'spreads-carry-box spreads-carry-high';
  if(carry<=20) return 'spreads-carry-box spreads-carry-low';
  return '';
}
function spreadsMarketDoc(){
  return SPREADS && SPREADS.markets && SPREADS.markets[spreadsMarket];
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
function spreadsProv(market){
  const interest = SPREADS && SPREADS.interest && SPREADS.interest[market.interest_key];
  const store = market.storage || {};
  return [
    'Storage: '+(store.rate!=null ? store.rate+' '+store.unit : 'not available')+'.',
    store.source ? 'Storage source: '+store.source+(store.source_date ? ', '+spreadsDay(store.source_date) : '')+'.' : 'Storage source is not available.',
    store.checked ? 'Storage last checked: '+spreadsDay(store.checked)+'.' : '',
    'Interest: '+(interest && interest.rate!=null ? interest.rate+'%' : 'not available')+(interest && interest.source ? ', '+interest.source : '')+(interest && interest.as_of ? ', as of '+spreadsDay(interest.as_of) : '')+'.',
    interest && interest.checked ? 'Interest last checked: '+spreadsDay(interest.checked)+'.' : '',
    interest && interest.kept ? 'Last saved interest value kept after a failed fetch.' : '',
    'ADM delayed futures snapshot, '+market.adm_url.replace('https://','')+'.',
    'Price is SETTLE when every listed contract has a settle, otherwise LAST.',
    'This market used '+(market.price_field||'LAST')+' on '+(spreadsWhen(market)||'an unpublished date')+'.',
    'Spread is the nearby price minus the deferred price.',
    'Full carry = storage per day × days + nearby price × annual interest × days / 365.',
    'Days are counted from the first of the nearby delivery month to the first of the deferred delivery month.',
    'Percent of full carry is (nearby − deferred) / full carry, the same sign as the spread value.',
    'Carry per month is the spread value divided by the number of months between the two delivery months.',
    'Canola is CAD per tonne. Corn, soybeans, wheat and oats are cents per bushel. Soybean meal is dollars per ton. Soybean oil is cents per pound.',
    'Interest updates on the daily run. A failed rate fetch keeps the last saved value and its date.',
    'Storage is kept in the assumptions file and checked monthly. A rate changes only when a published figure changed.',
    market.history_source ? 'History: '+market.history_source+'.' : 'History is not available yet for this market.',
    'Prior day and prior week changes stay blank until those snapshots exist.',
    'A missing day or week change is a dash. Nothing is estimated or interpolated.',
    market.id==='minneapolis_wheat' ? 'Minneapolis prices are converted from ADM dollars per bushel to cents per bushel.' : ''
  ];
}
function spreadsToggle(){
  return `<div class="toggle" id="spreads-toggle">${SPREAD_ORDER.map(id=>{
    const on = id===spreadsMarket ? ' active' : '';
    return `<button type="button" class="tbtn${on}" data-m="${id}">${SPREAD_SHORT[id]}</button>`;
  }).join('')}</div>`;
}
const CARRY_NOTE = 'A green highlight marks 80% of full carry or higher. A red highlight marks 20% of full carry or lower, including an inverted spread. On the displayed % carry column, green is a displayed value at or below −80%, and red is a displayed value at or above −20%.';
function monthStartLabel(key){
  const m = /^(\d{4})-(\d{2})$/.exec(String(key||''));
  if(!m) return '';
  return spreadsDay(m[1]+'-'+m[2]+'-01');
}
function carryDaysTip(row){
  const start = monthStartLabel(row.near_key);
  const end = monthStartLabel(row.far_key);
  return [
    'Start date: '+(start || 'not available')+'.',
    'End date: '+(end || 'not available')+'.',
    'Day count: '+(row.days==null ? 'not available' : row.days)+'.'
  ];
}
function spreadDayTip(row, text, extraClass){
  const items = carryDaysTip(row).map(t=>`<li>${escHtml(t)}</li>`).join('');
  return `<span class="spreads-daytip${extraClass||''}" tabindex="0">${text}<span class="prov-card" role="tooltip"><ul>${items}</ul></span></span>`;
}
function spreadTable(market, kind, title){
  const rows = (market.spreads||[]).filter(r=>r.kind===kind);
  let html = `<table class="term-table bal-table spreads-table"><thead><tr><th>Spread</th><th>Value</th><th>Day</th><th>Week</th><th>Per month</th><th>Full carry</th><th>% carry ${provMark([CARRY_NOTE], null, '')}</th></tr></thead><tbody>`;
  if(!rows.length){
    html += `<tr><td colspan="7">${na()}</td></tr>`;
  }
  rows.forEach((row,i)=>{
    if(row.old_to_new){
      html += `<tr class="spreads-crop-div"><td colspan="7"></td></tr>`;
    }
    const sel = spreadsChartId===row.id ? ' spreads-sel' : '';
    html += `<tr class="spreads-row${sel}${i%2?' row-alt':''}" data-spread="${escAttr(row.id)}" tabindex="0">`;
    html += `<td>${spreadDayTip(row, escHtml(row.near)+'−'+escHtml(row.far))}</td>`;
    html += `<td class="latest">${spreadDayTip(row, spreadsNum(row.value), ' spreads-daytip-value')}</td>`;
    html += `<td title="${escAttr(row.day_change==null?'Not available':(row.change_source||''))}">${spreadsChg(row.day_change)}</td>`;
    html += `<td title="${escAttr(row.week_change==null?'Not available':(row.change_source||''))}">${spreadsChg(row.week_change)}</td>`;
    html += `<td>${spreadsNum(row.carry_per_month)}</td>`;
    html += `<td>${spreadsNum(row.full_carry)}</td>`;
    html += `<td class="${carryBoxClass(row)}">${row.pct_carry==null?na():spreadsNum(row.pct_carry,1)+'%'}</td>`;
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
  const curves = market.curves || {};
  const missing = curves.missing || [];
  const bits = [];
  if(curves.source) bits.push('History: '+curves.source+'.');
  if(missing.length) bits.push(missing.join(', ')+' '+(missing.length===1?'is':'are')+' not available yet.');
  else bits.push('Comparison curves use saved daily snapshots only. Nothing is interpolated.');
  return bits.join(' ');
}
function curveContracts(market){
  const contracts = market.contracts || [];
  const snap = /^(\d{4})-(\d{2})/.exec(String(market.snapshot_date || ''));
  if(!snap) return contracts;
  const snapIndex = Number(snap[1]) * 12 + Number(snap[2]);
  return contracts.filter(c => (Number(c.year) * 12 + Number(c.month) - snapIndex) <= 24);
}
function drawCurveChart(box, market){
  if(!box) return;
  const contracts = curveContracts(market);
  const curves = market.curves || {};
  const series = [
    ['today', 'Today', 'var(--amber)', curves.today],
    ['week', '1 week ago', 'var(--text)', curves.week],
    ['month', '1 month ago', 'var(--text2)', curves.month],
    ['year', '1 year ago', 'var(--ref-color)', curves.year],
  ].filter(item => item[3] && item[3].prices && Object.keys(item[3].prices).length);
  let html = `<div class="cftc-chart-hdr"><div class="cftc-chart-title"><span class="cftc-chart-name">${escHtml(market.label)} forward curve <small>${escHtml(market.unit)}</small></span>${provMark(curveNote(market).split(/(?<=\.)\s+/).filter(Boolean), null, '')}</div>`;
  html += `<div class="cftc-legend">${series.map(item=>`<span><i class="lg-line" style="border-top-color:${item[2]}"></i>${escHtml(item[1])}${item[3].date?' · '+escHtml(spreadsDay(item[3].date)):''}</span>`).join('')}</div>`;
  html += `</div>`;
  const values = [];
  series.forEach(item=>{
    contracts.forEach(c=>{
      const v = item[3].prices[c.key];
      if(v!=null) values.push(v);
    });
  });
  if(contracts.length < 2 || values.length < 2){
    box.innerHTML = html + `<div class="legend-line">${na()} Not enough prices to chart.</div>`;
    return;
  }
  let lo = Math.min(...values), hi = Math.max(...values);
  const pad = (hi-lo)*0.08 || 1; lo -= pad; hi += pad;
  const W = 1300, H = 300, M = {l:64, r:24, t:16, b:48};
  const plotW = W-M.l-M.r, plotH = H-M.t-M.b;
  const x = i => M.l + (contracts.length===1 ? plotW/2 : i/(contracts.length-1)*plotW);
  const y = v => M.t + (hi-v)/(hi-lo)*plotH;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escAttr(market.label+' forward curve')}">`;
  for(let i=0;i<=4;i++){
    const v = lo + (hi-lo)*i/4;
    const yy = y(v);
    svg += `<line x1="${M.l}" x2="${W-M.r}" y1="${yy}" y2="${yy}" stroke="var(--border)" />`;
    svg += `<text x="${M.l-8}" y="${yy+4}" text-anchor="end" fill="var(--text3)" font-size="12">${v.toFixed(1)}</text>`;
  }
  series.forEach(item=>{
    let d = '';
    let started = false;
    contracts.forEach((c,i)=>{
      const v = item[3].prices[c.key];
      if(v==null){ started = false; return; }
      d += `${started?'L':'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `;
      started = true;
    });
    if(d) svg += `<path d="${d.trim()}" fill="none" stroke="${item[2]}" stroke-width="${item[0]==='today'?2.4:1.6}"/>`;
  });
  contracts.forEach((c,i)=>{
    if(i%Math.ceil(contracts.length/8)!==0 && i!==contracts.length-1) return;
    svg += `<text x="${x(i)}" y="${H-18}" text-anchor="middle" fill="var(--text3)" font-size="11">${escHtml(c.label)}</text>`;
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
  let html = spreadsToggle();
  html += `<div class="sec-hdr"><span class="sec-title">${escHtml(market.label)}</span><span class="spreads-rates">${escHtml(spreadsRateLine(market))}</span><span class="sec-hdr-end">${provMark(spreadsProv(market), null, spreadsAsof(market))}</span></div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Calendar spreads</span><span class="panel-sub">Nearby minus deferred</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div>`;
  html += spreadTable(market, 'calendar', 'Consecutive months') + `</div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Forward curve</span><span class="panel-sub">${escHtml(market.unit)}</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div><div id="spreads-curve-box"></div></div>`;
  if(SHOW_CANOLA_SPREAD_CHART && market.id==='canola'){
    html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Canola spread chart</span><span class="hdr-end">${asofSpan(spreadsWhen(market))}</span></div><div id="spreads-chart-box"></div></div>`;
  }
  root.innerHTML = html;
  drawCurveChart(document.getElementById('spreads-curve-box'), market);
  if(SHOW_CANOLA_SPREAD_CHART && market.id==='canola') drawSpreadChart(document.getElementById('spreads-chart-box'), market);
  wireSpreads();
  fitSpreadsBlock();
  requestAnimationFrame(fitSpreadsBlock);
  setTimeout(fitSpreadsBlock, 80);
  setTimeout(fitSpreadsBlock, 280);
  setTimeout(fitSpreadsBlock, 620);
}
function fitSpreadsBlock(){
  const root = document.getElementById('spreads-root');
  if(!root) return;
  const table = root.querySelector('table.spreads-table');
  if(!table) return;
  const shortened = [...table.querySelectorAll('th[data-phone-full]')].map(cell=>{
    const node = [...cell.childNodes].find(n=>n.nodeType===3);
    const current = node ? node.textContent : '';
    if(node) node.textContent = cell.getAttribute('data-phone-full');
    return [node, current];
  });
  const tableWidth = table.style.width;
  table.style.width = 'max-content';
  root.style.removeProperty('--spreads-block');
  root.classList.remove('spreads-hdr-line');
  const natural = Math.ceil(table.getBoundingClientRect().width);
  shortened.forEach(([node, current])=>{ if(node) node.textContent = current; });
  table.style.width = tableWidth;
  const style = getComputedStyle(root);
  const max = Math.floor(root.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
  const fitted = Math.ceil(table.getBoundingClientRect().width);
  const rateLine = root.querySelector('.spreads-rates');
  if(rateLine) rateLine.style.display = 'none';
  const bareNeed = Math.max(natural, ...[...root.querySelectorAll('.sec-hdr, .panel-hdr')].map(spreadsOneLineWidth));
  if(rateLine) rateLine.style.display = '';
  const headerNeed = Math.max(bareNeed, ...[...root.querySelectorAll('.sec-hdr, .panel-hdr')].map(spreadsOneLineWidth));
  const base = bareNeed <= max ? bareNeed : (natural <= max ? natural : Math.max(1, Math.min(fitted, max || fitted)));
  const width = Math.min(Math.round(base * 1.2), max || Math.round(base * 1.2));
  if(headerNeed <= width) root.classList.add('spreads-hdr-line');
  root.style.setProperty('--spreads-block', width+'px');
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
  document.querySelectorAll('#spreads-root .spreads-daytip').forEach(tip=>{
    tip.addEventListener('click', event=>{
      event.stopPropagation();
      const open = tip.classList.contains('is-open');
      document.querySelectorAll('#spreads-root .spreads-daytip.is-open, #spreads-root .prov.is-open').forEach(el=>el.classList.remove('is-open'));
      if(!open) tip.classList.add('is-open');
    });
  });
}
function ensureSpreads(){
  const draw = ()=>renderSpreads();
  if(SPREADS){ draw(); return; }
  fetch('data/spreads.json').then(r=>r.ok?r.json():null).then(d=>{ SPREADS = d; draw(); }).catch(()=>draw());
}
window.addEventListener('resize', ()=>{
  const page = document.getElementById('spreads-page');
  if(!page || page.style.display==='none') return;
  fitSpreadsBlock();
  setTimeout(fitSpreadsBlock, 80);
  setTimeout(fitSpreadsBlock, 280);
  setTimeout(fitSpreadsBlock, 620);
});
