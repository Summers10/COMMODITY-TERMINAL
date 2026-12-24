/* Phone tables keep every desktop column. Wide tables scroll sideways with the first column held in place. */
(function(){
  const PHONE = '(max-width: 767px), (max-width: 950px) and (max-height: 500px)';
  const scrolled = new WeakMap();
  let scrollEpoch = 0;

  function isPhone(){
    return window.matchMedia(PHONE).matches;
  }

  function scrollHost(table){
    return table.closest('.tbl-wrap') || table.closest('.phone-scroll-host') || table.parentElement;
  }

  function ensureHost(table){
    const wrapped = table.closest('.tbl-wrap');
    if(wrapped) return wrapped;
    if(table.parentElement && table.parentElement.classList.contains('phone-scroll-host')) return table.parentElement;
    const host = document.createElement('div');
    host.className = 'phone-scroll-host';
    table.parentElement.insertBefore(host, table);
    host.appendChild(table);
    return host;
  }

  function releaseHost(table){
    const host = table.parentElement;
    if(!host || !host.classList.contains('phone-scroll-host')) return;
    host.parentElement.insertBefore(table, host);
    host.remove();
  }

  function unwrapSectionLabels(table){
    table.querySelectorAll('.phone-sec-label').forEach(label=>{
      const cell = label.parentElement;
      if(!cell) return;
      while(label.firstChild) cell.appendChild(label.firstChild);
      label.remove();
    });
  }

  function stickSectionLabels(table){
    table.querySelectorAll('td[colspan], th[colspan]').forEach(cell=>{
      if((cell.colSpan || 1) < 2) return;
      if(cell.querySelector('.phone-sec-label')) return;
      if(!cell.textContent.trim()) return;
      const label = document.createElement('span');
      label.className = 'phone-sec-label';
      while(cell.firstChild) label.appendChild(cell.firstChild);
      cell.appendChild(label);
    });
  }

  function restore(table){
    unwrapSectionLabels(table);
    table.classList.remove('phone-stack', 'phone-wide', 'phone-fit', 'phone-fresh', 'spreads-fit', 'phone-bal-9', 'phone-bal-8', 'phone-bal-7');
    table.querySelectorAll('[data-phone-label]').forEach(cell=>cell.removeAttribute('data-phone-label'));
    table.querySelectorAll('[data-phone-full]').forEach(cell=>{
      cell.textContent = cell.getAttribute('data-phone-full');
      cell.removeAttribute('data-phone-full');
    });
    table.querySelectorAll('[data-phone-num]').forEach(cell=>{
      const saved = cell.getAttribute('data-phone-num');
      const textNode = [...cell.childNodes].find(n=>n.nodeType===3);
      if(textNode) textNode.textContent = saved;
      else cell.textContent = saved;
      cell.removeAttribute('data-phone-num');
    });
    table.querySelectorAll('[data-phone-min]').forEach(cell=>{
      cell.style.minWidth = '';
      cell.removeAttribute('data-phone-min');
    });
    table.querySelectorAll('col[data-phone-col]').forEach(col=>{
      const saved = col.getAttribute('data-phone-col');
      if(saved) col.setAttribute('style', saved);
      else col.removeAttribute('style');
      col.removeAttribute('data-phone-col');
    });
    const host = scrollHost(table);
    if(host){
      host.classList.remove('phone-scroll', 'phone-scroll-more');
      const hint = host.nextElementSibling;
      if(hint && hint.classList.contains('phone-scroll-hint')) hint.remove();
    }
    releaseHost(table);
  }

  function columnCount(table){
    const row = table.tHead && table.tHead.rows[table.tHead.rows.length-1];
    if(!row) return 0;
    return [...row.cells].reduce((n, cell)=>n + (cell.colSpan || 1), 0);
  }

  function releaseColumns(table){
    table.querySelectorAll('colgroup col').forEach(col=>{
      if(!col.hasAttribute('data-phone-col')) col.setAttribute('data-phone-col', col.getAttribute('style') || '');
      col.style.width = 'auto';
    });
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
    const host = ensureHost(table);
    if(!host) return;
    releaseColumns(table);
    table.classList.add('phone-wide');
    host.classList.add('phone-scroll');
    const more = host.scrollWidth > host.clientWidth + 2;
    host.classList.toggle('phone-scroll-more', more);
    const hint = host.nextElementSibling;
    if(hint && hint.classList.contains('phone-scroll-hint')) hint.remove();
  }

  function balanceKey(table){
    const headers = table.tHead ? [...table.tHead.rows].map(tr=>tr.textContent.trim()).join('|') : '';
    const first = table.tBodies[0] && table.tBodies[0].rows[0] ? table.tBodies[0].rows[0].textContent.trim() : '';
    return headers + '::' + first;
  }

  function balanceSettled(table){
    const host = scrollHost(table);
    const latest = table.querySelector('thead th.latest') || table.querySelector('thead th:nth-last-child(3)');
    const first = table.querySelector('thead th:first-child');
    const chg = table.querySelector('thead th:last-child');
    if(!host || !latest || !first || !chg) return false;
    const hostBox = host.getBoundingClientRect();
    const firstRight = first.getBoundingClientRect().right;
    const latestBox = latest.getBoundingClientRect();
    const chgBox = chg.getBoundingClientRect();
    if(latestBox.left < firstRight - 1 || latestBox.right > hostBox.right + 1) return false;
    if(chgBox.right > hostBox.right + 1 || chgBox.left < firstRight - 1) return false;
    const years = [...table.querySelectorAll('thead th')].slice(1, -3);
    return years.every(th=>{
      const box = th.getBoundingClientRect();
      const partial = box.right > firstRight + 2 && box.left < firstRight - 2;
      return !partial;
    });
  }

  function hidePartialEdge(table){
    const host = scrollHost(table);
    if(!host || host.scrollLeft > 1) return;
    const heads = table.tHead ? [...table.tHead.rows[table.tHead.rows.length-1].cells] : [];
    const hostRight = host.getBoundingClientRect().right;
    const partial = heads.find(cell=>{
      const box = cell.getBoundingClientRect();
      return box.left < hostRight - 2 && box.right > hostRight + 2;
    });
    if(!partial || !partial.previousElementSibling) return;
    const prev = partial.previousElementSibling;
    const extra = Math.ceil(hostRight - prev.getBoundingClientRect().right);
    if(extra <= 0) return;
    const index = prev.cellIndex;
    const width = Math.ceil(prev.getBoundingClientRect().width + extra);
    table.querySelectorAll('tr').forEach(tr=>{
      const cell = tr.cells[index];
      if(!cell || (cell.colSpan||1)>1) return;
      cell.setAttribute('data-phone-min', '1');
      cell.style.minWidth = width + 'px';
    });
  }

  function fillBalanceTail(table){
    const host = scrollHost(table);
    const first = table.querySelector('thead th:first-child');
    const heads = table.tHead ? [...table.tHead.rows[table.tHead.rows.length-1].cells] : [];
    if(!host || !first || heads.length < 4) return;
    const tail = heads.slice(-3);
    const stickyW = first.getBoundingClientRect().width;
    const room = host.clientWidth - stickyW;
    const tailW = tail.reduce((sum, cell)=>sum + cell.getBoundingClientRect().width, 0);
    if(tailW + 1 >= room) return;
    const extra = (room - tailW) / tail.length;
    tail.forEach(head=>{
      const index = head.cellIndex;
      const width = Math.ceil(head.getBoundingClientRect().width + extra);
      table.querySelectorAll('tr').forEach(tr=>{
        const cell = tr.cells[index];
        if(!cell || (cell.colSpan||1)>1) return;
        cell.setAttribute('data-phone-min', '1');
        cell.style.minWidth = width + 'px';
      });
    });
  }

  function autoScrollBalance(table){
    if(!table.classList.contains('bal-table')) return;
    if(table.classList.contains('spreads-table') || table.classList.contains('livestock-table')) return;
    const host = scrollHost(table);
    if(!host || host.scrollWidth <= host.clientWidth + 2) return;
    const key = scrollEpoch + '::' + balanceKey(table);
    if(scrolled.get(table) === key && balanceSettled(table)) return;
    const latest = table.querySelector('thead th.latest') || table.querySelector('thead th:nth-last-child(3)');
    const first = table.querySelector('thead th:first-child');
    if(latest && first){
      host.scrollLeft = host.scrollWidth;
      const firstRight = first.getBoundingClientRect().right;
      const latestBox = latest.getBoundingClientRect();
      if(latestBox.left > firstRight + 1){
        host.scrollLeft = Math.max(0, host.scrollLeft - (latestBox.left - firstRight));
      }
      const chg = table.querySelector('thead th:last-child');
      if(chg){
        const hostBox = host.getBoundingClientRect();
        const chgBox = chg.getBoundingClientRect();
        if(chgBox.right > hostBox.right + 1) host.scrollLeft += chgBox.right - hostBox.right + 1;
      }
    } else {
      host.scrollLeft = host.scrollWidth;
    }
    if(balanceSettled(table)) scrolled.set(table, key);
  }

  function wantsScroll(table){
    if(table.classList.contains('spreads-table')) return true;
    if(table.classList.contains('bal-table')) return true;
    if(table.classList.contains('cal-table')) return true;
    if(table.classList.contains('exp-table')) return true;
    if(table.classList.contains('cftc-table') || table.classList.contains('cftc-print-table')) return true;
    if(table.classList.contains('seas-table')) return true;
    if(table.classList.contains('oil-table')) return true;
    if(table.classList.contains('livestock-table')) return true;
    if(table.classList.contains('summary-table') && columnCount(table) >= 5) return true;
    return columnCount(table) >= 6 || tableOverflows(table);
  }

  function applyTable(table){
    restore(table);
    if(!isPhone()) return;
    table.classList.add('phone-fit');
    if(table.classList.contains('spreads-table')) table.classList.add('spreads-fit');
    stickSectionLabels(table);
    if(!wantsScroll(table) && !tableOverflows(table)) return;
    markScroll(table);
    if(table.classList.contains('bal-table') && !table.classList.contains('spreads-table') && !table.classList.contains('livestock-table')){
      fillBalanceTail(table);
    }
    if(table.classList.contains('spreads-table') || !table.classList.contains('bal-table')) hidePartialEdge(table);
    autoScrollBalance(table);
  }

  function revealActiveChips(){
    document.querySelectorAll('.toggle').forEach(toggle=>{
      if(toggle.id === 'cal-cot-toggle') return;
      const active = toggle.querySelector('.tbtn.active, .seas-month-btn.active, button.active');
      if(!active || toggle.scrollWidth <= toggle.clientWidth + 2) return;
      const left = active.offsetLeft - 12;
      const right = active.offsetLeft + active.offsetWidth + 12;
      if(left < toggle.scrollLeft) toggle.scrollLeft = Math.max(0, left);
      else if(right > toggle.scrollLeft + toggle.clientWidth) toggle.scrollLeft = right - toggle.clientWidth;
    });
  }

  let applying = false;
  let queued = false;
  function applyAll(){
    if(applying) { queued = true; return; }
    applying = true;
    observer.disconnect();
    try{
      document.querySelectorAll('table').forEach(applyTable);
      if(isPhone()) revealActiveChips();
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
    window.addEventListener('resize', ()=>{ scrollEpoch += 1; schedule(); });
    window.matchMedia(PHONE).addEventListener('change', ()=>{ scrollEpoch += 1; schedule(); });
    document.addEventListener('click', schedule, true);
    observer.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style','hidden']});
    schedule();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
