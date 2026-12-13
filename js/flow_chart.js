/* Seasonal cumulative chart for the week-over-week and processing tables.
   A missing period stays a gap. Nothing is filled in. */
const FLOW_MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const FLOW = {};

function flowMode(id){
  try { return localStorage.getItem('flow-view:'+id)==='chart' ? 'chart' : 'table'; }
  catch(e){ return 'table'; }
}
function setFlowMode(id, mode){
  try { localStorage.setItem('flow-view:'+id, mode==='chart' ? 'chart' : 'table'); } catch(e){}
}
function flowToggleHtml(id){
  const mode = flowMode(id);
  return `<span class="toggle flow-toggle" data-flow-toggle="${escAttr(id)}"><button type="button" class="tbtn${mode==='table'?' active':''}" data-v="table">Table</button><button type="button" class="tbtn${mode==='chart'?' active':''}" data-v="chart">Chart</button></span>`;
}
function registerFlow(id, spec){ FLOW[id] = spec; }

function flowMonthIndex(name){
  const i = {Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12}[name];
  return i || null;
}
function parseMarketingYear(label){
  const m = /^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})/.exec(String(label||''));
  if(!m) return null;
  return {month: flowMonthIndex(m[1]), year: +m[2], label: label};
}
function flowUtc(year, month, day){
  return new Date(Date.UTC(year, month-1, day||1));
}
function flowIso(d){
  const z = n => String(n).padStart(2,'0');
  return d.getUTCFullYear()+'-'+z(d.getUTCMonth()+1)+'-'+z(d.getUTCDate());
}
function firstWeekdayOnOrAfter(year, month, weekday){
  const d = flowUtc(year, month, 1);
  d.setUTCDate(d.getUTCDate() + (weekday - d.getUTCDay() + 7) % 7);
  return d;
}
function fasWeekIndex(iso, my){
  const first = firstWeekdayOnOrAfter(my.year, my.month, 4);
  const d = new Date(String(iso).slice(0,10)+'T00:00:00Z');
  const diff = Math.round((d - first) / 86400000);
  if(diff<0 || diff%7) return null;
  return diff/7;
}
function fridayWeekIndex(iso, startMonth){
  const y = +String(iso).slice(0,4), m = +String(iso).slice(5,7);
  const startYear = m>=startMonth ? y : y-1;
  const first = firstWeekdayOnOrAfter(startYear, startMonth, 5);
  const d = new Date(String(iso).slice(0,10)+'T00:00:00Z');
  const diff = Math.round((d - first) / 86400000);
  if(diff<0 || diff%7) return null;
  return {startYear:startYear, index:diff/7};
}

function preferWeek(prev, next){
  if(!prev) return next;
  if(prev.hashed && !next.hashed) return next;
  if(!prev.hashed && next.hashed) return prev;
  return next.date >= prev.date ? next : prev;
}
function fasYears(weeks, name){
  const years = {};
  Object.keys(weeks||{}).forEach(key=>{
    const day = String(key).slice(0,10);
    if(!/^\d{4}-\d{2}-\d{2}$/.test(day)) return;
    const rec = weeks[key] && weeks[key][name];
    if(!rec || rec.accumulated_exports==null || isNaN(rec.accumulated_exports)) return;
    const my = parseMarketingYear(rec.mkt_year);
    if(!my) return;
    const idx = fasWeekIndex(day, my);
    if(idx==null || idx>53) return;
    const bag = years[my.label] || (years[my.label] = {label:my.label, year:my.year, month:my.month, weeks:{}});
    bag.weeks[idx] = preferWeek(bag.weeks[idx], {
      date: day,
      acc: Number(rec.accumulated_exports),
      weekly: rec.weekly_exports==null || isNaN(rec.weekly_exports) ? null : Number(rec.weekly_exports),
      hashed: String(key).length>10
    });
  });
  return years;
}
function yearStamp(bag){ return bag.year*12 + bag.month; }
function finalAcc(bag){
  const idxs = Object.keys(bag.weeks).map(Number);
  if(!idxs.length) return null;
  const last = Math.max.apply(null, idxs);
  const pt = bag.weeks[last];
  if(!pt || pt.acc==null) return null;
  const need = last<=16 ? 11 : 50;
  if(last<need) return null;
  return pt.acc;
}
function seasonalRows(bags, currentLabel, forecast){
  const list = Object.keys(bags).map(k=>bags[k]).sort((a,b)=>yearStamp(a)-yearStamp(b));
  const cur = bags[currentLabel] || list[list.length-1];
  if(!cur) return {rows:[], seasons:0, pace:false};
  const prior = list.filter(b=>yearStamp(b)<yearStamp(cur)).slice(-5);
  const ya = prior.length ? prior[prior.length-1] : null;
  let maxIdx = 0;
  list.forEach(b=>Object.keys(b.weeks).forEach(i=>{ if(+i>maxIdx) maxIdx = +i; }));
  const complete = prior.filter(b=>finalAcc(b)!=null);
  const paceOn = forecast!=null && !isNaN(forecast) && complete.length>=5;
  const rows = [];
  for(let i=0;i<=maxIdx;i++){
    const curW = cur.weeks[i];
    const yaW = ya && ya.weeks[i];
    const vals = prior.map(b=>b.weeks[i] && b.weeks[i].acc).filter(v=>v!=null);
    let pace = null;
    if(paceOn){
      const shares = [];
      complete.forEach(b=>{
        const pt = b.weeks[i];
        const fin = finalAcc(b);
        if(pt && pt.acc!=null && fin) shares.push(pt.acc/fin);
      });
      if(shares.length) pace = forecast * shares.reduce((a,b)=>a+b,0) / shares.length;
    }
    rows.push({
      index: i,
      week: i+1,
      date: (curW && curW.date) || (yaW && yaW.date) || '',
      cur: curW && curW.acc!=null ? curW.acc : null,
      ya: yaW && yaW.acc!=null ? yaW.acc : null,
      barCur: curW ? curW.weekly : null,
      barYa: yaW ? yaW.weekly : null,
      min: vals.length ? Math.min.apply(null, vals) : null,
      max: vals.length ? Math.max.apply(null, vals) : null,
      avg: vals.length ? vals.reduce((a,b)=>a+b,0)/vals.length : null,
      pace: pace
    });
  }
  return {rows:rows, seasons:prior.length, pace:paceOn, current:cur.label, last: ya && ya.label};
}

function monthKey(year, month){
  return year+'-'+String(month).padStart(2,'0');
}
function monthlyBags(points, startMonth){
  const by = {};
  (points||[]).forEach(p=>{
    if(!p || !p.period || p.value==null || isNaN(p.value)) return;
    by[p.period] = Number(p.value);
  });
  const years = {};
  Object.keys(by).forEach(period=>{
    const y = +period.slice(0,4), m = +period.slice(5,7);
    const startYear = m>=startMonth ? y : y-1;
    const bag = years[startYear] || (years[startYear] = {label:String(startYear), year:startYear, month:startMonth, weeks:{}});
    let idx = m - startMonth;
    if(idx<0) idx += 12;
    bag.weeks[idx] = {date:period, value:by[period]};
  });
  Object.keys(years).forEach(key=>{
    const bag = years[key];
    let run = 0, gap = false;
    for(let i=0;i<12;i++){
      const pt = bag.weeks[i];
      if(!pt || gap){ gap = true; if(pt) pt.acc = null; continue; }
      run += pt.value;
      pt.acc = run;
      pt.weekly = pt.value;
    }
  });
  return years;
}
function weeklyBags(points, startMonth){
  const by = {};
  (points||[]).forEach(p=>{
    if(!p || !p.period || p.value==null || isNaN(p.value)) return;
    by[p.period] = Number(p.value);
  });
  const years = {};
  Object.keys(by).forEach(period=>{
    const info = fridayWeekIndex(period, startMonth);
    if(!info) return;
    const bag = years[info.startYear] || (years[info.startYear] = {label:String(info.startYear), year:info.startYear, month:startMonth, weeks:{}});
    const prev = bag.weeks[info.index];
    if(!prev || period>=prev.date){
      bag.weeks[info.index] = {date:period, value:by[period], weekly:by[period]};
    }
  });
  Object.keys(years).forEach(key=>{
    const bag = years[key];
    const idxs = Object.keys(bag.weeks).map(Number);
    const max = idxs.length ? Math.max.apply(null, idxs) : -1;
    let run = 0, gap = false;
    for(let i=0;i<=max;i++){
      const pt = bag.weeks[i];
      if(!pt || gap){ gap = true; if(pt) pt.acc = null; continue; }
      run += pt.value;
      pt.acc = run;
    }
  });
  return years;
}
function flowLatest(rows){
  for(let i=rows.length-1;i>=0;i--) if(rows[i].cur!=null) return rows[i];
  return null;
}
function flowYoy(cur, ya){
  if(cur==null || ya==null || ya===0) return null;
  return (cur-ya)/ya*100;
}

function flowAxisTicks(lo, hi){
  const span = hi-lo || 1;
  const rough = span/4;
  const pow = Math.pow(10, Math.floor(Math.log10(Math.abs(rough)||1)));
  const step = [1,2,2.5,5,10].map(m=>m*pow).reduce((best,s)=>Math.abs(s-rough)<Math.abs(best-rough)?s:best);
  const out = [];
  for(let v=Math.ceil(lo/step)*step; v<=hi+step*1e-6; v+=step){
    if(v>=lo && v<=hi) out.push(Math.round(v*1000)/1000);
  }
  return out;
}
function drawFlowChart(box, spec){
  if(!box) return;
  const rows = spec && spec.rows || [];
  if(rows.length<2){ box.innerHTML = `<p class="legend-line">${typeof na==='function'?na():'—'}</p>`; return; }
  const unit = spec.unit || '';
  const dec = spec.decimals==null ? 0 : spec.decimals;
  const H = Math.max(box.clientHeight || 0, 280);
  const W = 1000;
  const split = Math.round(H*0.66);
  const top = {l:78, r:16, t:22, b:8};
  const bot = {l:78, r:16, t:split+22, b:28};
  const vals = [];
  rows.forEach(r=>{ [r.min,r.max,r.cur,r.ya,r.avg,r.pace].forEach(v=>{ if(v!=null) vals.push(v); }); });
  let lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  const pad = (hi-lo)*0.08 || 1; lo -= pad; hi += pad;
  const x = i => top.l + (rows.length<2 ? 0 : i/(rows.length-1))*(W-top.l-top.r);
  const y = v => top.t + (hi-v)/(hi-lo)*(split-top.t-top.b);
  const bars = [];
  rows.forEach(r=>{ if(r.barCur!=null) bars.push(r.barCur); if(r.barYa!=null) bars.push(r.barYa); });
  const bHi = Math.max.apply(null, bars.concat([1])) * 1.12;
  const yb = v => bot.t + (bHi-v)/bHi*(H-bot.b-bot.t);
  const fmt = v => v==null ? '—' : Number(v).toLocaleString(undefined,{minimumFractionDigits:dec, maximumFractionDigits:dec});
  const fmtTick = v => {
    const n = Math.abs(v)<1e-6 ? 0 : v;
    return Number(n).toLocaleString(undefined,{maximumFractionDigits: Math.abs(n)>=100 ? 0 : 1});
  };
  const font = "fill:var(--text3);font-size:13px;font-family:'Courier New',Courier,monospace";
  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="100%" role="img" aria-label="${spec.label||'Cumulative'}">`;
  svg += `<text x="${top.l}" y="16" style="${font}">${unit}</text>`;
  flowAxisTicks(lo, hi).forEach(v=>{
    const yy = y(v);
    svg += `<line x1="${top.l}" x2="${W-top.r}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" stroke="var(--border2)" stroke-width="1"/>`;
    svg += `<text x="${top.l-8}" y="${(yy+4).toFixed(1)}" text-anchor="end" style="${font}">${fmtTick(v)}</text>`;
  });
  const bandPts = [];
  rows.forEach((r,i)=>{ if(r.min!=null && r.max!=null) bandPts.push(r); });
  if(bandPts.length){
    const fwd = bandPts.map(r=>x(r.index).toFixed(1)+','+y(r.max).toFixed(1));
    const back = bandPts.slice().reverse().map(r=>x(r.index).toFixed(1)+','+y(r.min).toFixed(1));
    svg += `<polygon points="${fwd.concat(back).join(' ')}" fill="var(--amber)" fill-opacity="0.16" stroke="none"/>`;
  }
  function stroke(pick, color, width, dash){
    let pts = [];
    const flush = ()=>{
      if(!pts.length) return;
      svg += `<polyline fill="none" stroke="${color}" stroke-width="${width}" ${dash?`stroke-dasharray="${dash}"`:''} points="${pts.join(' ')}"/>`;
      pts = [];
    };
    rows.forEach((r,i)=>{
      const v = pick(r);
      if(v==null){ flush(); return; }
      pts.push(x(i).toFixed(1)+','+y(v).toFixed(1));
    });
    flush();
  }
  stroke(r=>r.avg, 'var(--text2)', 1.5, '5 4');
  stroke(r=>r.pace, 'var(--green)', 1.6, '2 3');
  stroke(r=>r.ya, 'var(--text3)', 1.6, '');
  stroke(r=>r.cur, 'var(--amber)', 2.4, '');
  const latest = flowLatest(rows);
  if(latest){
    const yoy = flowYoy(latest.cur, latest.ya);
    if(yoy!=null){
      const lx = x(latest.index), ly = y(latest.cur);
      const text = (yoy>=0?'+':'')+yoy.toFixed(1)+'%';
      const color = yoy>=0 ? 'var(--green)' : 'var(--red)';
      svg += `<text x="${(lx+6).toFixed(1)}" y="${Math.max(16, ly-8).toFixed(1)}" style="fill:${color};font-size:13px;font-weight:700;font-family:'Courier New',Courier,monospace">${text}</text>`;
    }
  }
  let prevMonth = '';
  rows.forEach((r,i)=>{
    const month = r.date ? FLOW_MONTHS[+String(r.date).slice(5,7)-1] : '';
    if(month && month!==prevMonth){
      prevMonth = month;
      svg += `<text x="${x(i).toFixed(1)}" y="${(split+14).toFixed(1)}" text-anchor="middle" style="${font}">${month}</text>`;
    }
  });
  if(spec.barUnit && spec.barUnit!==unit){
    svg += `<text x="8" y="${(split+32).toFixed(1)}" style="${font}">${spec.barUnit}</text>`;
  }
  const slot = rows.length<2 ? 8 : (W-bot.l-bot.r)/rows.length;
  rows.forEach((r,i)=>{
    const cx = x(i);
    const w = Math.max(1, slot*0.32);
    if(r.barYa!=null) svg += `<rect x="${(cx-w-0.5).toFixed(1)}" y="${yb(r.barYa).toFixed(1)}" width="${w.toFixed(1)}" height="${(H-bot.b-yb(r.barYa)).toFixed(1)}" fill="var(--text3)"/>`;
    if(r.barCur!=null) svg += `<rect x="${(cx+0.5).toFixed(1)}" y="${yb(r.barCur).toFixed(1)}" width="${w.toFixed(1)}" height="${(H-bot.b-yb(r.barCur)).toFixed(1)}" fill="var(--amber)"/>`;
  });
  const guideId = 'flow-guide-'+(drawFlowChart._n = (drawFlowChart._n||0)+1);
  svg += `<line id="${guideId}" y1="${top.t}" y2="${H-bot.b}" stroke="var(--amber)" stroke-width="1" visibility="hidden"/>`;
  svg += `</svg><div class="flow-tip" hidden></div>`;
  box.innerHTML = svg;
  const svgEl = box.querySelector('svg');
  const guide = box.querySelector('#'+guideId);
  const tip = box.querySelector('.flow-tip');
  const hide = ()=>{ guide.setAttribute('visibility','hidden'); tip.hidden = true; };
  function showAt(i){
    const r = rows[i];
    const gx = x(i);
    guide.setAttribute('x1', gx.toFixed(1));
    guide.setAttribute('x2', gx.toFixed(1));
    guide.setAttribute('visibility','visible');
    const yoy = flowYoy(r.cur, r.ya);
    const yoyText = yoy==null ? '—' : (yoy>=0?'+':'')+yoy.toFixed(1)+'%';
    const when = spec.weekly ? ('Week '+r.week+(r.date?' · '+r.date:'')) : (r.date||('Month '+(r.index+1)));
    let html = `<b>${when}</b><br>This year ${fmt(r.cur)}<br>Last year ${fmt(r.ya)}<br>YoY ${yoyText}`;
    if(spec.seasons<5) html += `<br>The band uses ${spec.seasons} season${spec.seasons===1?'':'s'}.`;
    if(spec.extra) html += `<br>${spec.extra}`;
    tip.innerHTML = html;
    tip.hidden = false;
    const rect = svgEl.getBoundingClientRect();
    const tipW = tip.offsetWidth || 180;
    let left = (gx/W)*rect.width + 12;
    if(left+tipW > rect.width-4) left = (gx/W)*rect.width - tipW - 12;
    tip.style.left = Math.max(4, left)+'px';
    tip.style.top = '24px';
  }
  svgEl.addEventListener('mousemove', ev=>{
    const rect = svgEl.getBoundingClientRect();
    const px = ((ev.clientX-rect.left)/rect.width)*W;
    if(px<top.l || px>W-top.r){ hide(); return; }
    let best = 0, bestD = 1e9;
    rows.forEach((_,i)=>{ const d = Math.abs(x(i)-px); if(d<bestD){ bestD = d; best = i; } });
    showAt(best);
  });
  svgEl.addEventListener('mouseleave', hide);
}

function bindFlowPanels(root){
  const scope = root || document;
  scope.querySelectorAll('[data-flow]').forEach(panel=>{
    if(panel.dataset.flowBound==='1') return;
    panel.dataset.flowBound = '1';
    const id = panel.getAttribute('data-flow');
    const body = panel.querySelector('.flow-body');
    if(!body) return;
    const table = body.querySelector('table');
    const measured = table ? table.offsetHeight : 0;
    body.style.height = Math.max(measured, 280)+'px';
    const paint = ()=>{
      const mode = flowMode(id);
      panel.querySelectorAll('.flow-toggle .tbtn').forEach(b=>b.classList.toggle('active', b.dataset.v===mode));
      const tableWrap = body.querySelector('.flow-table');
      let chart = body.querySelector('.flow-chart');
      if(!chart){
        chart = document.createElement('div');
        chart.className = 'flow-chart';
        body.appendChild(chart);
      }
      if(mode==='chart'){
        if(tableWrap) tableWrap.style.display = 'none';
        chart.hidden = false;
        drawFlowChart(chart, FLOW[id] || {rows:[]});
      } else {
        chart.hidden = true;
        if(tableWrap) tableWrap.style.display = '';
      }
    };
    panel.querySelectorAll('.flow-toggle .tbtn').forEach(btn=>{
      btn.addEventListener('click', ()=>{ setFlowMode(id, btn.dataset.v); paint(); });
    });
    paint();
  });
}

function fasForecastMt(name){
  const map = {
    'SOYBEANS': ['Soybeans','United States'],
    'CORN - UNMILLED': ['Corn','United States'],
    'ALL WHEAT': ['Wheat','United States'],
    'SOYBEAN OIL': ['Soybean Oil','United States'],
    'SOYBEAN CAKE AND MEAL': ['Soybean Meal','United States'],
    'ALL UPLAND COTTON': ['Cotton','United States']
  };
  const pair = map[name];
  if(!pair || typeof DATA==='undefined' || !DATA || !DATA[pair[0]] || !DATA[pair[0]][pair[1]]) return null;
  const bag = DATA[pair[0]][pair[1]];
  const years = Object.keys(bag).filter(y=>/^\d{4}$/.test(y)).sort();
  const rec = years.length ? bag[years[years.length-1]] : null;
  if(!rec || rec.ex==null || isNaN(rec.ex)) return null;
  return Number(rec.ex) * 1000;
}
function exportFlowSpec(name){
  const weeks = (typeof EXPORTS_HISTORY!=='undefined' && EXPORTS_HISTORY && EXPORTS_HISTORY.weeks) || {};
  const total = (typeof EXPORTS_DATA!=='undefined' && EXPORTS_DATA && EXPORTS_DATA.commodities && EXPORTS_DATA.commodities[name] && EXPORTS_DATA.commodities[name].total) || {};
  const built = seasonalRows(fasYears(weeks, name), total.mkt_year, fasForecastMt(name));
  return {
    rows: built.rows, seasons: built.seasons, pace: built.pace, weekly: true, decimals: 0,
    unit: name==='ALL UPLAND COTTON' ? 'running bales' : 'metric tons',
    barUnit: name==='ALL UPLAND COTTON' ? 'bales' : 't',
    label: name+' exports'
  };
}
function seriesFlowSpec(points, startMonth, weekly, forecast, unit, label, extra){
  const bags = weekly ? weeklyBags(points, startMonth) : monthlyBags(points, startMonth);
  const years = Object.keys(bags).sort();
  const built = seasonalRows(bags, years.length ? years[years.length-1] : '', forecast);
  return {
    rows: built.rows, seasons: built.seasons, pace: built.pace, weekly: !!weekly,
    decimals: 1, unit: unit, barUnit: unit, label: label, extra: extra||''
  };
}
function priorSeason(bags, currentLabel){
  const list = Object.keys(bags).map(k=>bags[k]).sort((a,b)=>yearStamp(a)-yearStamp(b));
  const cur = bags[currentLabel];
  if(!cur) return null;
  const prior = list.filter(b=>yearStamp(b)<yearStamp(cur));
  return prior.length ? prior[prior.length-1] : null;
}
function demandExportRows(name){
  const weeks = (typeof EXPORTS_HISTORY!=='undefined' && EXPORTS_HISTORY && EXPORTS_HISTORY.weeks) || {};
  const total = (typeof EXPORTS_DATA!=='undefined' && EXPORTS_DATA && EXPORTS_DATA.commodities && EXPORTS_DATA.commodities[name] && EXPORTS_DATA.commodities[name].total) || null;
  if(!total || !total.mkt_year) return [];
  const bags = fasYears(weeks, name);
  const cur = bags[total.mkt_year];
  if(!cur) return [];
  const ya = priorSeason(bags, total.mkt_year);
  return Object.keys(cur.weeks).map(Number).sort((a,b)=>b-a).map(i=>{
    const w = cur.weeks[i];
    const p = ya && ya.weeks[i];
    return {
      label: typeof deskDay==='function' ? deskDay(w.date) : w.date,
      value: w.weekly,
      ly: p ? p.weekly : null,
      ytd: w.acc,
      lyYtd: p ? p.acc : null,
      yoy: flowYoy(w.acc, p && p.acc),
      lyLabel: p && p.date && typeof deskDay==='function' ? deskDay(p.date) : ''
    };
  });
}

function cgcExportSpec(cgc, forecast){
  const g = cgc && cgc.grains && cgc.grains.canola;
  if(!g) return {rows:[], seasons:0, weekly:true, unit:'thousand tonnes', label:'Canola exports'};
  const bags = {};
  Object.keys(g).forEach(label=>{
    const s = g[label];
    if(!s || !Array.isArray(s.exp_cy)) return;
    const bag = {label:label, year:+label.slice(0,4), month:8, weeks:{}};
    s.exp_cy.forEach((v,i)=>{
      if(v==null || isNaN(v)) return;
      const wk = s.exp_wk && s.exp_wk[i];
      const date = (cgc.dates && cgc.dates[label] && cgc.dates[label][i]) || '';
      bag.weeks[i] = {date:date, acc:Number(v), weekly: wk==null || isNaN(wk) ? null : Number(wk)};
    });
    bags[label] = bag;
  });
  const built = seasonalRows(bags, cgc.current, forecast);
  return {
    rows: built.rows, seasons: built.seasons, pace: built.pace, weekly: true, decimals: 1,
    unit: 'thousand tonnes', barUnit: 'kt', label: 'Canola exports'
  };
}

if(typeof module!=='undefined' && module.exports){
  module.exports = {
    fasWeekIndex:fasWeekIndex, parseMarketingYear:parseMarketingYear, fasYears:fasYears,
    seasonalRows:seasonalRows, monthlyBags:monthlyBags, weeklyBags:weeklyBags,
    flowYoy:flowYoy, fridayWeekIndex:fridayWeekIndex, demandExportRows:demandExportRows
  };
}
