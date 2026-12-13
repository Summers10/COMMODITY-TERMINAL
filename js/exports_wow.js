/* Weeks shown in the week-over-week table. The pace maths keep the full history file. */
function wowDay(key){
  return String(key||'').slice(0, 10);
}
function wowRecord(node){
  if(!node) return null;
  if(node.total && typeof node.total==='object') return Object.assign({mkt_year:node.mkt_year}, node.total);
  return node;
}
function wowPrefer(prev, rec, hashed){
  if(!prev) return {rec:rec, hashed:hashed};
  const prevWk = prev.rec.weekly_exports!=null && prev.rec.weekly_exports!=='';
  const nextWk = rec.weekly_exports!=null && rec.weekly_exports!=='';
  if(nextWk && !prevWk) return {rec:rec, hashed:hashed};
  if(prevWk && !nextWk) return prev;
  if(!hashed && prev.hashed) return {rec:rec, hashed:false};
  return prev;
}
function wowCurrentWeeks(weeks, name, currentMy){
  const rows = {};
  Object.keys(weeks||{}).forEach(key=>{
    const rec = wowRecord(weeks[key] && weeks[key][name]);
    if(!rec) return;
    if(!currentMy || rec.mkt_year!==currentMy) return;
    const day = wowDay(key);
    if(!/^\d{4}-\d{2}-\d{2}$/.test(day)) return;
    rows[day] = wowPrefer(rows[day], rec, String(key).length>10);
  });
  return Object.keys(rows).sort().reverse().map(day=>({iso:day, rec:rows[day].rec}));
}
if(typeof module!=='undefined' && module.exports) module.exports = {wowCurrentWeeks:wowCurrentWeeks};
