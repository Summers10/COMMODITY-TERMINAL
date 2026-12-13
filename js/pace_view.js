/* Pace tables and the balance-sheet pace column. Maths live in js/pace.js. */
const FAS_BALANCE = {Wheat:'ALL WHEAT', Corn:'CORN - UNMILLED', Soybeans:'SOYBEANS'};
const FAS_CLASS = {
  'WHEAT - HARD RED WINTER':'Hard Red Winter',
  'WHEAT - HARD RED SPRING':'Hard Red Spring',
  'WHEAT - SOFT RED WINTER':'Soft Red Winter',
  'WHEAT - WHITE':'White',
  'WHEAT - DURUM':'Durum'
};
const CLASS_FAS = {
  'Hard Red Winter':'WHEAT - HARD RED WINTER',
  'Hard Red Spring':'WHEAT - HARD RED SPRING',
  'Soft Red Winter':'WHEAT - SOFT RED WINTER',
  'White':'WHEAT - WHITE',
  'Durum':'WHEAT - DURUM'
};
const FAS_COMMODITY = {
  'ALL WHEAT':'Wheat',
  'CORN - UNMILLED':'Corn',
  'SOYBEANS':'Soybeans',
  'SOYBEAN CAKE AND MEAL':'Soybean Meal',
  'SOYBEAN OIL':'Soybean Oil'
};
const EARLY_TIP = 'Early crop year, projection unreliable';

function paceRound(v, dec){
  const f = Math.pow(10, dec);
  return Math.round(v * f) / f;
}
function paceText(v, dec){
  if(v==null || isNaN(v)) return null;
  const r = paceRound(v, dec);
  return r.toLocaleString(undefined, {minimumFractionDigits:dec, maximumFractionDigits:dec});
}
function paceDiffPhrase(delta, dec, stu){
  if(delta==null || isNaN(delta)) return 'The published estimate is not on this row.';
  const r = Number(delta.toFixed(dec));
  if(r===0) return 'Same as the published estimate.';
  const mag = stu ? Math.abs(r).toFixed(1)+' percentage points' : (dec ? Math.abs(r).toFixed(dec) : Math.abs(Math.round(r)).toLocaleString());
  return mag+(r>0?' above the published estimate.':' below the published estimate.');
}
function paceStatPhrase(stats, show){
  if(!stats) return '';
  const qty = v => {
    if(v==null || isNaN(Number(v))) return '—';
    const shown = show ? show(v) : v;
    if(shown==null || isNaN(Number(shown))) return '—';
    const dec = Math.abs(shown - Math.round(shown)) < 0.05 ? 0 : 1;
    return paceText(shown, dec);
  };
  const pct = v => (v==null || isNaN(Number(v))) ? '—' : paceText(v, 1)+'%';
  const ytd = qty(stats.ytd)+(stats.unit ? ' '+stats.unit : '');
  const head = stats.label ? stats.label+'. ' : '';
  const early = stats.early ? ' '+EARLY_TIP+'.' : '';
  return head+'YTD '+ytd+'. Forecast '+qty(stats.forecast)+'. '+pct(stats.pct)+' done. 5-yr '+pct(stats.sharePct)+'. Projection '+qty(stats.projection)+'.'+early;
}
function shipmentStats(seriesName){
  if(!seriesName || typeof buildSeriesPace!=='function' || !EXPORTS_DATA || !EXPORTS_DATA.commodities || !EXPORTS_DATA.commodities[seriesName]) return null;
  if(FAS_CLASS[seriesName] && (typeof WHEAT_CLASS==='undefined' || WHEAT_CLASS===null) && typeof loadWheatClass==='function') loadWheatClass();
  const total = EXPORTS_DATA.commodities[seriesName].total || {};
  const cotton = seriesName.indexOf('COTTON')>=0;
  const forecast1000 = cotton ? null : wasdeForecast1000(seriesName);
  const built = buildSeriesPace(commodityHistory(seriesName), total, forecast1000==null ? null : forecast1000*1000);
  const m = built && built.shipments;
  if(!m) return null;
  const scale = cotton ? 1 : 1000;
  const down = v => v==null ? null : v/scale;
  return {
    ytd: down(m.ytd),
    forecast: down(m.forecast),
    pct: m.pct,
    sharePct: m.sharePct,
    projection: m.projectionReason==='early' ? null : down(m.projection),
    early: m.projectionReason==='early',
    unit: cotton ? 'running bales' : ''
  };
}
function cgcStats(metrics, label){
  if(!metrics) return null;
  return {
    label: label||'',
    ytd: metrics.ytd,
    forecast: metrics.forecast,
    pct: metrics.pct,
    sharePct: metrics.sharePct,
    projection: metrics.projectionReason==='early' ? null : metrics.projection,
    early: metrics.projectionReason==='early'
  };
}
function componentStats(comm){
  const spec = comm==='Soybeans' ? ['soy','Soybeans crushed','Crush']
    : comm==='Corn' ? ['corn_alcohol','Corn for fuel alcohol','Fuel alcohol'] : null;
  if(!spec || typeof PROCESSING==='undefined' || !PROCESSING || !PROCESSING[spec[0]]) return null;
  const rows = PROCESSING[spec[0]].rows || [];
  let row = null;
  rows.forEach(item=>{ if(item && item.label===spec[1]) row = item; });
  const pace = row && row.pace;
  if(!pace) return null;
  const per = (typeof BU_PER_MT!=='undefined' && BU_PER_MT[comm]) || null;
  if(!per) return null;
  const to = v => (v==null || isNaN(Number(v))) ? null : Number(v)*1000/per;
  return {
    label: spec[2],
    ytd: to(pace.ytd),
    forecast: to(pace.forecast),
    pct: pace.pct_of_forecast==null ? null : Number(pace.pct_of_forecast)*100,
    sharePct: pace.avg_share==null ? null : Number(pace.avg_share)*100,
    projection: to(pace.implied)
  };
}
function paceStatOpen(text){
  if(!text) return {cls:'', attr:''};
  const safe = escAttr(text);
  return {cls:' pace-stat', attr:` title="${safe}" data-pace="${safe}"`};
}
function paceButton(){
  return `<button type="button" class="pace-btn${paceOn?' on':''}" aria-pressed="${paceOn?'true':'false'}">Pace</button>`;
}
function paceEligible(kind, id){
  if(kind==='origin' && id==='United States') return true;
  if(kind==='class' || kind==='cgcbal') return true;
  return false;
}
function commodityHistory(name){
  const weeks = (typeof EXPORTS_HISTORY!=='undefined' && EXPORTS_HISTORY && EXPORTS_HISTORY.weeks) || {};
  const out = {};
  Object.keys(weeks).forEach(iso=>{ if(weeks[iso] && weeks[iso][name]) out[iso] = weeks[iso][name]; });
  return out;
}
function marketingYear(seriesName){
  const total = EXPORTS_DATA && EXPORTS_DATA.commodities && EXPORTS_DATA.commodities[seriesName] && EXPORTS_DATA.commodities[seriesName].total;
  if(!total || !total.mkt_year) return null;
  const head = String(total.mkt_year).split('/')[0].trim().split(/\s+/);
  const year = parseInt(head[1], 10);
  return year || null;
}
function wasdeForecast1000(seriesName){
  if(!seriesName || seriesName.indexOf('COTTON')>=0) return null;
  const year = marketingYear(seriesName);
  if(FAS_CLASS[seriesName]){
    const series = (typeof WHEAT_CLASS!=='undefined' && WHEAT_CLASS && WHEAT_CLASS.series) ? WHEAT_CLASS.series[FAS_CLASS[seriesName]] : null;
    const ex = series && year && series[String(year)] && series[String(year)].ex;
    if(ex==null) return null;
    return ex * 1000 / BU_PER_MT.Wheat;
  }
  const comm = FAS_COMMODITY[seriesName];
  const bag = comm && DATA && DATA[comm] && DATA[comm]['United States'];
  const rec = bag && year && bag[String(year)];
  if(!rec || rec.ex==null) return null;
  return Number(rec.ex);
}
function seriesProjection1000(seriesName, forecast1000){
  if(!seriesName || !EXPORTS_DATA || !EXPORTS_DATA.commodities || !EXPORTS_DATA.commodities[seriesName]) return null;
  if(forecast1000==null) return {v:null, reason:'missing'};
  const total = EXPORTS_DATA.commodities[seriesName].total;
  const built = buildSeriesPace(commodityHistory(seriesName), total, forecast1000*1000);
  const m = built.shipments;
  if(m.projectionReason==='early') return {early:true, v:null};
  if(m.projection==null) return {v:null, reason:m.projectionReason||'missing'};
  return {v:m.projection/1000, kind:'calculated', note:'Seasonal projection of FAS shipments against the WASDE export forecast.'};
}
function modelNote(model){
  if(!model) return '';
  return [model.source, model.as_of].filter(Boolean).join(', ');
}
function modelYield(comm, model){
  if(!model) return null;
  if(comm==='Cotton' || comm==='Coffee' || (typeof NO_BUSHEL_COMMS!=='undefined' && NO_BUSHEL_COMMS.has(comm))) return model.yield_lb_ac!=null ? model.yield_lb_ac : null;
  return model.yield_bu_ac!=null ? model.yield_bu_ac : null;
}
function modelProduction(comm, model){
  if(!model || model.production_1000mt==null) return null;
  if(comm==='Cotton' || comm==='Coffee') return null;
  return model.production_1000mt;
}
const MODEL_HOVER = 'Model estimate (trend + condition).';
function harvestedThousandAcres(rec){
  if(!rec) return null;
  if(rec.ah_ac!=null && !isNaN(Number(rec.ah_ac))) return Number(rec.ah_ac);
  if(typeof acresK==='function') return acresK(getRaw(rec,'ah'));
  return null;
}
function yieldModelRow(comm, country, year){
  if(typeof YIELD_MODEL==='undefined' || !YIELD_MODEL || !Array.isArray(YIELD_MODEL.rows)) return null;
  let found = null;
  YIELD_MODEL.rows.forEach(row=>{
    if(!row || row.commodity!==comm || row.country!==country) return;
    const rowYear = row.year;
    if(rowYear!=null && rowYear!=='' && year!=null && year!==''){
      const text = String(rowYear), want = String(year);
      if(!(text===want || text.slice(0,4)===want || want.slice(0,4)===text.slice(0,4))) return;
    }
    found = row;
  });
  return found;
}
function yieldHover(comm, country, year){
  if(typeof yieldBreakdown!=='function') return '';
  return yieldBreakdown(yieldModelRow(comm, country, year)) || '';
}
function modelCrop(comm, country, year, area){
  if(typeof paceYieldProduction!=='function' || typeof YIELD_MODEL==='undefined' || !YIELD_MODEL) return null;
  if(comm==='Cotton') return paceYieldProduction(YIELD_MODEL, comm, country, year, area, 480, 'yield_lb_ac');
  const per = (typeof BU_PER_MT!=='undefined' && BU_PER_MT[comm]) || null;
  if(!per) return null;
  return paceYieldProduction(YIELD_MODEL, comm, country, year, area, per, 'yield_bu_ac');
}
function paceShortfallCells(){
  const mark = '<span class="na" title="Pace use exceeds supply">—</span>';
  return `<td class="grp-l">${mark}</td><td>${mark}</td>`;
}
function stockItem(stocks, valueKey, note){
  if(!stocks) return null;
  if(stocks.shortfall) return {v:null, implied:true, shortfall:true, note:stocks.note};
  const v = stocks[valueKey];
  if(v==null) return null;
  return {v:v, implied:true, note:note};
}
function cellLead(item){
  if(item && item.kind==='crop report') return 'Crop reports. ';
  return item && item.kind==='model' ? MODEL_HOVER+' ' : 'Pace-implied. ';
}
function thousandNote(v){
  if(v==null || isNaN(v)) return '';
  return Math.round(v).toLocaleString()+' thousand tonnes';
}
function usPacePack(comm, country, year){
  const rec = DATA && DATA[comm] && DATA[comm][country] && DATA[comm][country][year];
  if(!rec) return null;
  const bs = getRaw(rec,'bs'), prPub = getRaw(rec,'pr'), im = getRaw(rec,'im');
  const dcPub = getRaw(rec,'dc'), exPub = getRaw(rec,'ex');
  const modeled = modelCrop(comm, country, year, harvestedThousandAcres(rec));
  const yldSub = !!(modeled && modeled.yield_per_ac!=null);
  const breakdown = yieldHover(comm, country, year);
  const prSub = !!(modeled && modeled.production!=null);
  const pr = prSub ? modeled.production : prPub;
  const balanceName = FAS_BALANCE[comm];
  const seriesName = balanceName || (typeof FAS_SERIES!=='undefined' && FAS_SERIES[comm] && FAS_SERIES[comm][0]);
  const exp = balanceName ? seriesProjection1000(balanceName, wasdeForecast1000(balanceName)) : null;
  const exportStats = seriesName ? shipmentStats(seriesName) : null;
  const exSub = !!(exp && exp.v!=null && !exp.early);
  const ex = exSub ? exp.v : exPub;
  const nass = (typeof nassUsePace==='function') ? nassUsePace(PROCESSING, comm) : null;
  const dcSub = !!(nass && nass.forecast_1000mt!=null && nass.value_1000mt!=null && dcPub!=null);
  const dc = dcSub ? paceDomestic(dcPub, nass.forecast_1000mt, nass.value_1000mt) : dcPub;
  const ended = paceBalance(bs, pr, im, dc, ex);
  const stocks = typeof paceStocks==='function' ? paceStocks(ended && ended.end, ended && ended.stu) : null;
  const substituted = exSub || dcSub || prSub;
  const bits = [];
  if(prSub) bits.push('production is published area harvested times the model yield');
  if(exSub) bits.push('exports are the seasonal projection of FAS shipments');
  if(dcSub) bits.push('domestic use keeps the published total, with '+nass.label+' replaced by its pace');
  if(!bits.length) bits.push('no pace figure replaced a published line');
  const flow = bits[0].charAt(0).toUpperCase()+bits.join(', and ').slice(1)+'. Ending stocks are supply minus total use.';
  const dcNote = dcSub
    ? 'Published domestic use minus the WASDE '+nass.label.toLowerCase()+' ('+thousandNote(nass.forecast_1000mt)+'), plus the pace ('+thousandNote(nass.value_1000mt)+'). '+(nass.note||'')
    : '';
  return {
    exportStats: exportStats,
    useStats: componentStats(comm),
    yield: yldSub ? {v:modeled.yield_per_ac, implied:true, kind:'model', note:MODEL_HOVER, breakdown:breakdown} : (breakdown ? {implied:false, breakdown:breakdown} : null),
    pr: prSub ? {v:pr, implied:true, kind:'model', note:MODEL_HOVER+' Published area harvested times the model yield.'} : null,
    supply: prSub && ended ? {v:ended.supply, implied:true, note:flow} : null,
    ex: exSub ? {v:ex, implied:true, note:'Seasonal projection of FAS shipments replaced the published export estimate.'} : null,
    dc: dcSub ? {v:dc, implied:true, note:dcNote} : null,
    use: substituted && ended ? {v:ended.use, implied:true, note:flow} : null,
    es: substituted ? stockItem(stocks, 'end', flow) : null,
    stu: substituted ? stockItem(stocks, 'stu', flow) : null
  };
}
function paceItemForRow(comm, row, pack){
  if(!pack) return null;
  if(row.type==='stu_pctile' || row.area) return null;
  if(row.yield) return pack.yield;
  if(row.key==='pr') return pack.pr;
  if(row.key==='ex') return pack.ex;
  if(row.key==='dc') return pack.dc;
  if(row.key==='es') return pack.es;
  if(row.type==='stu') return pack.stu;
  if(row.type==='total'){
    const isUse = row.keys.indexOf('ex')>=0 || (row.keys.length===1 && row.keys[0]==='dc');
    return isUse ? pack.use : pack.supply;
  }
  return null;
}
function balanceEstimateCells(row, published, title){
  let text = na();
  if(published!=null){
    if(row.type==='stu_pctile' && typeof ordinal==='function') text = ordinal(published);
    else if(row.type==='stu') text = fmtStu(published);
    else if(row.yield) text = fmt2(published);
    else text = fmt(published);
  }
  const dec = (row.type==='stu' || row.yield) ? 1 : 0;
  const cText = published==null || row.type==='stu_pctile' ? (published==null ? na() : '0') : fmtChg(0, dec);
  const open = paceStatOpen(title);
  return `<td class="grp-l${open.cls}"${open.attr}>${text}</td><td>${cText}</td>`;
}
function balancePaceCells(comm, row, latestRec, pacePack, valFromYd, publishedOverride){
  const published = row.type==='stu_pctile' ? publishedOverride : valFromYd(row, latestRec);
  const item = paceItemForRow(comm, row, pacePack);
  const stats = pacePack && (row.key==='ex' ? pacePack.exportStats : (row.key==='dc' ? pacePack.useStats : null));
  const show = v => (typeof convertVal==='function') ? convertVal(v, currentUnit, comm) : v;
  const phrase = (row.yield && item && item.breakdown) ? item.breakdown : paceStatPhrase(stats, show);
  if(item && item.shortfall) return paceShortfallCells();
  if(row.type==='stu_pctile' || !item || !item.implied || item.v==null) return balanceEstimateCells(row, published, phrase);
  const shown = row.type==='stu' ? item.v : (row.yield ? item.v : convertVal(item.v, currentUnit, comm));
  const dec = (row.type==='stu' || row.yield) ? 1 : 0;
  const roundShown = v => v==null ? null : (dec ? Number(v.toFixed(dec)) : Math.round(v));
  const delta = (shown!=null && published!=null) ? roundShown(shown)-roundShown(published) : null;
  const text = row.type==='stu' ? fmtStu(shown) : (row.yield ? fmt2(shown) : fmt(shown));
  const bit = item.kind==='model' ? '' : (item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '');
  const extra = item.kind==='model' && item.note && item.note!==MODEL_HOVER ? item.note.replace(MODEL_HOVER,'').trim()+' ' : '';
  const title = (row.yield && item.breakdown)
    ? item.breakdown+' '+paceDiffPhrase(delta, dec, row.type==='stu')
    : (phrase
      ? phrase+' Pace-implied. '+paceDiffPhrase(delta, dec, row.type==='stu')
      : cellLead(item)+extra+bit+paceDiffPhrase(delta, dec, row.type==='stu'));
  const cText = delta==null ? na() : fmtChg(delta, dec)+(row.type==='stu' && Number(delta.toFixed(1))!==0 ? 'pp' : '');
  const open = paceStatOpen(phrase ? title : '');
  const native = phrase ? '' : ` title="${escAttr(title)}"`;
  return `<td class="grp-l${open.cls}"${open.attr}${native}>${text}</td><td class="${chgClass(delta, dec)}" title="${escAttr(cellLead(item)+'Pace minus the published estimate.')}">${cText}</td>`;
}
function projItem(metrics, note){
  if(!metrics) return null;
  if(metrics.projectionReason==='early') return {early:true};
  if(metrics.projection==null) return null;
  return {v:metrics.projection, kind:'calculated', note:note};
}
function canadaPacePack(){
  const crop = SD && SD.crops && SD.crops.canola;
  if(!crop || !CGC) return null;
  const rec = crop.years[crop.forecast_year];
  if(!rec) return null;
  const expM = cgcPaceRow(CGC, 'exp_cy', 'exp_wk', rec.exp);
  const crushM = cgcPaceRow(CGC, 'dom_cy', 'dom_wk', rec.fi);
  const expItem = projItem(expM, 'Seasonal projection of CGC exports replaced the AAFC export estimate.');
  const crushItem = projItem(crushM, 'Seasonal projection of CGC domestic disappearance replaced AAFC food and industrial use. This is the crush measure.');
  const expPub = canadaPublished(rec, 'exp');
  const domPub = canadaPublished(rec, 'dom');
  const fi = canadaPublished(rec, 'fi');
  const expSub = !!(expItem && expItem.v!=null);
  const crushSub = !!(crushItem && crushItem.v!=null);
  const exp = expSub ? expItem.v : expPub;
  const dom = crushSub ? paceDomestic(domPub, fi, crushItem.v) : domPub;
  const supplyPub = rec.supply!=null ? Number(rec.supply) : null;
  const beg = typeof canadaLine==='function' ? canadaLine(rec, {k:'beg'}).v : null;
  const prodPub = canadaPublished(rec, 'prod');
  const imp = canadaPublished(rec, 'imp');
  const area = typeof canadaLine==='function' ? canadaLine(rec, {kind:'area'}).v : null;
  const year = crop.forecast_year;
  const modeled = modelCrop('Rapeseed/Canola', 'Canada', year, area) || modelCrop('Canola', 'Canada', year, area);
  const yldSub = !!(modeled && modeled.yield_per_ac!=null);
  const breakdown = yieldHover('Rapeseed/Canola', 'Canada', year) || yieldHover('Canola', 'Canada', year);
  const prSub = !!(modeled && modeled.production!=null);
  const prod = prSub ? modeled.production : prodPub;
  const ended = paceBalance(beg, prod, imp, dom, exp, prSub ? null : supplyPub);
  const stocks = typeof paceStocks==='function' ? paceStocks(ended && ended.end, ended && ended.stu) : null;
  const substituted = expSub || crushSub || prSub;
  const bits = [];
  if(prSub) bits.push(modeled.basis==='crop reports'
    ? 'production is the national harvested area on the sheet times the crop-report yield'
    : 'production is published area harvested times the model yield');
  if(expSub) bits.push('exports are the CGC seasonal projection');
  if(crushSub) bits.push('food and industrial use is the CGC crush pace');
  const stockLine = prSub ? 'Ending stocks are beginning stocks plus model production plus imports, minus total use.' : 'Ending stocks are published supply minus total use.';
  const flow = (bits.join(', and ').replace(/^./, s=>s.toUpperCase())||'No pace figure replaced a published line')+'. '+stockLine;
  return {
    exportStats: cgcStats(expM, ''),
    crushStats: cgcStats(crushM, 'Crush'),
    yield: yldSub ? {v:modeled.yield_per_ac, implied:true, kind:modeled.basis==='crop reports'?'crop report':'model', note:modeled.note||MODEL_HOVER, breakdown:breakdown} : (breakdown ? {implied:false, breakdown:breakdown} : null),
    prod: prSub ? {v:prod, implied:true, kind:modeled.basis==='crop reports'?'crop report':'model', note:modeled.basis==='crop reports' ? (modeled.note||'Model estimate.') : (modeled.note||MODEL_HOVER)+' Published area harvested times that yield.'} : null,
    supply: prSub && ended ? {v:ended.supply, implied:true, note:flow} : null,
    exp: expSub ? Object.assign({implied:true}, expItem) : null,
    ind: crushSub ? Object.assign({implied:true}, crushItem) : null,
    dom: crushSub && dom!=null ? {v:dom, implied:true, note:'Published domestic use, with food and industrial replaced by the crush pace.'} : null,
    total_use: substituted && ended ? {v:ended.use, implied:true, note:flow} : null,
    end: substituted ? stockItem(stocks, 'end', flow) : null,
    su: substituted ? stockItem(stocks, 'stu', flow) : null
  };
}
function canadaPaceItem(row, pack){
  if(!pack) return null;
  if(row.kind==='yield') return pack.yield;
  if(row.kind==='area') return null;
  if(row.k==='prod') return pack.prod;
  if(row.k && pack[row.k]) return pack[row.k];
  return null;
}
function canadaPacePair(row, pack, published){
  const item = canadaPaceItem(row, pack);
  const stats = pack && (row.k==='exp' ? pack.exportStats : (row.k==='ind' ? pack.crushStats : null));
  const show = v => (row.vol && currentUnit==='bu' && typeof convertVal==='function') ? convertVal(v, 'bu', 'Rapeseed/Canola') : v;
  const phrase = paceStatPhrase(stats, show);
  if(item && item.shortfall) return paceShortfallCells();
  if(!item || !item.implied || item.v==null){
    const text = typeof canadaText==='function' ? canadaText(published, row) : na();
    const chg = published==null ? na() : canadaChgText(0, row);
    const tip = (row.kind==='yield' && item && item.breakdown) ? item.breakdown : phrase;
    const open = paceStatOpen(tip);
    return `<td class="grp-l${open.cls}"${open.attr}>${text}</td><td>${chg}</td>`;
  }
  const shown = canadaShown(item.v, row);
  const base = canadaShown(published, row);
  const delta = (shown!=null && base!=null) ? shown-base : null;
  const dec = (row.pct || row.kind==='yield' || (row.vol && currentUnit!=='bu')) ? 1 : 0;
  const bit = item.kind==='model' ? '' : (item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '');
  const extra = item.kind==='model' && item.note && item.note!==MODEL_HOVER ? item.note.replace(MODEL_HOVER,'').trim()+' ' : '';
  const title = (row.kind==='yield' && item.breakdown)
    ? item.breakdown+' '+paceDiffPhrase(delta, dec, !!row.pct)
    : (phrase
      ? phrase+' Pace-implied. '+paceDiffPhrase(delta, dec, !!row.pct)
      : cellLead(item)+extra+bit+paceDiffPhrase(delta, dec, !!row.pct));
  const chgLead = cellLead(item)+'Pace minus the published estimate.';
  const yieldTip = row.kind==='yield' && item.breakdown;
  const open = paceStatOpen((yieldTip || phrase) ? title : '');
  const native = (yieldTip || phrase) ? '' : ` title="${escAttr(title)}"`;
  return `<td class="grp-l${open.cls}"${open.attr}${native}>${canadaText(item.v, row)}</td><td class="${chgClass(delta, dec)}" title="${escAttr(chgLead)}">${canadaChgText(delta, row)}</td>`;
}
function wheatClassPacePack(className, year){
  const fas = CLASS_FAS[className];
  const proj = fas ? seriesProjection1000(fas, wasdeForecast1000(fas)) : null;
  const rawStats = fas ? shipmentStats(fas) : null;
  const toMb = v => v==null ? null : v * BU_PER_MT.Wheat / 1000;
  const series = WHEAT_CLASS && WHEAT_CLASS.series && WHEAT_CLASS.series[className] && WHEAT_CLASS.series[className][year];
  if(!series) return null;
  const exSub = !!(proj && proj.v!=null && !proj.early);
  const ex = exSub ? toMb(proj.v) : series.ex;
  const ended = paceBalance(series.bs, series.pr, series.im, series.dc, ex, series.ts);
  const stocks = typeof paceStocks==='function' ? paceStocks(ended && ended.end, ended && ended.stu) : null;
  const note = 'Seasonal projection of FAS shipments replaced the published export estimate. Domestic use stays at the published estimate. Ending stocks are supply minus total use.';
  const exportStats = rawStats ? {
    ytd: toMb(rawStats.ytd), forecast: toMb(rawStats.forecast), pct: rawStats.pct,
    sharePct: rawStats.sharePct, projection: toMb(rawStats.projection), early: rawStats.early
  } : null;
  return {
    exportStats: exportStats,
    ex: exSub ? {v:ex, implied:true, note:'Seasonal projection of FAS shipments replaced the published export estimate.'} : null,
    use: exSub && ended ? {v:ended.use, implied:true, note:note} : null,
    es: exSub ? stockItem(stocks, 'end', note) : null,
    stu: exSub ? stockItem(stocks, 'stu', note) : null
  };
}
function wheatClassEstimatePair(row, published, title){
  const text = published==null ? na() : (row.k==='stu' ? fmtStu(published) : Number(published).toLocaleString(undefined,{maximumFractionDigits:3}));
  const chg = published==null ? na() : (row.k==='stu' ? '0' : '0');
  const open = paceStatOpen(title);
  return `<td class="grp-l${open.cls}"${open.attr}>${text}</td><td>${chg}</td>`;
}
function wheatClassPacePair(row, pack, published, show){
  const item = pack && pack[row.k];
  const phrase = row.k==='ex' ? paceStatPhrase(pack && pack.exportStats, show) : '';
  if(item && item.shortfall) return paceShortfallCells();
  if(!item || !item.implied || item.v==null) return wheatClassEstimatePair(row, published, phrase);
  const shown = row.k==='stu' ? item.v : show(item.v);
  const text = row.k==='stu' ? (shown==null?na():Number(shown).toFixed(1)+'%') : (shown==null?na():Number(shown).toLocaleString(undefined,{maximumFractionDigits:3}));
  const delta = (shown!=null && published!=null) ? shown-published : null;
  const dec = row.k==='stu' ? 1 : 0;
  const bit = item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '';
  const title = phrase
    ? phrase+' Pace-implied. '+paceDiffPhrase(delta, dec, row.k==='stu')
    : 'Pace-implied. '+bit+paceDiffPhrase(delta, dec, row.k==='stu');
  const cText = delta==null ? na() : (row.k==='stu' ? ((paceRound(delta,1)===0?'0.0':(delta>0?'+':'')+paceRound(delta,1).toFixed(1))+'pp') : fmtChg(delta, 0));
  const open = paceStatOpen(phrase ? title : '');
  const native = phrase ? '' : ` title="${escAttr(title)}"`;
  return `<td class="grp-l${open.cls}"${open.attr}${native}>${text}</td><td class="${chgClass(delta, dec)}" title="Pace-implied. Pace minus the published estimate.">${cText}</td>`;
}
function loadPaceExtras(){
  const grab = url => fetch(url).then(r=>r.ok?r.json():null).catch(()=>null);
  Promise.all([grab('data/yield_model.json'), grab('data/processing.json')]).then(([y,p])=>{
    YIELD_MODEL = y;
    PROCESSING = p;
    if(paceOn && typeof refreshBalance==='function') refreshBalance();
  });
}
