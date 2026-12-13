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
const MODEL_HOVER = 'Model estimate (trend + condition).';
function harvestedThousandAcres(rec){
  if(!rec) return null;
  if(rec.ah_ac!=null && !isNaN(Number(rec.ah_ac))) return Number(rec.ah_ac);
  if(typeof acresK==='function') return acresK(getRaw(rec,'ah'));
  return null;
}
function modelCrop(comm, country, year, area){
  if(typeof paceYieldProduction!=='function' || typeof YIELD_MODEL==='undefined' || !YIELD_MODEL) return null;
  if(comm==='Cotton') return paceYieldProduction(YIELD_MODEL, comm, country, year, area, 480, 'yield_lb_ac');
  const per = (typeof BU_PER_MT!=='undefined' && BU_PER_MT[comm]) || null;
  if(!per) return null;
  return paceYieldProduction(YIELD_MODEL, comm, country, year, area, per, 'yield_bu_ac');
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
  const prSub = !!(modeled && modeled.production!=null);
  const pr = prSub ? modeled.production : prPub;
  const name = FAS_BALANCE[comm];
  const exp = name ? seriesProjection1000(name, wasdeForecast1000(name)) : null;
  const exSub = !!(exp && exp.v!=null && !exp.early);
  const ex = exSub ? exp.v : exPub;
  const nass = (typeof nassUsePace==='function') ? nassUsePace(PROCESSING, comm) : null;
  const dcSub = !!(nass && nass.forecast_1000mt!=null && nass.value_1000mt!=null && dcPub!=null);
  const dc = dcSub ? paceDomestic(dcPub, nass.forecast_1000mt, nass.value_1000mt) : dcPub;
  const ended = paceBalance(bs, pr, im, dc, ex);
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
    yield: yldSub ? {v:modeled.yield_per_ac, implied:true, kind:'model', note:MODEL_HOVER} : null,
    pr: prSub ? {v:pr, implied:true, kind:'model', note:MODEL_HOVER+' Published area harvested times the model yield.'} : null,
    supply: prSub && ended ? {v:ended.supply, implied:true, note:flow} : null,
    ex: exSub ? {v:ex, implied:true, note:'Seasonal projection of FAS shipments replaced the published export estimate.'} : null,
    dc: dcSub ? {v:dc, implied:true, note:dcNote} : null,
    use: substituted && ended ? {v:ended.use, implied:true, note:flow} : null,
    es: substituted && ended && ended.end!=null ? {v:ended.end, implied:true, note:flow} : null,
    stu: substituted && ended && ended.stu!=null ? {v:ended.stu, implied:true, note:flow} : null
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
function balanceEstimateCells(row, published){
  let text = na();
  if(published!=null){
    if(row.type==='stu_pctile' && typeof ordinal==='function') text = ordinal(published);
    else if(row.type==='stu') text = fmtStu(published);
    else if(row.yield) text = fmt2(published);
    else text = fmt(published);
  }
  const dec = (row.type==='stu' || row.yield) ? 1 : 0;
  const cText = published==null || row.type==='stu_pctile' ? (published==null ? na() : '0') : fmtChg(0, dec);
  return `<td class="grp-l">${text}</td><td>${cText}</td>`;
}
function balancePaceCells(comm, row, latestRec, pacePack, valFromYd, publishedOverride){
  const published = row.type==='stu_pctile' ? publishedOverride : valFromYd(row, latestRec);
  const item = paceItemForRow(comm, row, pacePack);
  if(row.type==='stu_pctile' || !item || !item.implied || item.v==null) return balanceEstimateCells(row, published);
  const shown = row.type==='stu' ? item.v : (row.yield ? item.v : convertVal(item.v, currentUnit, comm));
  const dec = (row.type==='stu' || row.yield) ? 1 : 0;
  const roundShown = v => v==null ? null : (dec ? Number(v.toFixed(dec)) : Math.round(v));
  const delta = (shown!=null && published!=null) ? roundShown(shown)-roundShown(published) : null;
  const text = row.type==='stu' ? fmtStu(shown) : (row.yield ? fmt2(shown) : fmt(shown));
  const bit = item.kind==='model' ? '' : (item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '');
  const extra = item.kind==='model' && item.note && item.note!==MODEL_HOVER ? item.note.replace(MODEL_HOVER,'').trim()+' ' : '';
  const title = cellLead(item)+extra+bit+paceDiffPhrase(delta, dec, row.type==='stu');
  const cText = delta==null ? na() : fmtChg(delta, dec)+(row.type==='stu' && Number(delta.toFixed(1))!==0 ? 'pp' : '');
  return `<td class="grp-l" title="${escAttr(title)}">${text}</td><td class="${chgClass(delta, dec)}" title="${escAttr(cellLead(item)+'Pace minus the published estimate.')}">${cText}</td>`;
}
function paceHead(forecastName, basis){
  const cols = [
    ['YTD','Year-to-date actual'],
    [forecastName, forecastName==='AAFC'?'AAFC forecast for the current crop year':'WASDE export forecast for the current marketing year'],
    ['% done','Year to date as a percent of the forecast'],
    ['5-yr %', basis],
    ['Projection','Year to date divided by the five-year average share. Blank in weeks 1 to 8. The i gives the needed weekly rate, the four-week average, and the percent versus the forecast.'],
    ['vs fcst','Projection minus the forecast']
  ];
  return '<tr><th>Item</th>'+cols.map(c=>`<th title="${escAttr(c[1])}">${c[0]}</th>`).join('')+'</tr>';
}
function paceDetail(row, scale, copy){
  const s = scale || 1;
  function line(label, key, pct, signed, how){
    if(key==='vsPct' && row.projectionReason==='early') return label+': '+EARLY_TIP;
    const raw = row[key];
    if(raw==null) return label+': Not available. '+(how||'');
    const shown = key==='vsPct' ? raw : raw/s;
    let text = signed ? paceSigned(shown, 1) : paceText(shown, 1);
    if(pct) text += '%';
    return label+': '+text+'. '+(how||'');
  }
  const items = [
    line('Need/wk', 'needed', false, false, copy.needed||'Forecast minus year to date, divided by the weeks left in a 52-week year.'),
    line('4-wk', 'avg4', false, false, copy.avg||'Mean of the last four weekly rates.'),
    line('vs %', 'vsPct', true, true, 'Projection minus the forecast, as a percent of the forecast.')
  ];
  const lis = items.map(t=>`<li>${typeof escHtml==='function' ? escHtml(t) : escAttr(t)}</li>`).join('');
  return `<span class="prov pace-detail"><button type="button" class="prov-i" aria-label="Need per week, four-week average, and percent versus forecast">i</button><span class="prov-card" role="tooltip"><ul>${lis}</ul></span></span>`;
}
function paceFigureCells(m, scale, copy){
  const s = scale || 1;
  const row = m || {projectionReason:'missing'};
  function derived(key, how, pct, signed){
    if((key==='projection'||key==='vs') && row.projectionReason==='early'){
      const inner = key==='projection' ? paceEarlyHtml()+paceDetail(row, s, copy) : paceEarlyHtml();
      return `<td title="${escAttr(EARLY_TIP)}">${inner}</td>`;
    }
    const raw = row[key];
    if(raw==null){
      const inner = (key==='projection' ? na()+paceDetail(row, s, copy) : na());
      return paceTd(inner, copy.missing||'Not available');
    }
    const shown = (key==='pct'||key==='sharePct') ? raw : raw/s;
    let text = signed ? paceSigned(shown, 1) : paceText(shown, 1);
    if(pct) text += '%';
    if(key==='projection') text = `<span class="pace-fig">${text}${paceDetail(row, s, copy)}</span>`;
    return paceTd(text, 'Calculated. '+how, signed ? chgClass(shown, 1) : '');
  }
  const fc = row.forecast==null ? null : row.forecast/s;
  const fcDec = fc==null ? 0 : (Math.abs(fc-Math.round(fc))<1e-6 ? 0 : 1);
  const fcTitle = fc==null ? (copy.forecastMissing||'Not available') : (copy.forecastCalculated ? 'Calculated. '+copy.forecastTitle : copy.forecastTitle);
  let html = paceTd(row.ytd==null ? na() : paceText(row.ytd/s, copy.ytdDec==null?1:copy.ytdDec), copy.ytdTitle||'Not available');
  html += paceTd(fc==null ? na() : paceText(fc, fcDec), fcTitle);
  html += derived('pct', copy.pct||'Year to date divided by the forecast.', true, false);
  html += derived('sharePct', copy.share||CANOLA_BASIS, true, false);
  html += derived('projection', 'Year to date divided by the five-year average share.', false, false);
  html += derived('vs', 'Projection minus the forecast.', false, true);
  return html;
}
function pacePanel(id, title, sub, lines, forecastName, basis, body){
  const hdr = (typeof secHdr==='function') ? secHdr('Pace') : '<div class="sec-hdr"><span class="sec-title">Pace</span></div>';
  return `${hdr}<div class="panel" id="${id}"><div class="panel-hdr"><span class="panel-title">${title}</span><span class="panel-sub">${sub}</span><span class="hdr-end">${provMark(lines, null)}</span></div><div class="tbl-wrap"><table class="term-table bal-table">${fitColgroup([1.5,1.05,0.95,0.75,0.8,1.35,0.9])}<thead>${paceHead(forecastName, basis)}</thead><tbody>${body}</tbody></table></div></div>`;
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
  return pacePanel('pace-usda', pretty, sub, lines, 'WASDE', USDA_BASIS, body);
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
  const prSub = !!(modeled && modeled.production!=null);
  const prod = prSub ? modeled.production : prodPub;
  const ended = paceBalance(beg, prod, imp, dom, exp, prSub ? null : supplyPub);
  const substituted = expSub || crushSub || prSub;
  const bits = [];
  if(prSub) bits.push('production is published area harvested times the model yield');
  if(expSub) bits.push('exports are the CGC seasonal projection');
  if(crushSub) bits.push('food and industrial use is the CGC crush pace');
  const stockLine = prSub ? 'Ending stocks are beginning stocks plus model production plus imports, minus total use.' : 'Ending stocks are published supply minus total use.';
  const flow = (bits.join(', and ').replace(/^./, s=>s.toUpperCase())||'No pace figure replaced a published line')+'. '+stockLine;
  return {
    yield: yldSub ? {v:modeled.yield_per_ac, implied:true, kind:modeled.basis==='crop reports'?'crop report':'model', note:modeled.note||MODEL_HOVER} : null,
    prod: prSub ? {v:prod, implied:true, kind:modeled.basis==='crop reports'?'crop report':'model', note:(modeled.note||MODEL_HOVER)+' Published area harvested times that yield.'} : null,
    supply: prSub && ended ? {v:ended.supply, implied:true, note:flow} : null,
    exp: expSub ? Object.assign({implied:true}, expItem) : null,
    ind: crushSub ? Object.assign({implied:true}, crushItem) : null,
    dom: crushSub && dom!=null ? {v:dom, implied:true, note:'Published domestic use, with food and industrial replaced by the crush pace.'} : null,
    total_use: substituted && ended ? {v:ended.use, implied:true, note:flow} : null,
    end: substituted && ended && ended.end!=null ? {v:ended.end, implied:true, note:flow} : null,
    su: substituted && ended && ended.stu!=null ? {v:ended.stu, implied:true, note:flow} : null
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
  if(!item || !item.implied || item.v==null){
    const text = typeof canadaText==='function' ? canadaText(published, row) : na();
    const chg = published==null ? na() : canadaChgText(0, row);
    return `<td class="grp-l">${text}</td><td>${chg}</td>`;
  }
  const shown = canadaShown(item.v, row);
  const base = canadaShown(published, row);
  const delta = (shown!=null && base!=null) ? shown-base : null;
  const dec = (row.pct || row.kind==='yield' || (row.vol && currentUnit!=='bu')) ? 1 : 0;
  const bit = item.kind==='model' ? '' : (item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '');
  const extra = item.kind==='model' && item.note && item.note!==MODEL_HOVER ? item.note.replace(MODEL_HOVER,'').trim()+' ' : '';
  const title = cellLead(item)+extra+bit+paceDiffPhrase(delta, dec, !!row.pct);
  const chgLead = cellLead(item)+'Pace minus the published estimate.';
  return `<td class="grp-l" title="${escAttr(title)}">${canadaText(item.v, row)}</td><td class="${chgClass(delta, dec)}" title="${escAttr(chgLead)}">${canadaChgText(delta, row)}</td>`;
}
function wheatClassPacePack(className, year){
  const fas = CLASS_FAS[className];
  const proj = fas ? seriesProjection1000(fas, wasdeForecast1000(fas)) : null;
  const toMb = v => v==null ? null : v * BU_PER_MT.Wheat / 1000;
  const series = WHEAT_CLASS && WHEAT_CLASS.series && WHEAT_CLASS.series[className] && WHEAT_CLASS.series[className][year];
  if(!series) return null;
  const exSub = !!(proj && proj.v!=null && !proj.early);
  const ex = exSub ? toMb(proj.v) : series.ex;
  const ended = paceBalance(series.bs, series.pr, series.im, series.dc, ex, series.ts);
  const note = 'Seasonal projection of FAS shipments replaced the published export estimate. Domestic use stays at the published estimate. Ending stocks are supply minus total use.';
  return {
    ex: exSub ? {v:ex, implied:true, note:'Seasonal projection of FAS shipments replaced the published export estimate.'} : null,
    use: exSub && ended ? {v:ended.use, implied:true, note:note} : null,
    es: exSub && ended && ended.end!=null ? {v:ended.end, implied:true, note:note} : null,
    stu: exSub && ended && ended.stu!=null ? {v:ended.stu, implied:true, note:note} : null
  };
}
function wheatClassEstimatePair(row, published){
  const text = published==null ? na() : (row.k==='stu' ? fmtStu(published) : Number(published).toLocaleString(undefined,{maximumFractionDigits:3}));
  const chg = published==null ? na() : (row.k==='stu' ? '0' : '0');
  return `<td class="grp-l">${text}</td><td>${chg}</td>`;
}
function wheatClassPacePair(row, pack, published, show){
  const item = pack && pack[row.k];
  if(!item || !item.implied || item.v==null) return wheatClassEstimatePair(row, published);
  const shown = row.k==='stu' ? item.v : show(item.v);
  const text = row.k==='stu' ? (shown==null?na():Number(shown).toFixed(1)+'%') : (shown==null?na():Number(shown).toLocaleString(undefined,{maximumFractionDigits:3}));
  const delta = (shown!=null && published!=null) ? shown-published : null;
  const dec = row.k==='stu' ? 1 : 0;
  const bit = item.note ? (/\.$/.test(item.note) ? item.note+' ' : item.note+'. ') : '';
  const title = 'Pace-implied. '+bit+paceDiffPhrase(delta, dec, row.k==='stu');
  const cText = delta==null ? na() : (row.k==='stu' ? ((paceRound(delta,1)===0?'0.0':(delta>0?'+':'')+paceRound(delta,1).toFixed(1))+'pp') : fmtChg(delta, 0));
  return `<td class="grp-l" title="${escAttr(title)}">${text}</td><td class="${chgClass(delta, dec)}" title="Pace-implied. Pace minus the published estimate.">${cText}</td>`;
}
function loadPaceExtras(){
  const grab = url => fetch(url).then(r=>r.ok?r.json():null).catch(()=>null);
  Promise.all([grab('data/yield_model.json'), grab('data/processing.json')]).then(([y,p])=>{
    YIELD_MODEL = y;
    PROCESSING = p;
    if(paceOn && typeof refreshBalance==='function') refreshBalance();
  });
}
