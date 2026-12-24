/* Phone tables keep every desktop column. Wide tables stack instead of dropping values. */
(function(){
  const PHONE = '(max-width: 767px), (max-width: 950px) and (max-height: 500px)';
  const SHORT = {
    'Outstanding Sales': 'Outstd',
    'Accum. Exports (YTD)': 'Exp YTD',
    'Total Commitment': 'Commit',
    'Accum. Exports YoY': 'Exp YoY',
    'Total Commitment YoY': 'Cmt YoY',
    'Net Sales (Wk)': 'Net wk',
    'Domestic YoY': 'Dom YoY',
    'Exporters YoY': 'Exp YoY',
    'Total Commit. YoY': 'Cmt YoY',
    'Net position': 'Net',
    'Change in net': 'Chg net',
    'Gross long': 'Long',
    'Gross short': 'Short',
    'Open interest': 'OI',
    'OI change': 'OI chg',
    'Year ago': 'Yr ago',
    '5-yr avg': '5yr',
    'vs 5-yr': 'vs 5y',
    '% of yr ago': '% yr',
    'Week ending': 'Week',
    'Full carry': 'Carry',
    '% carry': '% fc',
    'Per month': '/mo',
    'Source date': 'Src date'
  };
  const NUM = /^[+\-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?[%*]?$/;

  function isPhone(){
    return window.matchMedia(PHONE).matches;
  }

  function headerText(cell){
    const clone = cell.cloneNode(true);
    clone.querySelectorAll('.prov-card, .prov-i').forEach(el=>el.remove());
    return clone.textContent.trim();
  }

  function headerGrid(table){
    const rows = table.tHead ? [...table.tHead.rows] : [];
    const grid = [];
    rows.forEach((tr, r)=>{
      grid[r] = grid[r] || [];
      let c = 0;
      [...tr.cells].forEach(cell=>{
        while(grid[r][c]) c += 1;
        const cs = cell.colSpan || 1;
        const rs = cell.rowSpan || 1;
        const text = cell.getAttribute('data-phone-full') || headerText(cell);
        for(let i=0;i<rs;i++){
          grid[r+i] = grid[r+i] || [];
          for(let j=0;j<cs;j++) grid[r+i][c+j] = text;
        }
        c += cs;
      });
    });
    const labels = grid.length ? grid[grid.length-1].slice() : [];
    const counts = {};
    labels.forEach(lab=>{ counts[lab] = (counts[lab]||0) + 1; });
    return labels.map((lab, i)=>{
      if(!lab || counts[lab] < 2) return lab;
      for(let j=i-1;j>=0;j--){
        if(labels[j] && labels[j] !== lab) return labels[j] + ' ' + lab;
      }
      return lab;
    });
  }

  function restore(table){
    table.classList.remove('phone-stack');
    table.classList.remove('phone-tight');
    table.classList.remove('spreads-fit');
    table.querySelectorAll('[data-phone-label]').forEach(cell=>cell.removeAttribute('data-phone-label'));
    table.querySelectorAll('[data-phone-full]').forEach(cell=>{
      cell.textContent = cell.getAttribute('data-phone-full');
      cell.removeAttribute('data-phone-full');
    });
    table.querySelectorAll('[data-phone-num]').forEach(restoreNumber);
    table.querySelectorAll('col[data-phone-col]').forEach(col=>{
      const saved = col.getAttribute('data-phone-col');
      if(saved) col.setAttribute('style', saved);
      else col.removeAttribute('style');
      col.removeAttribute('data-phone-col');
    });
  }

  function restoreNumber(cell){
    const saved = cell.getAttribute('data-phone-num');
    const textNode = [...cell.childNodes].find(n=>n.nodeType===3);
    if(textNode) textNode.textContent = saved;
    else cell.textContent = saved;
    cell.removeAttribute('data-phone-num');
  }

  function shortenHeaders(table){
    if(!table.tHead) return;
    if(table.classList.contains('spreads-table')) return;
    [...table.tHead.rows].forEach(tr=>{
      [...tr.cells].forEach(cell=>{
        if(cell.children.length) return;
        const full = cell.textContent.trim();
        const short = SHORT[full];
        if(!short || short===full) return;
        cell.setAttribute('data-phone-full', full);
        cell.textContent = short;
      });
    });
  }

  function compactNumbers(table){
    table.querySelectorAll('td').forEach(cell=>{
      if(cell.hasAttribute('data-phone-num')) return;
      const kids = [...cell.childNodes];
      if(!kids.length) return;
      if(!kids.every(n=>n.nodeType===3 || (n.nodeType===1 && n.classList.contains('calc-mark')))) return;
      const textNode = kids.find(n=>n.nodeType===3);
      if(!textNode) return;
      const full = textNode.textContent.trim();
      if(!/,/.test(full) || !/^[+\-−]?[\d,]+(?:\.\d+)?%?$/.test(full)) return;
      cell.setAttribute('data-phone-num', textNode.textContent);
      textNode.textContent = textNode.textContent.replace(/,/g, '');
    });
  }

  function restoreNumbers(table){
    table.querySelectorAll('[data-phone-num]').forEach(restoreNumber);
  }

  function labelCells(table){
    const labels = headerGrid(table);
    [...table.tBodies].forEach(tb=>{
      [...tb.rows].forEach(tr=>{
        let c = 0;
        [...tr.cells].forEach(cell=>{
          const cs = cell.colSpan || 1;
          if(cs===1 && labels[c]) cell.setAttribute('data-phone-label', labels[c]);
          c += cs;
        });
      });
    });
  }

  function shareLastColumn(table){
    const cols = [...table.querySelectorAll('colgroup col')];
    if(cols.length < 3) return false;
    cols.forEach(col=>{
      if(!col.hasAttribute('data-phone-col')) col.setAttribute('data-phone-col', col.getAttribute('style') || '');
    });
    const first = parseFloat(cols[0].style.width) || 24;
    const last = parseFloat(cols[cols.length-1].style.width) || 8;
    cols[0].style.width = Math.max(18, first - 4) + '%';
    cols[cols.length-1].style.width = (last + 4) + '%';
    return true;
  }

  function bodyOverflows(table){
    if(table.clientWidth < 8) return true;
    for(const tb of table.tBodies){
      for(const tr of tb.rows){
        const cells = [...tr.cells];
        for(let i=1;i<cells.length;i++){
          const cell = cells[i];
          if((cell.colSpan||1)>1) continue;
          if(!cell.getClientRects().length || cell.clientWidth < 2) continue;
          if(cell.scrollWidth > cell.clientWidth + 1) return true;
        }
      }
    }
    return table.scrollWidth > table.clientWidth + 1;
  }

  function applyTable(table){
    restore(table);
    if(!isPhone()) return;
    if(!table.getClientRects().length) return;
    if(table.classList.contains('spreads-table')){
      const parent = table.parentElement;
      const overflows = ()=>{
        const wide = parent && table.getBoundingClientRect().width > parent.clientWidth + 1;
        return wide || bodyOverflows(table) || document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
      };
      if(overflows()){
        table.querySelectorAll('th').forEach(cell=>{
          if(cell.children.length) return;
          const full = cell.textContent.trim();
          const short = SHORT[full];
          if(!short || short===full) return;
          cell.setAttribute('data-phone-full', full);
          cell.textContent = short;
        });
      }
      if(overflows()) table.classList.add('spreads-fit');
      return;
    }
    shortenHeaders(table);
    labelCells(table);
    if(!bodyOverflows(table)) return;
    compactNumbers(table);
    if(!bodyOverflows(table)) return;
    table.classList.add('phone-tight');
    if(!bodyOverflows(table)) return;
    if(shareLastColumn(table) && !bodyOverflows(table)) return;
    table.querySelectorAll('col[data-phone-col]').forEach(col=>{
      const saved = col.getAttribute('data-phone-col');
      if(saved) col.setAttribute('style', saved);
      else col.removeAttribute('style');
      col.removeAttribute('data-phone-col');
    });
    table.classList.remove('phone-tight');
    restoreNumbers(table);
    table.classList.add('phone-stack');
  }

  let applying = false;
  let queued = false;
  function applyAll(){
    if(applying) { queued = true; return; }
    applying = true;
    observer.disconnect();
    try{
      document.querySelectorAll('table').forEach(applyTable);
    } finally {
      observer.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style','hidden']});
      applying = false;
    }
    if(queued){
      queued = false;
      schedule();
    }
  }

  let timer = 0;
  let late = 0;
  let later = 0;
  function schedule(){
    if(applying){ queued = true; return; }
    clearTimeout(timer);
    timer = setTimeout(()=>{
      applyAll();
      requestAnimationFrame(()=>applyAll());
    }, 30);
    if(!late) late = setTimeout(()=>{ late = 0; applyAll(); }, 220);
    if(!later) later = setTimeout(()=>{ later = 0; applyAll(); }, 560);
  }

  const observer = new MutationObserver(schedule);
  function start(){
    window.addEventListener('resize', schedule);
    window.matchMedia(PHONE).addEventListener('change', schedule);
    document.addEventListener('click', schedule, true);
    observer.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style','hidden']});
    schedule();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
