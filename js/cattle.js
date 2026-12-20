function cattleDate(raw){
  if(!raw) return null;
  const months = {january:0,february:1,march:2,april:3,may:4,june:5,july:6,august:7,september:8,october:9,november:10,december:11};
  const named = String(raw).match(/^([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})$/);
  if(named && months[named[1].toLowerCase()]!=null) return new Date(Date.UTC(+named[3], months[named[1].toLowerCase()], +named[2]));
  if(typeof parseAnyDate==='function') return parseAnyDate(raw);
  return null;
}
function cattleDay(raw){
  const d = cattleDate(raw);
  if(!d) return '';
  return typeof fmtCaDate==='function' ? fmtCaDate(d) : '';
}
function cattleReleased(asOf, released){
  const data = cattleDay(asOf);
  const rel = cattleDay(released);
  if(data && rel && data!==rel) return data+', released '+rel;
  return rel || data || '';
}
function hogsStale(){
  const latest = HOGS && HOGS.latest;
  if(!latest) return null;
  const stamp = latest.released ? Date.parse(latest.released) : (latest.as_of ? Date.parse(latest.as_of+'T00:00:00Z') : NaN);
  if(!isFinite(stamp)) return null;
  // The report is quarterly. One hundred and ten days from the release is past the next one.
  return (Date.now()-stamp)/86400000 > 110;
}
const COF_ITEMS = [
  ['On feed', 'on_feed'],
  ['Placements', 'placements'],
  ['Marketings', 'marketings'],
  ['Other disappearance', 'other_disappearance'],
];
const HOG_ITEMS = [
  ['All hogs and pigs', 'all_hogs'],
  ['Kept for breeding', 'breeding'],
  ['Market', 'market'],
  ['Under 50 pounds', 'under_50'],
  ['50-119 pounds', 'pounds_50_119'],
  ['120-179 pounds', 'pounds_120_179'],
  ['180 pounds and over', 'pounds_180_plus'],
];
function inventoryTable(latest, items, asOfLabel){
  let html = `<table class="term-table bal-table livestock-table">${fitColgroup([2,1,1,0.8])}<thead><tr><th>${asOfLabel}</th><th>000 head</th><th>Year ago</th><th>% of yr ago</th></tr></thead><tbody>`;
  items.forEach(([name, key])=>{
    const r = latest ? latest[key] : null;
    const d = r && r.pct_of_year_ago!=null ? r.pct_of_year_ago-100 : null;
    html += `<tr class="livestock-row" data-key="${key}" tabindex="0"><td>${name}</td><td class="latest">${r&&r.current!=null?r.current.toLocaleString():na()}</td><td>${r&&r.year_ago!=null?r.year_ago.toLocaleString():na()}</td><td class="${dir(d)}">${r&&r.pct_of_year_ago!=null?r.pct_of_year_ago:na()}</td></tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function renderCattle(box){
  const root = box || document.getElementById('cattle-root');
  if(!root) return;
  const C = CATTLE || {};
  const lines = [
    'On feed: USDA NASS Cattle on Feed. Percents are the ones printed in the report.',
    'Click a row to plot that item. The chart toggle switches between thousand head and the printed percent of a year ago.',
    'The chart axis is scaled to the plotted readings so the change is visible. A month with no report is left blank.'
  ];
  const hist = C.on_feed || [];
  const latest = hist[hist.length-1];
  let html = `<div class="panel"><div class="panel-hdr"><span class="panel-title">Cattle on feed</span>${provMark(lines, cattleStale(), latest ? cattleReleased(latest.as_of, latest.released) : '')}</div>`;
  if(!latest){
    html += `<p class="legend-line">${na()}</p></div>`;
  } else {
    html += inventoryTable(latest, COF_ITEMS, latest.as_of);
    html += `<div class="livestock-chart-tools"><div class="toggle" id="cof-unit"><button type="button" class="tbtn active" data-u="head">000 head</button><button type="button" class="tbtn" data-u="pct">% year ago</button></div></div>`;
    html += `<div id="cof-chart"></div></div>`;
  }
  html += hogsBlock(HOGS);
  root.innerHTML = html;
  if(latest){
    bindInventoryChart(root, {
      table: root.querySelector('.livestock-table'),
      chartId: 'cof-chart',
      unitId: 'cof-unit',
      hist,
      items: COF_ITEMS,
      gaps: C.on_feed_gaps,
      title: 'Cattle on feed',
      source: 'USDA NASS Cattle on Feed',
      period: 'month'
    });
  }
  bindHogsChart(root);
}
function hogsBlock(book){
  const hist = (book && book.inventory) || [];
  const latest = hist[hist.length-1];
  const stamp = latest ? cattleReleased(latest.as_of, latest.released) : '';
  const lines = [
    'USDA NASS Quarterly Hogs and Pigs, United States inventory. Percents are the ones printed in the report.',
    'Later reports revise earlier quarters. The table and chart keep the latest printed revision.',
    'Click a row to plot that item. The chart toggle switches between thousand head and the printed percent of a year ago.',
    'The chart axis is scaled to the plotted readings so the change is visible.'
  ];
  let html = `<div class="panel"><div class="panel-hdr"><span class="panel-title">Hogs and Pigs</span>${provMark(lines, hogsStale(), stamp)}</div>`;
  if(!latest) return html + `<p class="legend-line">${na()}</p></div>`;
  html += inventoryTable(latest.rows, HOG_ITEMS, latest.as_of);
  html += `<div class="livestock-chart-tools"><div class="toggle" id="hogs-unit"><button type="button" class="tbtn active" data-u="head">000 head</button><button type="button" class="tbtn" data-u="pct">% year ago</button></div></div>`;
  html += `<div id="hogs-chart"></div></div>`;
  return html;
}
function bindHogsChart(root){
  const hist = (HOGS && HOGS.inventory) || [];
  if(!hist.length) return;
  bindInventoryChart(root, {
    table: root.querySelectorAll('.livestock-table')[1],
    chartId: 'hogs-chart',
    unitId: 'hogs-unit',
    hist: hist.map(r=>({as_of:r.as_of, ...r.rows})),
    items: HOG_ITEMS,
    title: 'Hogs and Pigs',
    source: 'USDA NASS Quarterly Hogs and Pigs',
    period: 'quarter'
  });
}
function bindInventoryChart(root, opts){
  const table = opts.table;
  const unitBox = document.getElementById(opts.unitId);
  if(!table || !unitBox) return;
  const state = {key: opts.items[0][1], unit: 'head'};
  const paint = ()=>{
    table.querySelectorAll('.livestock-row').forEach(tr=>tr.classList.toggle('livestock-sel', tr.dataset.key===state.key));
    unitBox.querySelectorAll('.tbtn').forEach(b=>b.classList.toggle('active', b.dataset.u===state.unit));
    drawInventoryColumns(opts, state);
  };
  table.querySelectorAll('.livestock-row').forEach(tr=>{
    tr.addEventListener('click', ()=>{ state.key = tr.dataset.key; paint(); });
    tr.addEventListener('keydown', ev=>{
      if(ev.key==='Enter' || ev.key===' '){ ev.preventDefault(); state.key = tr.dataset.key; paint(); }
    });
  });
  unitBox.querySelectorAll('.tbtn').forEach(b=>b.addEventListener('click', ()=>{ state.unit = b.dataset.u; paint(); }));
  paint();
}
function cofStep(span, n){
  const raw = ((span) || 1) / n, mag = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-9)))), norm = raw / mag;
  return (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
}
function cofAxis(vals, pct){
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if(pct){
    lo = Math.min(lo, 100);
    hi = Math.max(hi, 100);
  }
  let span = hi - lo;
  const minSpan = pct ? 4 : Math.max(Math.abs((hi + lo) / 2) * 0.02, 1);
  if(span < minSpan){
    const mid = (hi + lo) / 2;
    lo = mid - minSpan / 2;
    hi = mid + minSpan / 2;
    span = minSpan;
  }
  const pad = span * 0.1;
  lo -= pad;
  hi += pad;
  // Head counts cannot be negative. This only clips a padded floor that would otherwise fall below zero.
  if(!pct) lo = Math.max(0, lo);
  const step = cofStep(hi - lo, 5);
  lo = Math.floor((lo + step * 1e-9) / step) * step;
  hi = Math.ceil((hi - step * 1e-9) / step) * step;
  if(pct){
    if(lo >= 100) lo = 100 - step;
    if(hi <= 100) hi = 100 + step;
  }
  if(!pct && lo < 0) lo = 0;
  if(hi <= lo) hi = lo + step;
  return {lo, hi, step};
}
function cofTicks(lo, hi, step){
  const ticks = [];
  for(let v = Math.ceil((lo - step * 1e-9) / step) * step; v <= hi + step * 1e-9; v += step){
    ticks.push(Math.abs(v) < step * 1e-9 ? 0 : Math.round(v * 1e6) / 1e6);
  }
  return ticks;
}
function drawInventoryColumns(opts, state){
  const box = document.getElementById(opts.chartId);
  if(!box) return;
  const item = opts.items.find(([, key])=>key===state.key) || opts.items[0];
  const pct = state.unit === 'pct';
  const points = [];
  (opts.hist || []).forEach(r=>{
    if(!r || !r.as_of) return;
    const cell = r[state.key];
    const value = !cell ? null : (pct ? cell.pct_of_year_ago : cell.current);
    points.push({as_of: r.as_of, value: value==null ? null : Number(value)});
  });
  let windowed = opts.period === 'month' ? points.slice(-24) : points;
  if(opts.period === 'month' && windowed.length){
    const filled = [];
    const start = windowed[0].as_of, end = windowed[windowed.length-1].as_of;
    const by = {};
    windowed.forEach(p=>{ by[p.as_of] = p; });
    let [y, m] = start.split('-').map(Number);
    while(`${y}-${String(m).padStart(2,'0')}-01` <= end){
      const key = `${y}-${String(m).padStart(2,'0')}-01`;
      filled.push(by[key] || {as_of:key, value:null});
      m += 1;
      if(m===13){ m=1; y+=1; }
    }
    windowed = filled;
  }
  const vals = windowed.map(p=>p.value).filter(v=>v!=null);
  if(!vals.length){ box.innerHTML = ''; return; }
  const axis = cofAxis(vals, pct);
  const lo = axis.lo, hi = axis.hi;
  const W = 1000, H = 384, M = {l:86, r:18, t:10, b:78};
  const plotW = W - M.l - M.r, plotH = H - M.t - M.b;
  const n = windowed.length;
  const slot = plotW / Math.max(n, 1);
  const bw = Math.max(4, Math.min(slot * 0.62, 28));
  const x = i => M.l + (i + 0.5) * slot;
  const yOf = v => M.t + (hi - v) / (hi - lo) * plotH;
  const unitLabel = pct ? '% of year ago' : '000 head';
  let html = `<div class="cof-chart"><div class="cof-hd">${item[0]}</div><div class="cof-src" title="Each column is the printed reading for that ${opts.period}. A missing report is left blank.">${opts.source} · ${unitLabel}</div></div>`;
  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${opts.source}, ${item[0]}, ${unitLabel}">`;
  const ticks = [];
  cofTicks(lo, hi, axis.step).forEach(t=>{
    const tick = pct ? Math.round(t) : Math.round(t);
    if(!ticks.includes(tick)) ticks.push(tick);
  });
  ticks.forEach(t=>{
    svg += `<line x1="${M.l}" x2="${M.l + plotW}" y1="${yOf(t)}" y2="${yOf(t)}" style="stroke:var(--border2);stroke-width:1"/>`;
    const tick = pct ? String(t) : t.toLocaleString();
    svg += `<text x="${M.l - 8}" y="${yOf(t) + 4}" text-anchor="end" style="fill:var(--text3);font-size:12px;font-family:Courier New,Courier,monospace">${tick}</text>`;
  });
  svg += `<text transform="rotate(-90)" x="${-(M.t + plotH / 2)}" y="16" text-anchor="middle" style="fill:var(--text3);font-size:12px;font-family:Courier New,Courier,monospace">${unitLabel}</text>`;
  if(pct){
    svg += `<line x1="${M.l}" x2="${M.l + plotW}" y1="${yOf(100)}" y2="${yOf(100)}" style="stroke:var(--text3);stroke-width:1;stroke-dasharray:4 4"/>`;
  }
  const notes = {};
  (opts.gaps || []).forEach(g=>{
    if(!g || !g.as_of || !g.reason) return;
    notes[g.as_of] = g.reason;
  });
  windowed.forEach((p, i)=>{
    const [y, m] = p.as_of.split('-').map(Number);
    const label = opts.period === 'quarter'
      ? ['','','','Mar','','','Jun','','','Sep','','','Dec'][m] + ' ' + String(y).slice(2)
      : ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1] + ' ' + String(y).slice(2);
    const labelY = M.t + plotH + 10;
    const labelSvg = `<text transform="rotate(-90 ${x(i).toFixed(1)} ${labelY})" x="${x(i).toFixed(1)}" y="${labelY}" text-anchor="end" dominant-baseline="middle" style="fill:var(--text3);font-size:12px;font-family:Courier New,Courier,monospace">${label}</text>`;
    if(p.value==null){
      const note = notes[p.as_of] || '';
      const safe = note.replace(/&/g,'&amp;').replace(/</g,'&lt;');
      svg += labelSvg.replace('</text>', `${safe ? `<title>${safe}</title>` : ''}</text>`);
      return;
    }
    // Head columns rise from the scaled axis floor. Percent columns rise or fall from the 100 line.
    let y1, h;
    if(pct){
      const yVal = yOf(p.value), y100 = yOf(100);
      y1 = Math.min(yVal, y100);
      h = Math.max(2, Math.abs(yVal - y100));
    } else {
      y1 = yOf(p.value);
      h = Math.max(2, yOf(lo) - y1);
    }
    const fill = pct ? (p.value >= 100 ? 'var(--green)' : 'var(--red)') : 'var(--amber)';
    svg += `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${y1.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${fill}" fill-opacity="0.82"><title>${p.as_of}: ${pct ? p.value : p.value.toLocaleString()} ${unitLabel}</title></rect>`;
    svg += labelSvg;
  });
  svg += `</svg>`;
  box.innerHTML = html + svg;
}
function ensureCattle(box){
  const go = ()=>renderCattle(box);
  const jobs = [];
  if(!CATTLE) jobs.push(fetch('data/cattle.json').then(r=>r.ok?r.json():null).then(d=>{ CATTLE=d; }).catch(()=>{}));
  if(!HOGS) jobs.push(fetch('data/hogs.json').then(r=>r.ok?r.json():null).then(d=>{ HOGS=d; }).catch(()=>{}));
  if(!jobs.length){ go(); return; }
  Promise.all(jobs).then(go).catch(go);
}
