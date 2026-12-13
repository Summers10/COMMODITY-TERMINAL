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
const CANOLA_BASIS = 'Average share of each of the five prior complete crop years\' final CGC total reached by this week. CGC and AAFC measure on different bases, so this share is the fairer comparison.';
const USDA_BASIS = 'Average share of each of the five prior complete marketing years\' final FAS total reached by this week. FAS export sales and the WASDE export forecast are different measures, so this share is the fairer comparison.';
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
function paceSigned(v, dec){
  if(v==null || isNaN(v)) return null;
  const r = paceRound(v, dec);
  if(r===0) return paceText(0, dec);
  const body = Math.abs(r).toLocaleString(undefined, {minimumFractionDigits:dec, maximumFractionDigits:dec});
  return (r>0?'+':'-')+body;
}
function paceTd(inner, title, cls){
  const t = title ? ` title="${escAttr(title)}"` : '';
  return `<td class="${cls||''}"${t}>${inner}</td>`;
}
function paceEarlyHtml(){
  return `<span class="na" title="${EARLY_TIP}">—</span>`;
}
function paceBlankPair(early){
  const dash = early ? paceEarlyHtml() : na();
  return `<td class="grp-l">${dash}</td><td>${dash}</td>`;
}
function paceDiffPhrase(delta, dec, stu){
  if(delta==null || isNaN(delta)) return 'The published estimate is not on this row.';
  const r = Number(delta.toFixed(dec));
  if(r===0) return 'Same as the published estimate.';
  const mag = stu ? Math.abs(r).toFixed(1)+' percentage points' : (dec ? Math.abs(r).toFixed(dec) : Math.abs(Math.round(r)).toLocaleString());
  return mag+(r>0?' above the published estimate.':' below the published estimate.');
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
function usPacePack(comm, country, year){
  const rec = DATA && DATA[comm] && DATA[comm][country] && DATA[comm][country][year];
  if(!rec) return null;
  const model = (typeof yieldLookup==='function') ? yieldLookup(YIELD_MODEL, comm, country, year) : null;
  const note = modelNote(model);
  const name = FAS_BALANCE[comm];
  const exp = name ? seriesProjection1000(name, wasdeForecast1000(name)) : null;
  const explicit = (typeof processingLookup==='function') ? processingLookup(PROCESSING, comm, country, year) : null;
  const nass = (!explicit && typeof nassUsePace==='function') ? nassUsePace(PROCESSING, comm) : null;
  const proc = explicit || nass;
  const pr = modelProduction(comm, model);
  const ex = exp && exp.v!=null ? exp.v : null;
  const ended = paceEnding({
    bs:getRaw(rec,'bs'), pr:pr, im:getRaw(rec,'im'),
    dc: domesticForEnding(getRaw(rec,'dc'), explicit), ex:ex
  });
  const endNote = 'Beginning stocks, imports and domestic use stay at the published estimates where no pace figure replaces them. Production is the yield model and exports are the seasonal projection.';
  const yld = modelYield(comm, model);
  return {
    yield: yld==null ? null : {v:yld, kind:'model', note:note||'Yield model.'},
    pr: pr==null ? null : {v:pr, kind:'model', note:note||'Yield model.'},
    ex: exp,
    dc: proc ? {v:proc.value_1000mt, kind:'calculated', note:[proc.source, proc.as_of, proc.note].filter(Boolean).join('. ').replace(/\.\./g, '.')||'Processing pace.'} : null,
    supply: ended ? {v:ended.supply, kind:'calculated', note:endNote} : null,
    use: ended ? {v:ended.use, kind:'calculated', note:endNote} : null,
    es: ended && ended.end!=null ? {v:ended.end, kind:'calculated', note:endNote} : null,
    stu: ended && ended.stu!=null ? {v:ended.stu, kind:'calculated', note:endNote} : null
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
function balancePaceCells(comm, row, latestRec, pacePack, valFromYd){
  const item = paceItemForRow(comm, row, pacePack);
  if(!item) return paceBlankPair(false);
  if(item.early) return paceBlankPair(true);
  if(item.v==null) return paceBlankPair(false);
  const shown = row.type==='stu' ? item.v : (row.yield ? item.v : convertVal(item.v, currentUnit, comm));
  const published = valFromYd(row, latestRec);
  const dec = (row.type==='stu' || row.yield) ? 1 : 0;
  const roundShown = v => v==null ? null : (dec ? Number(v.toFixed(dec)) : Math.round(v));
  const delta = (shown!=null && published!=null) ? roundShown(shown)-roundShown(published) : null;
  const text = row.type==='stu' ? fmtStu(shown) : (row.yield ? fmt2(shown) : fmt(shown));
  const word = item.kind==='model' ? 'Model' : 'Calculated';
  const bit = item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '';
  const title = word+'. '+bit+paceDiffPhrase(delta, dec, row.type==='stu');
  const cText = delta==null ? na() : fmtChg(delta, dec)+(row.type==='stu' && Number(delta.toFixed(1))!==0 ? 'pp' : '');
  return `<td class="grp-l" title="${escAttr(title)}">${text}</td><td class="${chgClass(delta, dec)}" title="Calculated. Pace minus the published estimate.">${cText}</td>`;
}
function paceHead(forecastName, basis){
  const cols = [
    ['YTD','Year-to-date actual'],
    [forecastName, forecastName==='AAFC'?'AAFC forecast for the current crop year':'USDA WASDE export forecast for the current marketing year'],
    ['% done','Year to date as a percent of the forecast'],
    ['5-yr %', basis],
    ['Need/wk','Weekly rate needed over the remaining weeks to reach the forecast. A 52-week year.'],
    ['4-wk','Average weekly rate over the last four weeks'],
    ['Projection','Year to date divided by the five-year average share. Blank in weeks 1 to 8.'],
    ['vs fcst','Projection minus the forecast'],
    ['vs %','Projection minus the forecast, as a percent of the forecast']
  ];
  return '<tr><th>Item</th>'+cols.map(c=>`<th title="${escAttr(c[1])}">${c[0]}</th>`).join('')+'</tr>';
}
function paceFigureCells(m, scale, copy){
  const s = scale || 1;
  const row = m || {projectionReason:'missing'};
  function derived(key, how, pct, signed){
    if((key==='projection'||key==='vs'||key==='vsPct') && row.projectionReason==='early'){
      return paceTd(paceEarlyHtml(), EARLY_TIP);
    }
    const raw = row[key];
    if(raw==null) return paceTd(na(), copy.missing||'Not available');
    const shown = (key==='pct'||key==='sharePct'||key==='vsPct') ? raw : raw/s;
    let text = signed ? paceSigned(shown, 1) : paceText(shown, 1);
    if(pct) text += '%';
    return paceTd(text, 'Calculated. '+how, signed ? chgClass(shown, 1) : '');
  }
  const fc = row.forecast==null ? null : row.forecast/s;
  const fcDec = fc==null ? 0 : (Math.abs(fc-Math.round(fc))<1e-6 ? 0 : 1);
  const fcTitle = fc==null ? (copy.forecastMissing||'Not available') : (copy.forecastCalculated ? 'Calculated. '+copy.forecastTitle : copy.forecastTitle);
  let html = paceTd(row.ytd==null ? na() : paceText(row.ytd/s, copy.ytdDec==null?1:copy.ytdDec), copy.ytdTitle||'Not available');
  html += paceTd(fc==null ? na() : paceText(fc, fcDec), fcTitle);
  html += derived('pct', copy.pct||'Year to date divided by the forecast.', true, false);
  html += derived('sharePct', copy.share||CANOLA_BASIS, true, false);
  html += derived('needed', copy.needed||'Forecast minus year to date, divided by the weeks left in a 52-week year.', false, false);
  html += derived('avg4', copy.avg||'Mean of the last four weekly rates.', false, false);
  html += derived('projection', 'Year to date divided by the five-year average share.', false, false);
  html += derived('vs', 'Projection minus the forecast.', false, true);
  html += derived('vsPct', 'Projection minus the forecast, as a percent of the forecast.', true, true);
  return html;
}
function pacePanel(id, title, sub, lines, forecastName, basis, body){
  const hdr = (typeof secHdr==='function') ? secHdr('Pace') : '<div class="sec-hdr"><span class="sec-title">Pace</span></div>';
  return `${hdr}<div class="panel" id="${id}"><div class="panel-hdr"><span class="panel-title">${title}</span><span class="panel-sub">${sub}</span><span class="hdr-end">${provMark(lines, null)}</span></div><div class="tbl-wrap"><table class="term-table bal-table">${fitColgroup([1.45,1.05,0.9,0.72,0.72,0.82,0.78,1.12,0.98,0.7])}<thead>${paceHead(forecastName, basis)}</thead><tbody>${body}</tbody></table></div></div>`;
}
function canolaPaceSection(){
  const week = CGC && CGC.latest_week;
  const dated = CGC && CGC.latest_date ? outlookDay(CGC.latest_date) : '';
  const aafcDate = SD && SD.aafc && SD.aafc.date ? outlookDay(SD.aafc.date) : '';
  const crop = SD && SD.crops && SD.crops.canola;
  const rec = crop && crop.years[crop.forecast_year];
  const published = key => (rec && !(rec.derived||[]).includes(key) && rec[key]!=null) ? Number(rec[key]) : null;
  const expF = published('exp'), crushF = published('fi');
  const exp = (CGC && typeof cgcPaceRow==='function') ? cgcPaceRow(CGC, 'exp_cy', 'exp_wk', expF) : null;
  const crush = (CGC && typeof cgcPaceRow==='function') ? cgcPaceRow(CGC, 'dom_cy', 'dom_wk', crushF) : null;
  const when = [week?`week ${week}`:'', dated].filter(Boolean).join(' · ');
  const src = `CGC Grain Statistics Weekly${when?', '+when:''}.`;
  const fc = `AAFC Canada Outlook${aafcDate?', '+aafcDate:''}.`;
  const lines = [
    'CGC Grain Statistics Weekly and the AAFC Canada Outlook for Principal Field Crops.',
    'CGC and AAFC measure on different bases, so the five-year share is the fairer comparison.',
    'The seasonal projection is the crop-year-to-date total divided by the average share of each of the five prior complete crop years\' final CGC total reached by this week.',
    'Weeks 1 to 8 leave the projection blank because it is unreliable.',
    'The crush row uses CGC domestic disappearance as the crush measure.',
    'The needed rate uses the weeks left in a 52-week crop year.'
  ];
  const expRow = `<tr><td title="CGC crop-year exports">Exports</td>${paceFigureCells(exp, 1, {
    ytdTitle: src+' Crop-year exports, thousand tonnes.',
    forecastTitle: fc+' Exports, thousand tonnes.',
    share: CANOLA_BASIS
  })}</tr>`;
  const crushRow = `<tr><td title="CGC domestic disappearance used as the crush measure">Crush</td>${paceFigureCells(crush, 1, {
    ytdTitle: src+' CGC domestic disappearance used as the crush measure.',
    forecastTitle: fc+' Food and industrial use, the crush line AAFC publishes, thousand tonnes.',
    share: CANOLA_BASIS
  })}</tr>`;
  const sub = '1,000 t'+(when?' · '+when:'');
  return pacePanel('pace-canola', 'Canola', sub, lines, 'AAFC', CANOLA_BASIS, expRow+crushRow);
}
function usdaPaceSection(comm, seriesName){
  if(!EXPORTS_DATA || !EXPORTS_DATA.commodities || !EXPORTS_DATA.commodities[seriesName]) return '';
  const total = EXPORTS_DATA.commodities[seriesName].total || {};
  if(FAS_CLASS[seriesName] && (typeof WHEAT_CLASS==='undefined' || WHEAT_CLASS===null) && typeof loadWheatClass==='function') loadWheatClass();
  const cotton = seriesName.indexOf('COTTON')>=0;
  const scale = cotton ? 1 : 1000;
  const forecast1000 = cotton ? null : wasdeForecast1000(seriesName);
  const built = buildSeriesPace(commodityHistory(seriesName), total, forecast1000==null ? null : forecast1000*1000);
  const names = (typeof wheatClassLabel==='function') ? wheatClassLabel(seriesName) : [seriesName, seriesName];
  const pretty = {'CORN - UNMILLED':'Corn','SOYBEANS':'Soybeans','SOYBEAN CAKE AND MEAL':'Soymeal','SOYBEAN OIL':'Soyoil','ALL UPLAND COTTON':'Cotton'}[seriesName] || names[0];
  const when = fmtCaDate(parseAnyDate(total.period_ending));
  const meta = (DATA && DATA._meta) || {};
  const rel = meta.wasde_release ? fmtCaDate(parseAnyDate(meta.wasde_release)) : '';
  const wasde = meta.wasde_number ? 'WASDE-'+meta.wasde_number : 'WASDE';
  const unit = cotton ? 'running bales' : '1,000 MT';
  const sub = [unit, built.week?`week ${built.week}`:'', when].filter(Boolean).join(' · ');
  const lines = [
    'USDA FAS export sales and the WASDE export forecast.',
    'FAS export sales and the WASDE export forecast are different measures, so the five-year share of each prior year\'s final FAS total is the fairer comparison.',
    'The seasonal projection is the year-to-date total divided by that average share.',
    'Weeks 1 to 8 leave the projection blank because it is unreliable.',
    'The needed rate uses the weeks left in a 52-week marketing year.',
    cotton ? 'Shipments are running bales. WASDE cotton exports are 480-pound bales, so the forecast comparison is not shown.' : 'Figures are shown in 1,000 t. FAS publishes metric tons.'
  ];
  const klass = FAS_CLASS[seriesName];
  const fcTitle = klass
    ? `WASDE ${klass} exports converted from the printed million bushels at ${BU_PER_MT.Wheat} bushels per tonne.`
    : `${wasde}${rel?', '+rel:''}. Exports, 1,000 t.`;
  const fcMissing = cotton ? 'Not available. WASDE cotton exports are 480-pound bales and FAS shipments are running bales.' : 'Not available';
  const shipN = fasInt(total.accumulated_exports);
  const commN = fasInt(total.total_commitment);
  const tonne = n => n==null ? '' : ', '+Math.round(n).toLocaleString()+' t';
  const share = USDA_BASIS;
  const body = `<tr><td title="Accumulated exports, shipped year to date">Shipments</td>${paceFigureCells(built.shipments, scale, {
    ytdTitle: 'FAS accumulated exports'+tonne(shipN)+'.',
    forecastTitle: fcTitle,
    forecastCalculated: !!klass,
    forecastMissing: fcMissing,
    share: share,
    needed: 'WASDE exports minus shipments, divided by the weeks left in a 52-week marketing year.',
    avg: 'Mean of the last four weekly shipments.'
  })}</tr><tr><td title="Total commitments, accumulated exports plus outstanding sales">Commitments</td>${paceFigureCells(built.commitments, scale, {
    ytdTitle: 'FAS total commitments'+tonne(commN)+'.',
    forecastTitle: fcTitle,
    forecastCalculated: !!klass,
    forecastMissing: fcMissing,
    share: share,
    pct: 'Total commitments divided by the WASDE export forecast.',
    needed: 'WASDE exports minus total commitments, divided by the weeks left in a 52-week marketing year.',
    avg: 'Mean of the last four weekly net sales.'
  })}</tr>`;
  return pacePanel('pace-usda', pretty, sub, lines, 'USDA', USDA_BASIS, body);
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
  const expItem = projItem(expM, 'Seasonal projection of CGC exports.');
  const crushItem = projItem(crushM, 'Seasonal projection of CGC domestic disappearance, used as the crush measure.');
  const year = crop.forecast_year;
  const model = yieldLookup(YIELD_MODEL, 'Rapeseed/Canola', 'Canada', year) || yieldLookup(YIELD_MODEL, 'Canola', 'Canada', year);
  const note = modelNote(model);
  const beg = canadaLine(rec, {k:'beg'}).v;
  const imp = canadaPublished(rec, 'imp');
  const pr = model && model.production_1000mt!=null ? model.production_1000mt : null;
  const domPub = canadaPublished(rec, 'dom');
  const fi = canadaPublished(rec, 'fi');
  const crush = crushItem && crushItem.v!=null ? crushItem.v : null;
  const dom = canolaDomestic(domPub, fi, crush);
  const exp = expItem && expItem.v!=null ? expItem.v : null;
  const domItem = dom==null ? null : {v:dom, kind:'calculated', note:'Published domestic use, with food and industrial replaced by the crush pace.'};
  const useItem = (exp!=null && dom!=null) ? {v:exp+dom, kind:'calculated', note:'Pace exports plus pace domestic use.'} : null;
  const ended = paceEnding({bs:beg, pr:pr, im:imp, dc:dom, ex:exp});
  const endNote = 'Beginning stocks and imports stay at the published figures. Production is the yield model. Domestic use replaces food and industrial with the crush pace. Exports are the seasonal projection.';
  return {
    exp: expItem, ind: crushItem, dom: domItem, total_use: useItem,
    prod: pr==null ? null : {v:pr, kind:'model', note:note||'Yield model.'},
    yield: (model && model.yield_bu_ac!=null) ? {v:model.yield_bu_ac, kind:'model', note:note||'Yield model.'} : null,
    supply: ended ? {v:ended.supply, kind:'calculated', note:endNote} : null,
    end: ended && ended.end!=null ? {v:ended.end, kind:'calculated', note:endNote} : null,
    su: ended && ended.stu!=null ? {v:ended.stu, kind:'calculated', note:endNote} : null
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
  if(!item) return paceBlankPair(false);
  if(item.early) return paceBlankPair(true);
  if(item.v==null) return paceBlankPair(false);
  const shown = canadaShown(item.v, row);
  const delta = (shown!=null && published!=null) ? shown-published : null;
  const dec = (row.pct || row.kind==='yield' || (row.vol && currentUnit!=='bu')) ? 1 : 0;
  const word = item.kind==='model' ? 'Model' : 'Calculated';
  const bit = item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '';
  const title = word+'. '+bit+paceDiffPhrase(delta, dec, !!row.pct);
  return `<td class="grp-l" title="${escAttr(title)}">${canadaText(item.v, row)}</td><td class="${chgClass(delta, dec)}" title="Calculated. Pace minus the published estimate.">${canadaChgText(delta, row)}</td>`;
}
function wheatClassPacePack(className, year){
  const fas = CLASS_FAS[className];
  const proj = fas ? seriesProjection1000(fas, wasdeForecast1000(fas)) : null;
  const model = yieldLookup(YIELD_MODEL, className, 'United States', year);
  const toMb = v => v==null ? null : v * BU_PER_MT.Wheat / 1000;
  const series = WHEAT_CLASS && WHEAT_CLASS.series && WHEAT_CLASS.series[className] && WHEAT_CLASS.series[className][year];
  if(!series) return null;
  const pr = toMb(model && model.production_1000mt);
  const ex = proj && proj.v!=null ? toMb(proj.v) : null;
  const ended = paceEnding({bs:series.bs, pr:pr, im:series.im, dc:series.dc, ex:ex});
  const endNote = 'Beginning stocks, imports and domestic use stay at the published estimates. Production is the yield model and exports are the seasonal projection.';
  const note = modelNote(model);
  return {
    pr: pr==null ? null : {v:pr, kind:'model', note:note||'Yield model.'},
    ex: proj && proj.early ? {early:true} : (ex==null ? null : {v:ex, kind:'calculated', note:'Seasonal projection of FAS shipments against the WASDE class export forecast.'}),
    ts: ended ? {v:ended.supply, kind:'calculated', note:endNote} : null,
    use: ended ? {v:ended.use, kind:'calculated', note:endNote} : null,
    es: ended && ended.end!=null ? {v:ended.end, kind:'calculated', note:endNote} : null,
    stu: ended && ended.stu!=null ? {v:ended.stu, kind:'calculated', note:endNote} : null
  };
}
function wheatClassPacePair(row, pack, published, show){
  const item = pack && pack[row.k];
  if(!item) return paceBlankPair(false);
  if(item.early) return paceBlankPair(true);
  if(item.v==null) return paceBlankPair(false);
  const shown = row.k==='stu' ? item.v : show(item.v);
  const text = row.k==='stu' ? (shown==null?na():Number(shown).toFixed(1)+'%') : (shown==null?na():Number(shown).toLocaleString(undefined,{maximumFractionDigits:3}));
  const delta = (shown!=null && published!=null) ? shown-published : null;
  const dec = row.k==='stu' ? 1 : 0;
  const word = item.kind==='model' ? 'Model' : 'Calculated';
  const bit = item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '';
  const title = word+'. '+bit+paceDiffPhrase(delta, dec, row.k==='stu');
  const cText = delta==null ? na() : (row.k==='stu' ? ((paceRound(delta,1)===0?'0.0':(delta>0?'+':'')+paceRound(delta,1).toFixed(1))+'pp') : fmtChg(delta, 0));
  return `<td class="grp-l" title="${escAttr(title)}">${text}</td><td class="${chgClass(delta, dec)}" title="Calculated. Pace minus the published estimate.">${cText}</td>`;
}
function loadPaceExtras(){
  const grab = url => fetch(url).then(r=>r.ok?r.json():null).catch(()=>null);
  Promise.all([grab('data/yield_model.json'), grab('data/processing.json')]).then(([y,p])=>{
    YIELD_MODEL = y;
    PROCESSING = p;
    if(paceOn && typeof refreshBalance==='function') refreshBalance();
  });
}
