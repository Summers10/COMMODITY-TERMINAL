/* Spreads page. SETTLE when the snapshot has it, otherwise LAST.
   A missing change or history point is a dash. Nothing is filled in. */
let SPREADS = null;
let spreadsMarket = 'canola';
let spreadsPrint = false;
let spreadsChartId = null;

const SPREAD_ORDER = ['canola','corn','soybeans','chicago_wheat','kc_wheat','minneapolis_wheat'];
const SPREAD_SHORT = {
  canola: 'Canola',
  corn: 'Corn',
  soybeans: 'Soybeans',
  chicago_wheat: 'Chicago',
  kc_wheat: 'KC',
  minneapolis_wheat: 'Mpls'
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
  return (carry>=80 || carry<=20) ? 'spreads-carry-box' : '';
}
function spreadsMarketDoc(){
  return SPREADS && SPREADS.markets && SPREADS.markets[spreadsMarket];
}
function spreadsAsof(market){
  if(!market) return '';
  const bits = [];
  if(market.snapshot_date) bits.push(spreadsDay(market.snapshot_date));
  if(market.price_field) bits.push(market.price_field);
  return bits.join(' · ');
}
function spreadsProv(market){
  const interest = SPREADS && SPREADS.interest && SPREADS.interest[market.interest_key];
  const store = market.storage || {};
  return [
    'ADM delayed futures snapshot, '+market.adm_url.replace('https://','')+'.',
    'Price is SETTLE when every listed contract has a settle, otherwise LAST.',
    'This market used '+(market.price_field||'LAST')+' on '+(spreadsDay(market.snapshot_date)||'an unpublished date')+'.',
    'Spread is the nearby price minus the deferred price.',
    'Full carry = storage per day × days + nearby price × annual interest × days / 365.',
    'Days are counted from the first of the nearby delivery month to the first of the deferred delivery month.',
    'Percent of full carry is (nearby − deferred) / full carry, the same sign as the spread value.',
    'Carry per month is the spread value divided by the number of months between the two delivery months.',
    'Storage: '+(store.rate!=null ? store.rate+' '+store.unit : 'not available')+'. '+(store.source||'')+(store.source_date ? ', '+spreadsDay(store.source_date) : '')+'.',
    'Interest: '+(interest && interest.rate!=null ? interest.rate+'%' : 'not available')+' '+(interest && interest.source ? interest.source : '')+(interest && interest.as_of ? ', as of '+spreadsDay(interest.as_of) : '')+'.',
    market.history_source ? 'History: '+market.history_source+'.' : 'History is not available yet for this market.',
    'Prior day and prior week changes stay blank until those snapshots exist.',
    'A missing day or week change is a dash. Nothing is estimated or interpolated.',
    'Minneapolis prices are converted from ADM dollars per bushel to cents per bushel.'
  ];
}
function spreadsToggle(){
  return `<div class="toggle" id="spreads-toggle">${SPREAD_ORDER.map(id=>{
    const on = id===spreadsMarket ? ' active' : '';
    return `<button type="button" class="tbtn${on}" data-m="${id}">${SPREAD_SHORT[id]}</button>`;
  }).join('')}</div>`;
}
const ORANGE_NOTE = 'An orange box marks a displayed % carry at or below −80%, or at or above −20%, including an inverted spread.';
function ocncMark(){
  return `<span class="prov spreads-ocnc"><button type="button" class="prov-i" aria-label="OC/NC">OC/NC</button><span class="prov-card" role="tooltip"><ul><li>OC/NC means old crop to new crop.</li></ul></span></span>`;
}
function contractTable(market){
  const rows = market.contracts || [];
  let html = `<table class="term-table bal-table spreads-table spreads-contracts">${fitColgroup([1.4,1])}<thead><tr><th>Contract</th><th>Price</th></tr></thead><tbody>`;
  rows.forEach((row,i)=>{
    const prev = rows[i-1];
    if(prev && row.crop_year!=null && prev.crop_year!=null && row.crop_year>prev.crop_year){
      html += `<tr class="spreads-crop-div"><td colspan="2">${ocncMark()}</td></tr>`;
    }
    html += `<tr class="${i%2?'row-alt':''}"><td>${escHtml(row.label)}</td><td class="latest">${spreadsNum(row.price)}</td></tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function spreadTable(market, kind, title){
  const rows = (market.spreads||[]).filter(r=>r.kind===kind);
  let html = `<table class="term-table bal-table spreads-table">${fitColgroup([1.45,0.95,0.9,0.9,0.95,1.1,0.9])}<thead><tr><th>Spread</th><th>Value</th><th>Day</th><th>Week</th><th>Per month</th><th>Full carry</th><th>% carry ${provMark([ORANGE_NOTE], null, '')}</th></tr></thead><tbody>`;
  if(!rows.length){
    html += `<tr><td colspan="7">${na()}</td></tr>`;
  }
  rows.forEach((row,i)=>{
    if(row.old_to_new){
      html += `<tr class="spreads-crop-div"><td colspan="7">${ocncMark()}</td></tr>`;
    }
    const sel = spreadsChartId===row.id ? ' spreads-sel' : '';
    html += `<tr class="spreads-row${sel}${i%2?' row-alt':''}${row.old_to_new?' spreads-old-new':''}" data-spread="${escAttr(row.id)}" tabindex="0">`;
    html += `<td>${escHtml(row.near)}−${escHtml(row.far)}${row.old_to_new?' · ':''}${row.old_to_new?ocncMark():''}</td>`;
    html += `<td class="latest">${spreadsNum(row.value)}</td>`;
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
function assumptionsBox(){
  const storage = (SPREADS && SPREADS.storage) || {};
  const interest = (SPREADS && SPREADS.interest) || {};
  let html = `<div class="sec-hdr"><span class="sec-title">Assumptions</span><span class="sec-hdr-end">${asofSpan(spreadsDay((SPREADS&&SPREADS.updated||'').slice(0,10)))}</span></div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Storage and interest</span>${provMark([
    'Full carry = storage per day × days between the two delivery months + nearby price × annual interest × days / 365.',
    'Days are counted from the first of each delivery month.',
    'Canola is CAD per tonne. Corn, soybeans and wheat are cents per bushel.',
    'Interest updates on the daily run. A failed rate fetch keeps the last saved value and its date.',
    'Storage is kept in the assumptions file and checked monthly. A rate changes only when a published figure changed.'
  ], null, spreadsDay((SPREADS&&SPREADS.updated||'').slice(0,10)))}</div>`;
  html += `<table class="term-table bal-table spreads-table spreads-assumptions">${fitColgroup([2.2,1.2,0.4])}<thead><tr><th>Market</th><th>Rate</th><th></th></tr></thead><tbody>`;
  SPREAD_ORDER.forEach((id,i)=>{
    const row = storage[id] || {};
    const label = (SPREADS.markets[id] && SPREADS.markets[id].label) || id;
    const tip = [
      row.source || 'Source not available.',
      row.source_date ? 'Source date: '+spreadsDay(row.source_date)+'.' : 'Source date not available.',
      row.checked ? 'Last checked: '+spreadsDay(row.checked)+'.' : 'Last checked date not available.'
    ];
    html += `<tr class="${i%2?'row-alt':''}"><td>${escHtml(label)} storage</td><td>${row.rate!=null?row.rate+' '+escHtml(row.unit||''):na()}</td><td>${provMark(tip, null, '')}</td></tr>`;
  });
  [['boc_prime','Canola interest, Bank of Canada prime'],['sofr','Corn, soybeans and wheat interest, SOFR']].forEach((pair,i)=>{
    const row = interest[pair[0]] || {};
    const tip = [
      row.source || 'Source not available.',
      row.as_of ? 'As of: '+spreadsDay(row.as_of)+'.' : 'As-of date not available.',
      row.checked ? 'Last checked: '+spreadsDay(row.checked)+'.' : 'Last checked date not available.',
      row.kept ? 'Last saved value kept after a failed fetch.' : ''
    ];
    html += `<tr class="${(i+SPREAD_ORDER.length)%2?'row-alt':''}"><td>${pair[1]}</td><td>${row.rate!=null?row.rate+'%':na()}</td><td>${provMark(tip, null, '')}</td></tr>`;
  });
  html += `</tbody></table></div>`;
  return html;
}
function drawSpreadChart(box, market){
  if(!box) return;
  const rows = market.spreads || [];
  if(!spreadsChartId || !rows.some(r=>r.id===spreadsChartId)){
    spreadsChartId = rows[0] ? rows[0].id : null;
  }
  const pts = ((market.spread_history||{})[spreadsChartId] || []).filter(p=>p && p.value!=null);
  const printPlain = spreadsPrint;
  let html = `<div class="cftc-chart-hdr"><div class="cftc-chart-title"><span class="cftc-chart-name">${escHtml(market.label)} ${escHtml(spreadsChartId||'')} <small>${escHtml(market.unit)} · nearby minus deferred</small></span></div>`;
  if(!printPlain && rows.length){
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
function drawCurveChart(box, market){
  if(!box) return;
  const contracts = market.contracts || [];
  const curves = market.curves || {};
  const series = [
    ['today', 'Today', 'var(--amber)', curves.today],
    ['week', '1 week ago', 'var(--text)', curves.week],
    ['month', '1 month ago', 'var(--text2)', curves.month],
    ['year', '1 year ago', 'var(--ref-color)', curves.year],
  ].filter(item => item[3] && item[3].prices && Object.keys(item[3].prices).length);
  let html = `<div class="cftc-chart-hdr"><div class="cftc-chart-title"><span class="cftc-chart-name">${escHtml(market.label)} forward curve <small>${escHtml(market.unit)}</small></span>${provMark(curveNote(market).split(/(?<=\.)\s+/).filter(Boolean), null, '')}</div>`;
  if(!spreadsPrint){
    html += `<div class="cftc-legend">${series.map(item=>`<span><i class="lg-line" style="border-top-color:${item[2]}"></i>${escHtml(item[1])}${item[3].date?' · '+escHtml(spreadsDay(item[3].date)):''}</span>`).join('')}</div>`;
  }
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
function renderSpreadsPrint(root){
  let html = `<div class="cftc-print spreads-print"><div class="cftc-print-title">Calendar spreads</div>`;
  html += `<div class="cftc-print-sub">ADM delayed futures snapshot. SETTLE when populated, otherwise LAST. Spread is nearby minus deferred. ${provMark([ORANGE_NOTE, 'OC/NC means old crop to new crop.'], null, '')}</div>`;
  SPREAD_ORDER.forEach(id=>{
    const market = SPREADS.markets[id];
    if(!market) return;
    html += `<div class="cftc-print-sec" style="margin-top:12px">${escHtml(market.label)} · ${escHtml(spreadsAsof(market))} · ${escHtml(market.unit)}</div>`;
    html += contractTable(market);
    html += `<div class="cftc-print-sub">Calendar spreads</div>`;
    html += spreadTable(market, 'calendar', 'Calendar spreads');
    html += `<div class="cftc-print-sub">Main spreads</div>`;
    html += spreadTable(market, 'main', 'Main spreads');
    html += `<div class="cftc-print-sub">Forward curve</div><div id="spreads-curve-${id}"></div>`;
  });
  html += `<div id="spreads-chart-box"></div></div>`;
  root.innerHTML = html;
  SPREAD_ORDER.forEach(id=>{
    const market = SPREADS.markets[id];
    if(market) drawCurveChart(document.getElementById('spreads-curve-'+id), market);
  });
  const canola = SPREADS.markets.canola;
  if(canola) drawSpreadChart(document.getElementById('spreads-chart-box'), canola);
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
  const toggle = document.getElementById('spreads-toggle');
  if(toggle) toggle.outerHTML = spreadsToggle();
  if(meta) meta.textContent = market.label+' · '+spreadsAsof(market);
  const printBtn = document.getElementById('spreads-print');
  if(printBtn) printBtn.setAttribute('aria-pressed', spreadsPrint ? 'true' : 'false');
  if(spreadsPrint){
    renderSpreadsPrint(root);
    wireSpreads();
    return;
  }
  let html = assumptionsBox();
  html += `<div class="sec-hdr"><span class="sec-title">${escHtml(market.label)}</span><span class="sec-hdr-end">${provMark(spreadsProv(market), null, spreadsAsof(market))}</span></div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Contracts</span><span class="panel-sub">${escHtml(market.unit)} · ${escHtml(market.price_field)}</span><span class="hdr-end">${asofSpan(spreadsDay(market.snapshot_date))}</span></div>`;
  html += contractTable(market) + `</div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Calendar spreads</span><span class="panel-sub">Nearby minus deferred</span><span class="hdr-end">${asofSpan(spreadsDay(market.snapshot_date))}</span></div>`;
  html += spreadTable(market, 'calendar', 'Consecutive months') + `</div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Main spreads</span><span class="panel-sub">Out to the next crop year</span><span class="hdr-end">${asofSpan(spreadsDay(market.snapshot_date))}</span></div>`;
  html += spreadTable(market, 'main', 'Through the next crop year') + `</div>`;
  html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Forward curve</span><span class="panel-sub">${escHtml(market.unit)}</span><span class="hdr-end">${asofSpan(spreadsDay(market.snapshot_date))}</span></div><div id="spreads-curve-box"></div></div>`;
  if(market.id==='canola'){
    html += `<div class="panel"><div class="panel-hdr"><span class="panel-title">Canola spread chart</span><span class="hdr-end">${asofSpan(spreadsDay(market.snapshot_date))}</span></div><div id="spreads-chart-box"></div></div>`;
  }
  root.innerHTML = html;
  drawCurveChart(document.getElementById('spreads-curve-box'), market);
  if(market.id==='canola') drawSpreadChart(document.getElementById('spreads-chart-box'), market);
  wireSpreads();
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
      if(mark) mark.classList.toggle('is-open');
    });
  });
}
function ensureSpreads(){
  const draw = ()=>renderSpreads();
  if(SPREADS){ draw(); return; }
  fetch('data/spreads.json').then(r=>r.ok?r.json():null).then(d=>{ SPREADS = d; draw(); }).catch(()=>draw());
}
document.getElementById('spreads-print') && document.getElementById('spreads-print').addEventListener('click', function(){
  spreadsPrint = !spreadsPrint;
  renderSpreads();
});
