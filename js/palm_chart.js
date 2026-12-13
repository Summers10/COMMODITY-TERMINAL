/* Published MPOB closing stocks, in thousand tonnes, laid out as one seasonal year.
   A month the sheet does not publish stays null. Nothing is filled in. */
function palmStockRows(stocks){
  const by = {};
  Object.keys(stocks || {}).forEach(period=>{
    const v = stocks[period];
    if(v == null || v === 0) return;
    const year = +String(period).slice(0, 4);
    const month = +String(period).slice(5, 7);
    if(!year || month < 1 || month > 12) return;
    (by[year] = by[year] || {})[month] = v / 1000;
  });
  const years = Object.keys(by).map(Number).sort((a, b)=> a - b);
  if(!years.length) return {rows: [], year: null};
  const cur = years[years.length - 1];
  const prior = [];
  for(let y = cur - 5; y < cur; y++) if(by[y]) prior.push(y);
  if(prior.length < 5) return {rows: [], year: cur};
  const rows = [];
  for(let m = 1; m <= 12; m++){
    const vals = prior.map(y => by[y][m]).filter(v => v != null);
    if(vals.length < 5) continue;
    const mm = String(m).padStart(2, '0');
    rows.push({
      date: cur + '-' + mm,
      min: Math.min(...vals),
      max: Math.max(...vals),
      avg: vals.reduce((a, b)=> a + b, 0) / vals.length,
      cur: (by[cur] && by[cur][m] != null) ? by[cur][m] : null,
      ya: (by[cur - 1] && by[cur - 1][m] != null) ? by[cur - 1][m] : null
    });
  }
  return {rows, year: cur};
}
if(typeof module !== 'undefined' && module.exports) module.exports = {palmStockRows};
