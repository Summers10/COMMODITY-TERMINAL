/* Phone tables keep every desktop column. Wide tables scroll sideways with the first column held in place. */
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
    'Year ago': 'Yr ago',
    '5-yr avg': '5yr',
    'vs 5-yr': 'vs 5y',
    '% of yr ago': '% yr',
    'Week ending': 'Week',
    'Full carry': 'Carry',
    '% carry': '% carry',
    'Per month': '/mo',
    'Source date': 'Src date'
  };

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
    return grid.length ? grid[grid.length-1].slice() : [];
  }

  function scrollHost(table){
    return table.closest('.tbl-wrap') || table.parentElement;
  }

  function clearHint(host){
    if(!host) return;
    const hint = host.nextElementSibling;
    if(hint && hint.classList.contains('phone-scroll-hint')) hint.remove();
  }

  function restoreNumber(cell){
    const saved = cell.getAttribute('data-phone-num');
    const textNode = [...cell.childNodes].find(n=>n.nodeType===3);
    if(textNode) textNode.textContent = saved;
    else cell.textContent = saved;
    cell.removeAttribute('data-phone-num');
  }

  function restore(table){
    table.classList.remove('phone-stack', 'phone-wide', 'phone-fit', 'phone-fresh', 'spreads-fit');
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
    const host = scrollHost(table);
    if(host){
      host.classList.remove('phone-scroll', 'phone-scroll-more');
      clearHint(host);
    }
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

  function shortenHeaders(table){
    if(!table.tHead) return;
    [...table.tHead.rows].forEach(tr=>{
      [...tr.cells].forEach(cell=>{
        if(cell.children.length) return;
        const full = cell.getAttribute('data-phone-full') || cell.textContent.trim();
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

  function setColWidths(table, widths){
    const cols = [...table.querySelectorAll('colgroup col')];
    if(cols.length !== widths.length) return false;
    cols.forEach((col, i)=>{
      if(!col.hasAttribute('data-phone-col')) col.setAttribute('data-phone-col', col.getAttribute('style') || '');
      col.style.width = widths[i];
    });
    return true;
  }

  function fitColumns(table){
    const cols = [...table.querySelectorAll('colgroup col')];
    if(table.classList.contains('bal-table') && cols.length===9){
      return setColWidths(table, ['16%','10.6%','10.6%','10.6%','10.6%','10.6%','10.6%','12.2%','12.2%']);
    }
    if(table.classList.contains('bal-table') && cols.length===7){
      return setColWidths(table, ['22%','13%','11%','13%','12%','11%','18%']);
    }
    if(table.classList.contains('cal-table') && cols.length===13){
      return setColWidths(table, ['12%', ...Array(12).fill('7.333%')]);
    }
    if(table.classList.contains('exp-table') && cols.length===7){
      const first = table.tHead && table.tHead.rows[0] && table.tHead.rows[0].cells[0];
      const label = first ? (first.getAttribute('data-phone-full') || first.textContent.trim()) : '';
      if(/^Country$/i.test(label)) return setColWidths(table, ['18%','11%','13%','15%','15%','14%','14%']);
      return setColWidths(table, ['16%','12%','13%','17%','17%','12.5%','12.5%']);
    }
    return false;
  }

  function tableOverflows(table){
    const host = scrollHost(table);
    const limit = host ? host.clientWidth : table.clientWidth;
    if(table.scrollWidth > limit + 1) return true;
    for(const tb of table.tBodies){
      for(const tr of tb.rows){
        for(const cell of tr.cells){
          if((cell.colSpan||1)>1) continue;
          if(!cell.getClientRects().length || cell.clientWidth < 2) continue;
          if(getComputedStyle(cell).whiteSpace !== 'nowrap') continue;
          if(cell.scrollWidth > cell.clientWidth + 1) return true;
        }
      }
    }
    return false;
  }

  function markScroll(table){
    const host = scrollHost(table);
    if(!host) return;
    table.classList.add('phone-wide');
    host.classList.add('phone-scroll');
    const more = host.scrollWidth > host.clientWidth + 2;
    host.classList.toggle('phone-scroll-more', more);
    clearHint(host);
    if(more){
      const hint = document.createElement('div');
      hint.className = 'phone-scroll-hint';
      hint.textContent = 'Swipe sideways for the other columns';
      host.insertAdjacentElement('afterend', hint);
    }
  }

  function columnCount(table){
    const row = table.tHead && table.tHead.rows[table.tHead.rows.length-1];
    if(!row) return 0;
    return [...row.cells].reduce((n, cell)=>n + (cell.colSpan || 1), 0);
  }

  function applyTable(table){
    restore(table);
    if(!isPhone()) return;
    if(table.classList.contains('spreads-table')){
      shortenHeaders(table);
      table.classList.add('spreads-fit');
      const host = scrollHost(table);
      const limit = host ? host.clientWidth : table.clientWidth;
      if(table.scrollWidth > limit + 1 || table.getBoundingClientRect().width > limit + 1) markScroll(table);
      return;
    }
    if(table.classList.contains('cftc-table') || table.classList.contains('cftc-print-table')){
      labelCells(table);
      table.classList.add('phone-stack');
      return;
    }
    if(table.classList.contains('summary-table') && !table.classList.contains('sig-table') && columnCount(table)===4){
      table.classList.add('phone-fresh');
    }
    table.classList.add('phone-fit');
    shortenHeaders(table);
    fitColumns(table);
    if(!tableOverflows(table)) return;
    compactNumbers(table);
    if(!tableOverflows(table)) return;
    markScroll(table);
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
