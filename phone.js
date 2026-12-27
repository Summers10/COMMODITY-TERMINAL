/* Phone uses the desktop layout. Large table figures are abbreviated, with the full number on tap. */
(function(){
  const PHONE = '(max-width: 767px), (max-width: 950px) and (max-height: 500px)';
  const NUM_RE = /^([+-]?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?$/;
  let tipEl = null;
  let tipShownAt = 0;
  let applying = false;
  let queued = false;
  let timer = 0;

  function isPhone(){
    return window.matchMedia(PHONE).matches;
  }

  function hideTip(){
    if(tipEl){
      tipEl.remove();
      tipEl = null;
    }
  }

  function showTip(cell){
    hideTip();
    const full = cell.getAttribute('data-phone-full');
    if(!full) return;
    const existing = cell.getAttribute('data-phone-tip') || '';
    const text = existing && existing !== full ? (full + ' · ' + existing) : full;
    tipEl = document.createElement('div');
    tipEl.className = 'phone-num-tip';
    tipEl.setAttribute('role', 'tooltip');
    tipEl.textContent = text;
    document.body.appendChild(tipEl);
    const box = cell.getBoundingClientRect();
    const tip = tipEl.getBoundingClientRect();
    let left = Math.min(Math.max(8, box.left), window.innerWidth - tip.width - 8);
    let top = box.bottom + 6;
    if(top + tip.height > window.innerHeight - 8) top = Math.max(8, box.top - tip.height - 6);
    tipEl.style.left = left + 'px';
    tipEl.style.top = top + 'px';
    tipShownAt = Date.now();
  }

  function parseFigure(raw){
    const text = String(raw || '').trim();
    if(!text) return null;
    if(/%|pp$/i.test(text)) return null;
    if(/\d{4}-\d{2}-\d{2}/.test(text)) return null;
    if(/\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b/i.test(text)) return null;
    if(/^\d{4}(?:\/\d{2,4})?$/.test(text)) return null;
    if(/^\d{1,2}(?:st|nd|rd|th)$/i.test(text)) return null;
    const match = NUM_RE.exec(text.replace(/\s+/g, ''));
    if(!match) return null;
    const sign = match[1] || '';
    const whole = match[2].replace(/,/g, '');
    const frac = match[3] || '';
    if(frac.length >= 2) return null;
    const value = Number((sign === '-' ? '-' : '') + whole + (frac ? '.' + frac : ''));
    if(!isFinite(value)) return null;
    if(Math.abs(value) < 1000) return null;
    if(!match[2].includes(',') && whole.length === 4 && Number(whole) >= 1900 && Number(whole) <= 2100 && !sign && !frac) return null;
    return {sign, value, text};
  }

  function abbreviateValue(parsed){
    const abs = Math.abs(parsed.value);
    const unit = abs >= 1000000 ? 1000000 : 1000;
    const suffix = abs >= 1000000 ? 'm' : 'k';
    const body = scaledText(abs / unit) + suffix;
    if(parsed.value < 0) return '-' + body;
    if(parsed.sign === '+') return '+' + body;
    return body;
  }

  function scaledText(scaled){
    return scaled.toFixed(1);
  }

  function figureNode(cell){
    const nodes = [...cell.childNodes];
    const textNode = nodes.find(n => n.nodeType === 3 && n.textContent.trim());
    if(textNode) return {kind:'text', node:textNode, text:textNode.textContent.trim()};
    if(cell.children.length === 1 && cell.children[0].classList.contains('na')) return null;
    if(!cell.children.length) return {kind:'cell', node:cell, text:cell.textContent.trim()};
    return null;
  }

  function skipTable(table){
    return table.classList.contains('spreads-table') || table.classList.contains('cal-table') || table.classList.contains('seas-table');
  }

  function restoreCell(cell){
    if(!cell.hasAttribute('data-phone-abbr')) return;
    const html = cell.getAttribute('data-phone-html');
    if(html != null) cell.innerHTML = html;
    const title = cell.getAttribute('data-phone-tip');
    if(title) cell.setAttribute('title', title);
    else cell.removeAttribute('title');
    cell.removeAttribute('data-phone-abbr');
    cell.removeAttribute('data-phone-html');
    cell.removeAttribute('data-phone-full');
    cell.removeAttribute('data-phone-tip');
  }

  function ensureScrollHost(table){
    if(table.closest('.tbl-wrap') || table.closest('.phone-table-scroll')) return;
    const host = document.createElement('div');
    host.className = 'phone-table-scroll';
    table.parentElement.insertBefore(host, table);
    host.appendChild(table);
  }

  function releaseScrollHosts(){
    document.querySelectorAll('.phone-table-scroll').forEach(host=>{
      const table = host.querySelector('table');
      if(table) host.parentElement.insertBefore(table, host);
      host.remove();
    });
  }

  function restoreAll(){
    document.querySelectorAll('[data-phone-abbr]').forEach(restoreCell);
    releaseScrollHosts();
    hideTip();
  }

  function applyCell(cell){
    if(cell.cellIndex === 0) return;
    if((cell.colSpan || 1) > 1) return;
    if(cell.querySelector('.na')) return;
    if(cell.hasAttribute('data-phone-abbr')){
      const current = figureNode(cell);
      if(current && /[km]$/.test(current.text)) return;
      restoreCell(cell);
    }
    const figure = figureNode(cell);
    if(!figure) return;
    const parsed = parseFigure(figure.text);
    if(!parsed) return;
    const short = abbreviateValue(parsed);
    if(short === figure.text) return;
    cell.setAttribute('data-phone-html', cell.innerHTML);
    cell.setAttribute('data-phone-full', parsed.text);
    const existing = cell.getAttribute('title') || '';
    if(existing) cell.setAttribute('data-phone-tip', existing);
    const tip = existing && existing !== parsed.text ? (parsed.text + ' · ' + existing) : parsed.text;
    cell.setAttribute('title', tip);
    cell.setAttribute('data-phone-abbr', '1');
    if(figure.kind === 'text') figure.node.textContent = figure.node.textContent.replace(figure.text, short);
    else cell.textContent = short;
  }

  function applyAll(){
    if(applying){ queued = true; return; }
    applying = true;
    observer.disconnect();
    try{
      if(!isPhone()){
        restoreAll();
        return;
      }
      document.querySelectorAll('table').forEach(table=>{
        if(!table.getClientRects().length) return;
        ensureScrollHost(table);
        if(skipTable(table)){
          table.querySelectorAll('[data-phone-abbr]').forEach(restoreCell);
        } else {
          table.querySelectorAll('tbody td').forEach(applyCell);
        }
      });
    } finally {
      observer.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style','hidden']});
      applying = false;
    }
    if(queued){
      queued = false;
      schedule();
    }
  }

  function schedule(){
    if(applying){ queued = true; return; }
    clearTimeout(timer);
    timer = setTimeout(applyAll, 30);
  }

  const observer = new MutationObserver(schedule);

  function onTap(event){
    if(!isPhone()) return;
    if(event.target.closest && event.target.closest('td[data-cal-tip]')) return;
    const cell = event.target.closest && event.target.closest('td[data-phone-abbr]');
    if(!cell){
      hideTip();
      return;
    }
    showTip(cell);
  }

  function start(){
    window.addEventListener('resize', schedule);
    window.matchMedia(PHONE).addEventListener('change', schedule);
    document.addEventListener('click', onTap, true);
    document.addEventListener('scroll', ()=>{
      if(Date.now() - tipShownAt < 300) return;
      hideTip();
    }, true);
    observer.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style','hidden']});
    schedule();
  }

  window.phoneAbbrevNumber = function(text){
    const parsed = parseFigure(text);
    return parsed ? abbreviateValue(parsed) : text;
  };

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
