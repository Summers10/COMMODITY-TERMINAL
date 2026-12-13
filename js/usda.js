/* USDA balances. World rows are only what the file carries from WASDE. */
let usdaSource = 'usda';
const PAST = 5;

function yearList(comm, country){
  const bag = DATA && DATA[comm] && DATA[comm][country];
  if(!bag) return [];
  return Object.keys(bag).filter(y=>/^\d{4}$/.test(y)).sort().slice(-(PAST+1));
}
function allYears(comm){
  const countries = DATA && DATA[comm];
  if(!countries) return [];
  const s = new Set();
  Object.values(countries).forEach(yrs=>Object.keys(yrs).forEach(y=>{ if(/^\d{4}$/.test(y)) s.add(y); }));
  return [...s].sort();
}
function showYears(comm){
  const ys = allYears(comm);
  return ys.slice(-(PAST+1));
}
function numOr(v){ return (v===undefined || v===null || v==='') ? null : v; }
function areaAc(rec, comm){
  if(!rec) return null;
  if(rec.ah_ac!=null) return rec.ah_ac;
  return acresK(numOr(rec.ah));
}
function yieldShown(rec, comm){
  if(!rec) return null;
  if(rec.yl_bu!=null) return rec.yl_bu;
  const yl = numOr(rec.yl);
  if(yl==null) return null;
  if(comm==='Cotton') return null;
  if(NO_BUSHEL_COMMS.has(comm)) return yl;
  return yl * (BU_PER_MT[comm]||36.7437) / ACRES_PER_HA;
}
function vol(rec, key, comm){
  if(!rec) return null;
  return convertVal(numOr(rec[key]), currentUnit, comm);
}
function balanceRows(comm){
  const cotton = comm==='Cotton';
  const lb = NO_BUSHEL_COMMS.has(comm);
  return [
    {k:'area', label: cotton?'Area (1000 ac)':'Area (1000 ac)'},
    {k:'yield', label: cotton?'Yield':(lb?'Yield (lb/ac)':'Yield (bu/ac)'), dec:1},
    {k:'pr', label:'Production'},
    {k:'ts', label:'Total supply'},
    {k:'dc', label: cotton?'Mill use':'Domestic use'},
    {k:'ex', label:'Exports'},
    {k:'es', label:'Ending stocks', cls:'row-ending'},
    {k:'stu', label:'Stocks to use', cls:'row-stu', dec:1},
  ];
}
function rowVal(row, rec, comm, world){
  if(row.k==='area') return areaAc(rec, comm);
  if(row.k==='yield') return yieldShown(rec, comm);
  if(row.k==='stu') return stuOf(rec, world);
  return vol(rec, row.k, comm);
}
function paint(v, dec){
  if(v==null || isNaN(v)) return na();
  if(dec) return Number(v).toFixed(dec) + (dec===1 && arguments[2] ? '%' : '');
  return Math.round(v).toLocaleString();
}
function balanceTable(comm, country, world){
  const years = showYears(comm);
  if(!years.length) return `<p class="legend-line">${na()}</p>`;
  const latest = years[years.length-1];
  const rows = balanceRows(comm);
  const colW = [2.4, ...years.map(()=>1), 1.15, 0.85];
  let html = `<table class="term-table bal-table">${fitColgroup(colW)}<thead><tr><th>Item</th>`;
  years.forEach(y=>{ html += `<th class="${y===latest?'latest':''}">${y}</th>`; });
  html += `<th>${priorHeader()}</th><th>MoM</th></tr></thead><tbody>`;
  rows.forEach(row=>{
    const tip = row.k==='stu' ? ` title="${world ? 'Ending stocks divided by domestic use.' : 'Ending stocks divided by domestic use plus exports.'}"` : '';
    html += `<tr class="${row.cls||''}"><td${tip}>${row.label}</td>`;
    years.forEach(y=>{
      const recd = rec(comm, country, y);
      let v = rowVal(row, recd, comm, world);
      if(row.k==='stu') html += `<td class="${y===latest?'latest':''}">${v==null?na():v.toFixed(1)+'%'}</td>`;
      else html += `<td class="${y===latest?'latest':''}">${paint(v, row.dec||0)}</td>`;
    });
    const curRec = rec(comm, country, latest);
    const p = curRec && curRec._p;
    const cv = rowVal(row, curRec, comm, world);
    const pv = rowVal(row, p, comm, world);
    const ch = (cv!=null && pv!=null) ? cv-pv : null;
    const dec = row.k==='stu' || row.dec ? 1 : 0;
    const ptxt = row.k==='stu' ? (pv==null?na():pv.toFixed(1)+'%') : paint(pv, dec);
    const ctxt = ch==null ? na() : (signed(ch, dec) + (row.k==='stu' && Number(ch.toFixed(1))!==0 ? 'pp' : ''));
    html += `<td class="prior">${ptxt}</td><td class="${dir(ch)}">${ctxt}</td></tr>`;
  });
  html += `</tbody></table>`;
  return html;
}
function exporterTable(comm){
  const countries = DATA[comm] || {};
  const list = (EXPORTERS[comm]||[]).filter(c=>countries[c]);
  const ordered = [...list.filter(c=>c==='United States'), ...list.filter(c=>c!=='United States')];
  if(!ordered.length) return '';
  const years = showYears(comm);
  const latest = years[years.length-1];
  const metrics = [
    {k:'pr', label:'Production'},
    {k:'ex', label:'Exports'},
    {k:'es', label:'Ending stocks'},
    {k:'stu', label:'Stocks to use'},
  ];
  const colW = [2.2, ...years.map(()=>1), 1.1, 0.8];
  let html = `<table class="term-table bal-table">${fitColgroup(colW)}<thead><tr><th>Origin</th>`;
  years.forEach(y=>html += `<th class="${y===latest?'latest':''}">${y}</th>`);
  html += `<th>${priorHeader()}</th><th>MoM</th></tr></thead><tbody>`;
  metrics.forEach(metric=>{
    const tip = metric.k==='stu' ? ' title="Ending stocks divided by domestic use plus exports."' : '';
    html += `<tr class="row-section"><td colspan="${years.length+3}"${tip}>${metric.label}</td></tr>`;
    const names = ordered.concat(['__total']);
    names.forEach(name=>{
      const label = name==='__total' ? 'Listed origins' : name;
      html += `<tr class="${name==='__total'?'row-total':''}"><td>${label}</td>`;
      const vals = years.map(y=>{
        if(name!=='__total'){
          const r = rec(comm, name, y);
          return metric.k==='stu' ? stuOf(r, false) : vol(r, metric.k, comm);
        }
        if(metric.k==='stu') return null;
        let s=0, any=false, miss=false;
        ordered.forEach(c=>{
          const v = vol(rec(comm,c,y), metric.k, comm);
          if(v==null) miss=true; else { s+=v; any=true; }
        });
        return (any && !miss) ? s : null;
      });
      vals.forEach((v,i)=>{
        const txt = metric.k==='stu' ? (v==null?na():v.toFixed(1)+'%') : paint(v,0);
        html += `<td class="${years[i]===latest?'latest':''}">${txt}</td>`;
      });
      html += `<td class="prior">${na()}</td><td>${na()}</td></tr>`;
    });
  });
  html += `</tbody></table>`;
  return html;
}
function importRow(comm){
  const spec = {
    Wheat:['China','im','China imports'],
    Corn:['China','im','China imports'],
    Soybeans:['China','im','China imports'],
    'Rapeseed/Canola':['China','im','China imports'],
    Cotton:['China','im','China imports'],
    Coffee:['European Union','im','EU imports'],
    Sugar:['China','im','China imports'],
  }[comm];
  if(!spec) return '';
  const [country, key, label] = spec;
  const years = showYears(comm);
  if(!years.length || !(DATA[comm]||{})[country]) return '';
  const latest = years[years.length-1];
  let html = `<table class="term-table bal-table">${fitColgroup([2.2,...years.map(()=>1)])}<thead><tr><th>${label}</th>`;
  years.forEach(y=>html += `<th class="${y===latest?'latest':''}">${y}</th>`);
  html += `</tr></thead><tbody><tr><td>${country}</td>`;
  years.forEach(y=>{
    html += `<td class="${y===latest?'latest':''}">${paint(vol(rec(comm,country,y), key, comm),0)}</td>`;
  });
  html += `</tr></tbody></table>`;
  return html;
}
function sheet(title, sub, inner){
  const release = DATA && DATA._meta && DATA._meta.wasde_release;
  const when = release && typeof parseAnyDate==='function' && typeof fmtCaDate==='function' ? fmtCaDate(parseAnyDate(release)) : '';
  return `<div class="panel"><div class="panel-hdr"><span class="panel-title">${title}</span>${sub?`<span class="panel-sub">${sub}</span>`:''}<span class="hdr-end">${asofSpan(when)}${usdaProv()}</span></div>${inner}</div>`;
}

function cgcPrevYear(cy){
  const s = parseInt(String(cy||'').slice(0,4), 10);
  if(!s) return null;
  return (s-1)+'-'+s;
}
function cgcNum(v){
  return (v==null || v==='' || isNaN(Number(v))) ? null : Number(v);
}
function cgcYoy(cur, prev){
  if(cur==null || prev==null || prev===0) return null;
  return (cur/prev - 1)*100;
}
function cgcYoyCell(cur, prev){
  const ch = cgcYoy(cur, prev);
  if(ch==null) return `<td>${na()}</td>`;
  const cls = ch>=0 ? 'cftc-up' : 'cftc-dn';
  return `<td class="${cls}">${(ch>=0?'+':'')+ch.toFixed(1)}%</td>`;
}
function renderCgc(){
  const h = CGC && CGC.headline && CGC.headline.grains && CGC.headline.grains.canola;
  const g = CGC && CGC.grains && CGC.grains.canola;
  const cur = CGC && CGC.current;
  const when = (CGC && CGC.latest_date && typeof outlookDay==='function') ? outlookDay(CGC.latest_date) : '';
  const lines = [
    'Canadian Grain Commission Grain Statistics Weekly, canola.',
    'Each week is a published Grain Statistics Weekly figure.',
    h ? `Week ${CGC.latest_week} ending ${CGC.latest_date}.` : 'Release: —',
    'Last fetch: '+fmtStamp(CGC && CGC.updated)
  ];
  let inner;
  if(!h || !g || !cur){
    inner = `<p class="legend-line">${na()}</p>`;
  } else {
    const series = g[cur] || {};
    const prior = g[cgcPrevYear(cur)] || {};
    const n = CGC.latest_week || 0;
    const start = Math.max(1, n-7);
    const yoyTip = 'Calculated. Crop year to date vs same week last year.';
    const stkTip = 'Calculated. Commercial stocks vs the same week last year.';
    const weights = [1.55, 0.82, 0.95, 0.7, 0.82, 0.95, 0.7, 0.82, 0.95, 0.7, 0.88, 0.7];
    inner = `<table class="term-table bal-table cgc-wow">${fitColgroup(weights)}<thead><tr><th>Week ending</th>`;
    inner += `<th class="grp-l">Deliv wk</th><th>Deliv CY</th><th title="${yoyTip}">YoY</th>`;
    inner += `<th class="grp-l" title="Domestic disappearance this week">Dom wk</th><th title="Domestic disappearance, crop year to date">Dom CY</th><th title="${yoyTip}">YoY</th>`;
    inner += `<th class="grp-l">Exp wk</th><th>Exp CY</th><th title="${yoyTip}">YoY</th>`;
    inner += `<th class="grp-l">Stocks</th><th title="${stkTip}">YoY</th></tr></thead><tbody>`;
    function at(bag, key, idx, official){
      if(official!=null && idx===n-1 && bag===series) return cgcNum(official);
      const arr = bag && bag[key];
      return (arr && arr[idx]!=null) ? cgcNum(arr[idx]) : null;
    }
    function kt(v){ return v==null ? na() : v.toLocaleString(); }
    for(let w=n; w>=start; w--){
      const i=w-1;
      const dt = (CGC.dates[cur]||[])[i] || na();
      const delCy = at(series, 'del_cy', i, h.del_cy);
      const domCy = at(series, 'dom_cy', i, h.dom_cy);
      const expCy = at(series, 'exp_cy', i, h.exp_cy);
      const stk = at(series, 'stk', i, h.stk);
      inner += `<tr class="${w===n?'row-ending':''}"><td>${dt}</td>`;
      inner += `<td class="grp-l">${kt(at(series,'del_wk',i,h.del_wk))}</td><td>${kt(delCy)}</td>${cgcYoyCell(delCy, at(prior,'del_cy',i))}`;
      inner += `<td class="grp-l">${kt(at(series,'dom_wk',i,h.dom_wk))}</td><td>${kt(domCy)}</td>${cgcYoyCell(domCy, at(prior,'dom_cy',i))}`;
      inner += `<td class="grp-l">${kt(at(series,'exp_wk',i,h.exp_wk))}</td><td>${kt(expCy)}</td>${cgcYoyCell(expCy, at(prior,'exp_cy',i))}`;
      inner += `<td class="grp-l">${kt(stk)}</td>${cgcYoyCell(stk, at(prior,'stk',i))}</tr>`;
    }
    inner += `</tbody></table>`;
  }
  const forecast = (typeof SD!=='undefined' && SD && SD.crops && SD.crops.canola && SD.crops.canola.years)
    ? (SD.crops.canola.years[SD.crops.canola.forecast_year]||{}).exp : null;
  const ready = !!(h && g && cur);
  if(ready && typeof registerFlow==='function') registerFlow('cgc:exports', cgcExportSpec(CGC, forecast));
  const toggle = ready && typeof flowToggleHtml==='function' ? flowToggleHtml('cgc:exports') : '';
  const body = ready ? `<div class="flow-body"><div class="flow-table">${inner}</div></div>` : inner;
  lines.push('Chart: export crop-year cumulative. This year, last year, and the min-max of earlier seasons. The pace line is the AAFC export forecast times the five-year average seasonal share, when five complete seasons are on file.');
  return `<div class="panel"${ready?' data-flow="cgc:exports"':''}><div class="panel-hdr"><span class="panel-title">CGC canola</span><span class="hdr-end">${toggle}${provMark(lines, null, when)}</span></div>${body}</div>`;
}

window.syncCgcToggle = function(){};
