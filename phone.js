/* Phone table cuts. Desktop widths leave every column in place. */
(function(){
  const PHONE = '(max-width: 767px)';

  function isPhone(){
    return window.matchMedia(PHONE).matches;
  }

  function restore(table){
    table.querySelectorAll('.phone-hide').forEach(el=>el.classList.remove('phone-hide'));
    table.querySelectorAll('[data-phone-span]').forEach(cell=>{
      const span = cell.getAttribute('data-phone-span');
      if(span) cell.setAttribute('colspan', span);
      else cell.removeAttribute('colspan');
      cell.removeAttribute('data-phone-span');
    });
    table.querySelectorAll('col[data-phone-hide]').forEach(col=>{
      col.style.display = '';
      col.removeAttribute('data-phone-hide');
    });
  }

  function occupy(table){
    const rows = [...table.rows];
    const grid = [];
    rows.forEach((tr, r)=>{
      grid[r] = grid[r] || [];
      let c = 0;
      [...tr.cells].forEach(cell=>{
        while(grid[r][c]) c += 1;
        const rs = cell.rowSpan || 1;
        const cs = cell.colSpan || 1;
        cell._phoneCol = c;
        cell._phoneSpan = cs;
        for(let i=0;i<rs;i++){
          grid[r+i] = grid[r+i] || [];
          for(let j=0;j<cs;j++) grid[r+i][c+j] = cell;
        }
        c += cs;
      });
    });
    const width = grid.reduce((m, row)=>Math.max(m, row.length), 0);
    return {rows, grid, width};
  }

  function hideColumns(table, hide){
    if(!hide.size) return;
    const cols = table.querySelectorAll('colgroup col');
    cols.forEach((col, i)=>{
      if(hide.has(i)){
        col.setAttribute('data-phone-hide', '1');
        col.style.display = 'none';
      }
    });
    const map = occupy(table);
    map.rows.forEach(tr=>{
      [...tr.cells].forEach(cell=>{
        const start = cell._phoneCol || 0;
        const span = cell._phoneSpan || 1;
        let visible = 0;
        for(let i=0;i<span;i++) if(!hide.has(start+i)) visible += 1;
        if(visible===0){
          cell.classList.add('phone-hide');
          return;
        }
        if(visible!==span){
          if(!cell.hasAttribute('data-phone-span')){
            cell.setAttribute('data-phone-span', cell.getAttribute('colspan') || String(span));
          }
          cell.setAttribute('colspan', String(visible));
        }
      });
    });
  }

  function headerLabels(table){
    const row = table.tHead && table.tHead.rows[table.tHead.rows.length-1];
    if(!row) return [];
    return [...row.cells].map(c=>c.textContent.trim());
  }

  function hideByIndex(count, keep){
    const hide = new Set();
    for(let i=0;i<count;i++) if(!keep.has(i)) hide.add(i);
    return hide;
  }

  function cutBalance(table, width){
    if(width<=5) return new Set();
    const keep = new Set([0]);
    for(let i=Math.max(1, width-3); i<width; i++) keep.add(i);
    return hideByIndex(width, keep);
  }

  function cutCftc(table, width){
    if(!table.classList.contains('cftc-table') || width<10) return new Set();
    return hideByIndex(width, new Set([0,1,2,3,4]));
  }

  function cutPrint(table, width){
    if(!table.classList.contains('cftc-print-table')) return new Set();
    return hideByIndex(width, new Set([0,1,2,5]));
  }

  function cutCalendar(table, width){
    if(!table.classList.contains('cal-table') || width<6) return new Set();
    const heads = [...(table.tHead ? table.tHead.rows[0].cells : [])];
    let cur = heads.findIndex(th=>th.classList.contains('cal-cur-month'));
    if(cur<1) cur = new Date().getMonth()+1;
    const keep = new Set([0]);
    for(let i=0;i<4;i++){
      const month = ((cur-1+i)%12)+1;
      keep.add(month);
    }
    return hideByIndex(width, keep);
  }

  function cutSeasonals(table, width){
    if(!table.classList.contains('seas-table') || width<=7) return new Set();
    const keep = new Set([0,1,2,3,4,5,6]);
    return hideByIndex(width, keep);
  }

  function cutCgc(table, width){
    if(!table.classList.contains('cgc-wow')) return new Set();
    return hideByIndex(width, new Set([0,1,7,10,11]));
  }

  function cutEnergy(table){
    if(!table.closest('#root') || table.classList.contains('livestock-table')) return new Set();
    const labels = headerLabels(table);
    if(labels[0]!=='Item' || labels[1]!=='Latest') return new Set();
    return new Set([3,4,6]);
  }

  function cutExports(table, width){
    if(!table.classList.contains('exp-table') || width<=5) return new Set();
    const labels = headerLabels(table).join(' ');
    if(/Outstanding/.test(labels) && width>=7) return hideByIndex(width, new Set([0,1,3,5]));
    if(width>=7) return hideByIndex(width, new Set([0,1,3,5,6]));
    if(width===6) return hideByIndex(width, new Set([0,1,3,5]));
    return new Set();
  }

  function cutOil(table, width){
    if(!table.classList.contains('oil-table') || width<=5) return new Set();
    const keep = new Set([0]);
    for(let i=Math.max(1, width-4); i<width; i++) keep.add(i);
    return hideByIndex(width, keep);
  }

  function applyTable(table){
    restore(table);
    if(!isPhone()) return;
    const width = occupy(table).width;
    const hide = new Set([
      ...cutCftc(table, width),
      ...cutPrint(table, width),
      ...cutCalendar(table, width),
      ...cutSeasonals(table, width),
      ...cutCgc(table, width),
      ...cutEnergy(table),
      ...cutExports(table, width),
      ...cutOil(table, width),
    ]);
    if(table.classList.contains('bal-table') && !table.classList.contains('cgc-wow') && !table.classList.contains('livestock-table') && width>=9){
      cutBalance(table, width).forEach(i=>hide.add(i));
    }
    hideColumns(table, hide);
  }

  let applying = false;
  let phoneChartActive = false;
  let desktopChartYears = null;

  function chartIsDrawn(){
    const box = document.getElementById('cftc-chart');
    return !!(box && box.innerHTML);
  }

  function redrawChart(){
    if(typeof renderCftcChart==='function' && chartIsDrawn()) renderCftcChart();
  }

  function syncChartYears(){
    if(typeof cftcChartYears==='undefined') return;
    if(isPhone()){
      if(!phoneChartActive){
        desktopChartYears = cftcChartYears;
        phoneChartActive = true;
      }
      if(cftcChartYears!==1){
        cftcChartYears = 1;
        redrawChart();
      }
      return;
    }
    if(phoneChartActive){
      phoneChartActive = false;
      if(desktopChartYears!=null && cftcChartYears!==desktopChartYears){
        cftcChartYears = desktopChartYears;
        redrawChart();
      }
      desktopChartYears = null;
    }
  }

  function applyAll(){
    if(applying) return;
    applying = true;
    observer.disconnect();
    try{
      document.querySelectorAll('table').forEach(applyTable);
      syncChartYears();
    } finally {
      observer.observe(document.body, {childList:true, subtree:true});
      applying = false;
    }
  }

  let timer = 0;
  function schedule(){
    if(applying) return;
    clearTimeout(timer);
    timer = setTimeout(applyAll, 30);
  }

  const observer = new MutationObserver(schedule);
  function start(){
    window.addEventListener('resize', schedule);
    window.matchMedia(PHONE).addEventListener('change', schedule);
    observer.observe(document.body, {childList:true, subtree:true});
    schedule();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
