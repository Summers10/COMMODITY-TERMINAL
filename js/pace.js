/* Pace maths. The same rules are in scripts/pace.py. */
(function(root){
  const EARLY_WEEKS = 8;
  const CGC_WEEKS = 52;
  const ESR_WEEKS = 52;
  const MONTHS = {Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12};

  function num(v){
    if(v==null || v===true || v===false) return null;
    const n = Number(v);
    return isNaN(n) ? null : n;
  }
  function fasInt(v){
    const n = num(v);
    if(n==null) return null;
    const r = Math.round(n);
    return Math.abs(n-r) < 1e-3 ? r : n;
  }
  function paceMetrics(ytd, forecast, week, yearWeeks, weekly, shares){
    const ytdN = num(ytd), forecastN = num(forecast), weekN = num(week), weeksN = num(yearWeeks);
    const early = weekN!=null && weekN>=1 && weekN<=EARLY_WEEKS;
    const pct = (ytdN!=null && forecastN!=null && forecastN!==0) ? ytdN/forecastN*100 : null;
    let avg4 = null;
    if(weekly && weekly.length===4 && weekly.every(v=>num(v)!=null)) avg4 = weekly.reduce((a,b)=>a+num(b),0)/4;
    const weeksLeft = (weeksN!=null && weekN!=null) ? weeksN-weekN : null;
    const needed = (forecastN!=null && ytdN!=null && weeksLeft!=null && weeksLeft>0) ? (forecastN-ytdN)/weeksLeft : null;
    let shareAvg = null;
    if(shares && shares.length===5 && shares.every(v=>num(v)!=null && num(v)>=0)) shareAvg = shares.reduce((a,b)=>a+num(b),0)/5;
    let projection = null, projectionReason = null;
    if(early) projectionReason = 'early';
    else if(ytdN!=null && shareAvg){ projection = ytdN/shareAvg; projectionReason = null; }
    else projectionReason = 'missing';
    const vs = (projection!=null && forecastN!=null) ? projection-forecastN : null;
    const vsPct = (vs!=null && forecastN!=null && forecastN!==0) ? vs/forecastN*100 : null;
    return {
      ytd:ytdN, forecast:forecastN, pct:pct, shareAvg:shareAvg,
      sharePct: shareAvg==null ? null : shareAvg*100,
      needed:needed, avg4:avg4, projection:projection, projectionReason:projectionReason,
      vs:vs, vsPct:vsPct, weeksLeft:weeksLeft, early:early
    };
  }
  function paceEnding(parts){
    const keys = ['bs','pr','im','dc','ex'];
    const vals = {};
    for(let i=0;i<keys.length;i++){
      vals[keys[i]] = num(parts[keys[i]]);
      if(vals[keys[i]]==null) return null;
    }
    const supply = vals.bs+vals.pr+vals.im;
    const use = vals.dc+vals.ex;
    if(!(use>0)) return {supply:supply, use:use, end:null, stu:null};
    const end = supply-use;
    return {supply:supply, use:use, end:end, stu:end/use*100};
  }
  function paceStocks(end, stu){
    const endN = num(end);
    if(endN==null) return null;
    if(endN < 0) return {end:null, stu:null, shortfall:true, note:'Pace use exceeds supply'};
    return {end:endN, stu:num(stu), shortfall:false};
  }
  function canolaDomestic(dom, fi, crush){
    const a = num(dom), b = num(fi), c = num(crush);
    if(a==null || b==null || c==null) return null;
    return a-b+c;
  }
  function paceDomestic(published, component, pace){
    const publishedN = num(published);
    if(publishedN==null) return null;
    const componentN = num(component), paceN = num(pace);
    if(componentN==null || paceN==null) return publishedN;
    return publishedN-componentN+paceN;
  }
  function modelProduction(area1000Ac, yieldPerAc, perUnit){
    const area = num(area1000Ac), yld = num(yieldPerAc), factor = num(perUnit);
    if(area==null || yld==null || !factor) return null;
    return area*yld/factor;
  }
  function paceYieldProduction(model, commodity, country, year, area1000Ac, perUnit, yieldKey){
    const found = yieldLookup(model, commodity, country, year);
    if(!found) return null;
    const yld = num(found[yieldKey||'yield_bu_ac']);
    if(yld==null) return null;
    const basis = found.yield_basis || '';
    const stored = basis==='crop reports' ? num(found.crop_report_production_1000mt) : null;
    const production = stored!=null ? stored : modelProduction(area1000Ac, yld, perUnit);
    const note = found.source || (basis==='crop reports'
      ? 'Model estimate.'
      : 'Trend yield. No crop-report yield was available.');
    return {yield_per_ac:yld, production:production, note:note, basis:basis};
  }
  function paceBalance(bs, pr, im, dc, ex, supply){
    const parts = {bs:num(bs), pr:num(pr), im:num(im), dc:num(dc), ex:num(ex)};
    if(parts.bs==null || parts.pr==null || parts.im==null || parts.dc==null || parts.ex==null) return null;
    const summed = parts.bs+parts.pr+parts.im;
    const supplyN = num(supply);
    const supplyV = supplyN==null ? summed : supplyN;
    const use = parts.dc+parts.ex;
    if(!(use>0)) return {supply:supplyV, use:use, end:null, stu:null};
    const end = supplyV-use;
    return {supply:supplyV, use:use, end:end, stu:end/use*100};
  }
  function isoDate(period){
    const s = String(period||'').slice(0,10);
    let m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if(m) return s;
    m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s);
    if(!m) return null;
    return m[3]+'-'+String(m[1]).padStart(2,'0')+'-'+String(m[2]).padStart(2,'0');
  }
  function utcDay(iso){
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso||'');
    if(!m) return null;
    return Date.UTC(+m[1], +m[2]-1, +m[3]);
  }
  function firstThursday(year, month){
    const weekday = new Date(Date.UTC(year, month-1, 1)).getUTCDay();
    const offset = (4-weekday+7)%7;
    return Date.UTC(year, month-1, 1+offset);
  }
  function esrWeek(period, mktYear){
    const end = utcDay(isoDate(period));
    if(end==null || !mktYear) return null;
    const head = String(mktYear).split('/')[0].trim().split(/\s+/);
    const month = MONTHS[head[0]];
    const year = parseInt(head[1], 10);
    if(!month || !year) return null;
    const delta = Math.round((end-firstThursday(year, month))/86400000);
    if(delta<0 || delta%7!==0) return null;
    return delta/7+1;
  }
  function esrWeekYear(mktYear){
    const head = String(mktYear||'').split('/')[0].trim().split(/\s+/);
    const year = parseInt(head[1], 10);
    return year || null;
  }
  function trailingWeekly(records){
    if(!records || records.length<4) return null;
    const ordered = records.slice().sort((a,b)=>String(a.iso).localeCompare(String(b.iso)));
    const last = ordered.slice(-4);
    const values = [];
    for(let i=0;i<last.length;i++){
      const n = num(last[i].value);
      if(n==null || !last[i].iso) return null;
      if(i){
        const gap = Math.round((utcDay(last[i].iso)-utcDay(last[i-1].iso))/86400000);
        if(gap!==7) return null;
      }
      values.push(n);
    }
    return values;
  }
  function recordOf(node){
    if(!node || typeof node!=='object') return null;
    if(node.total && typeof node.total==='object'){
      const flat = Object.assign({}, node.total);
      if(node.mkt_year && !flat.mkt_year) flat.mkt_year = node.mkt_year;
      return flat;
    }
    return node;
  }
  function cgcAt(arr, week){
    if(!arr || week==null || week<1 || week>arr.length) return null;
    return num(arr[week-1]);
  }
  function cgcShares(cgc, key, week){
    const grains = cgc && cgc.grains && cgc.grains.canola || {};
    const prior = (cgc && cgc.years || []).filter(y=>y!==cgc.current);
    const shares = [];
    for(let i=0;i<prior.length && shares.length<5;i++){
      const arr = (grains[prior[i]]||{})[key] || [];
      let last = null, lastW = 0;
      for(let k=0;k<arr.length;k++){
        const n = num(arr[k]);
        if(n!=null){ last = n; lastW = k+1; }
      }
      if(lastW<50 || last==null || last===0) continue;
      const v = cgcAt(arr, week);
      shares.push(v==null ? null : v/last);
    }
    if(shares.length<5 || shares.some(v=>v==null)) return null;
    return shares;
  }
  function cgcWeekly(arr, week){
    if(week==null || week<4) return null;
    const out = [];
    for(let w=week-3; w<=week; w++){
      const v = cgcAt(arr, w);
      if(v==null) return null;
      out.push(v);
    }
    return out;
  }
  function cgcPaceRow(cgc, cyKey, wkKey, forecast){
    if(!cgc || !cgc.grains || !cgc.grains.canola) return null;
    const week = cgc.latest_week;
    const cur = (cgc.grains.canola[cgc.current]) || {};
    const metrics = paceMetrics(cgcAt(cur[cyKey], week), forecast, week, CGC_WEEKS, cgcWeekly(cur[wkKey], week), cgcShares(cgc, cyKey, week));
    metrics.week = week;
    return metrics;
  }
  function fasShares(weeks, field, week, currentMy){
    const byYear = {};
    Object.keys(weeks||{}).forEach(iso=>{
      const rec = recordOf(weeks[iso]);
      if(!rec) return;
      const my = rec.mkt_year;
      if(!my || my===currentMy) return;
      const w = num(rec.mkt_year_week)!=null ? num(rec.mkt_year_week) : esrWeek(iso, my);
      if(!w) return;
      if(!byYear[my]) byYear[my] = {};
      byYear[my][w] = fasInt(rec[field]);
    });
    const complete = [];
    Object.keys(byYear).forEach(my=>{
      const pts = byYear[my];
      const keys = Object.keys(pts).map(Number);
      if(!keys.length) return;
      const lastW = Math.max.apply(null, keys);
      const final = pts[lastW];
      if(lastW<ESR_WEEKS || final==null || final===0) return;
      complete.push({start: esrWeekYear(my)||0, my:my, pts:pts, final:final});
    });
    complete.sort((a,b)=>b.start-a.start);
    const picked = complete.slice(0,5);
    if(picked.length<5) return null;
    const shares = [];
    for(let i=0;i<picked.length;i++){
      const v = picked[i].pts[Number(week)];
      if(v==null) return null;
      shares.push(v/picked[i].final);
    }
    return shares;
  }
  function seriesPoints(weeks, current, valueKey, weeklyKey){
    const rows = {};
    const my = current && current.mkt_year;
    Object.keys(weeks||{}).forEach(iso=>{
      const rec = recordOf(weeks[iso]);
      if(!rec || rec.mkt_year!==my) return;
      rows[isoDate(iso)||iso] = rec;
    });
    if(current){
      const iso = isoDate(current.period_ending);
      if(iso) rows[iso] = current;
    }
    const ordered = Object.keys(rows).filter(Boolean).sort();
    const points = [];
    let prev = null;
    ordered.forEach(iso=>{
      const rec = rows[iso];
      let weekly = fasInt(rec[weeklyKey]);
      const cum = fasInt(rec[valueKey]);
      if(weekly==null && cum!=null && prev!=null) weekly = cum-prev;
      if(cum!=null) prev = cum;
      points.push({iso:iso, value:weekly, cum:cum});
    });
    return points;
  }
  function buildSeriesPace(weeks, current, forecast, yearWeeks){
    current = current || {};
    const my = current.mkt_year;
    const week = num(current.mkt_year_week)!=null ? num(current.mkt_year_week) : esrWeek(current.period_ending, my);
    const length = yearWeeks==null ? ESR_WEEKS : yearWeeks;
    const shipments = paceMetrics(
      fasInt(current.accumulated_exports), forecast, week, length,
      trailingWeekly(seriesPoints(weeks, current, 'accumulated_exports', 'weekly_exports')),
      week ? fasShares(weeks, 'accumulated_exports', week, my) : null
    );
    const commitments = paceMetrics(
      fasInt(current.total_commitment), forecast, week, length,
      trailingWeekly(seriesPoints(weeks, current, 'total_commitment', 'net_sales')),
      week ? fasShares(weeks, 'total_commitment', week, my) : null
    );
    shipments.week = week;
    commitments.week = week;
    return {shipments:shipments, commitments:commitments, week:week};
  }
  function yearOk(rowYear, year){
    if(rowYear==null || rowYear==='') return true;
  const text = String(rowYear), want = String(year);
  return text===want || text.slice(0,4)===want || want.slice(0,4)===text.slice(0,4);
  }
  function yieldFromMapping(node, year){
    if(!node || typeof node!=='object') return null;
    if('yield_bu_ac' in node || 'yield_lb_ac' in node || 'production_1000mt' in node){
      return yearOk(node.year, year) ? node : null;
    }
    const keys = Object.keys(node);
    for(let i=0;i<keys.length;i++){
      if(yearOk(keys[i], year) && node[keys[i]] && typeof node[keys[i]]==='object') return node[keys[i]];
    }
    return null;
  }
  function yieldLookup(model, commodity, country, year){
    let found = null;
    if(model && Array.isArray(model.rows)){
      model.rows.forEach(row=>{
        if(row && row.commodity===commodity && row.country===country && yearOk(row.year, year)) found = row;
      });
    } else if(model && typeof model==='object'){
      const rootMap = model.commodities && typeof model.commodities==='object' ? model.commodities : model;
      const countryNode = rootMap[commodity] && rootMap[commodity][country];
      found = yieldFromMapping(countryNode, year);
    }
    if(!found) return null;
    const out = {source: found.source||'', as_of: found.as_of||found.asOf||''};
    ['yield_bu_ac','yield_lb_ac','production_1000mt','crop_report_production_1000mt'].forEach(key=>{
      const n = num(found[key]);
      if(n!=null) out[key] = n;
    });
    const cropReport = num(found.crop_report_yield_bu_ac);
    if(cropReport!=null){
      out.yield_bu_ac = cropReport;
      out.yield_basis = 'crop reports';
      out.source = found.crop_report_note || found.source || 'Crop reports. Observed provincial yields, not the trend.';
    } else if(out.yield_bu_ac!=null){
      out.yield_basis = found.yield_basis || 'trend';
      if(!out.source) out.source = 'Trend yield. No crop-report yield was available.';
    }
    const unit = String(found.unit||'');
    const modelYield = num(found.model_yield);
    if(modelYield!=null && out.yield_bu_ac==null && (unit==='' || unit==='bu/acre' || unit==='bu/ac')) out.yield_bu_ac = modelYield;
    if(out.yield_bu_ac==null && out.yield_lb_ac==null && out.production_1000mt==null) return null;
    return out;
  }
  function processingLookup(model, commodity, country, year){
    let rows = [];
    if(model && Array.isArray(model.rows)) rows = model.rows.filter(r=>r && typeof r==='object');
    else if(model && typeof model==='object'){
      const rootMap = model.commodities && typeof model.commodities==='object' ? model.commodities : model;
      const node = rootMap[commodity] && rootMap[commodity][country];
      if(node && typeof node==='object'){
        if('domestic_1000mt' in node || 'domestic_use_1000mt' in node || 'value_1000mt' in node || 'crush_1000mt' in node || 'ethanol_1000mt' in node){
          const copy = Object.assign({}, node, {commodity:commodity, country:country});
          rows = [copy];
        } else {
          Object.keys(node).forEach(key=>{
            if(node[key] && typeof node[key]==='object' && yearOk(key, year)){
              rows.push(Object.assign({}, node[key], {year:key, commodity:commodity, country:country}));
            }
          });
        }
      }
    }
    let chosen = null;
    rows.forEach(row=>{
      if(row.commodity!=null && row.commodity!==commodity) return;
      if(row.country!=null && row.country!==country) return;
      if(!yearOk(row.year, year)) return;
      const measure = String(row.measure||row.kind||'').toLowerCase();
      const applies = String(row.applies_to||row.row||'').toLowerCase();
      let value = num(row.domestic_use_1000mt);
      if(value==null) value = num(row.domestic_1000mt);
      const explicit = applies==='dc' || applies==='domestic' || applies==='domestic use' || applies==='domestic_use' || measure==='domestic' || measure==='domestic use' || measure==='domestic_use';
      if(value==null && explicit) value = num(row.value_1000mt);
      if(value==null || !explicit) return;
      chosen = {value_1000mt:value, replaces_domestic:true, source:row.source||'', as_of:row.as_of||row.asOf||''};
    });
    return chosen;
  }
  const BU_PER_MT = {Soybeans:36.7437, Corn:39.368};
  const NASS_ROWS = {
    Soybeans:['soy','Soybeans crushed'],
    Corn:['corn_alcohol','Corn for fuel alcohol']
  };
  function domesticForEnding(published, proc){
    if(proc && proc.replaces_domestic && num(proc.value_1000mt)!=null) return num(proc.value_1000mt);
    return num(published);
  }
  function nassUsePace(model, commodity){
    const spec = NASS_ROWS[commodity];
    if(!model || !spec) return null;
    const block = model[spec[0]];
    if(!block || typeof block!=='object') return null;
    const rows = Array.isArray(block.rows) ? block.rows : [];
    let row = null;
    rows.forEach(item=>{ if(item && item.label===spec[1]) row = item; });
    const pace = row && row.pace;
    const implied = pace ? num(pace.implied) : null;
    if(implied==null || !row || row.unit!=='million bu') return null;
    const seasons = Array.isArray(pace.share_years) ? pace.share_years.length : null;
    const forecast = num(pace.forecast);
    let note = spec[1]+'. This replaces only that component inside domestic use, not all of domestic use.';
    if(seasons!=null && seasons!==5) note += ' The average uses '+seasons+' seasons.';
    return {
      value_1000mt: implied*1000/BU_PER_MT[commodity],
      forecast_1000mt: forecast==null ? null : forecast*1000/BU_PER_MT[commodity],
      million_bu: implied,
      replaces_domestic: false,
      label: spec[1],
      source: block.source||'',
      as_of: block.release||'',
      note: note
    };
  }

  function fmtYield(v){
    const n = num(v);
    if(n==null) return null;
    return (Math.round(n*100)/100).toLocaleString(undefined, {maximumFractionDigits:2});
  }
  function cropWeights(row){
    if(Array.isArray(row.crop_report_weights) && row.crop_report_weights.length) return row.crop_report_weights;
    const out = [];
    const note = String(row.crop_report_note||'');
    const re = /(Saskatchewan|Alberta|Manitoba) ([\d.]+) bu\/acre on [\d,]+ acres \(([\d.]+)%\)/g;
    let m;
    while((m = re.exec(note))) out.push({name:m[1], yield_bu_ac:Number(m[2]), pct:Number(m[3])});
    return out;
  }
  function yieldBreakdown(row){
    if(!row || typeof row!=='object') return '';
    const unit = row.unit || 'bu/acre';
    const crop = num(row.crop_report_yield_bu_ac);
    const model = num(row.model_yield);
    const direct = num(row.yield_bu_ac);
    const official = num(row.official_yield);
    let used = 'published';
    let usedVal = null;
    if(crop!=null){ used = 'crop reports'; usedVal = crop; }
    else if(direct!=null && row.yield_basis!=='crop reports'){ used = row.yield_basis || 'model'; usedVal = direct; }
    else if(model!=null){ used = 'condition model'; usedVal = model; }
    else if(official!=null){ used = 'official'; usedVal = official; }
    const bits = ['Model estimate.'];
    let usedLine = 'Used: '+(used==='published' ? 'published yield' : used);
    if(usedVal!=null) usedLine += ' '+fmtYield(usedVal)+' '+unit;
    if(used==='condition model' && row.fit && row.fit.n!=null) usedLine += ', n='+row.fit.n+', R\u00b2 '+row.fit.r2;
    bits.push(usedLine+'.');
    const trend = num(row.trend_yield);
    if(trend!=null && used!=='trend'){
      let line = 'Trend '+fmtYield(trend);
      if(row.trend_kind==='usda_weather_adjusted') line += ', WASDE May weather-adjusted';
      else if(row.trend_t_ha!=null) line += ', from '+Number(row.trend_t_ha).toFixed(2)+' t/ha';
      bits.push(line+'.');
    }
    const weights = cropWeights(row);
    if(weights.length){
      const list = weights.map(w=>{
        const y = fmtYield(w.yield_bu_ac);
        const pct = num(w.pct);
        return w.name+' '+(y==null?'':y)+(pct==null?'':' ('+pct.toFixed(1)+'%)');
      }).join(', ');
      let line = 'Crop reports: '+list+'.';
      const mb = row.crop_reports && row.crop_reports.Manitoba;
      if(mb && num(mb.yield_bu_ac)==null) line += ' Manitoba printed no provincial yield.';
      bits.push(line);
    }
    if(model!=null && used!=='condition model'){
      let line = 'Condition model '+fmtYield(model);
      if(row.fit && row.fit.n!=null) line += ', n='+row.fit.n+', R\u00b2 '+row.fit.r2;
      bits.push(line+'.');
    } else if(model==null){
      bits.push('No condition model.');
    }
    if(official!=null && used!=='official'){
      let line = 'Official '+fmtYield(official);
      if(row.official_converted && row.official_t_ha!=null) line += ', from '+Number(row.official_t_ha).toFixed(2)+' t/ha';
      bits.push(line+'.');
    } else if(official==null){
      bits.push('Official not available.');
    }
    return bits.join(' ');
  }

  const api = {
    EARLY_WEEKS:EARLY_WEEKS, CGC_WEEKS:CGC_WEEKS, ESR_WEEKS:ESR_WEEKS,
    paceMetrics:paceMetrics, paceEnding:paceEnding, paceStocks:paceStocks, canolaDomestic:canolaDomestic,
    paceDomestic:paceDomestic, paceBalance:paceBalance,
    modelProduction:modelProduction, paceYieldProduction:paceYieldProduction,
    esrWeek:esrWeek, trailingWeekly:trailingWeekly, cgcPaceRow:cgcPaceRow,
    fasShares:fasShares, buildSeriesPace:buildSeriesPace, fasInt:fasInt,
    yieldLookup:yieldLookup, processingLookup:processingLookup,
    domesticForEnding:domesticForEnding, nassUsePace:nassUsePace,
    yieldBreakdown:yieldBreakdown
  };
  if(typeof module!=='undefined' && module.exports) module.exports = api;
  Object.keys(api).forEach(k=>{ root[k] = api[k]; });
})(typeof window!=='undefined' ? window : global);
