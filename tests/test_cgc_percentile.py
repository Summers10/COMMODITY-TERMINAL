"""CGC canola balance sheet prints the stocks-to-use percentile rank."""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _published(rec, key):
    if not rec or rec.get(key) is None or key in (rec.get("derived") or []):
        return None
    return float(rec[key])


def _su(rec):
    exp, dom, end = _published(rec, "exp"), _published(rec, "dom"), _published(rec, "end")
    use = None if exp is None or dom is None else exp + dom
    if end is None or not use:
        return None
    return end / use * 100


def _history(crop):
    years = crop["years"]
    return [(key, _su(years[key])) for key in sorted(years) if _su(years[key]) is not None]


def _rank(value, history):
    if value is None or not history:
        return None
    return 100.0 * sum(1 for item in history if item <= value) / len(history)


def _ordinal(n):
    r = int(round(n))
    if 11 <= r % 100 <= 13:
        return f"{r}th"
    return {1: f"{r}st", 2: f"{r}nd", 3: f"{r}rd"}.get(r % 10, f"{r}th")


def _sheet_years(crop):
    years = crop["years"]
    forecast = crop["forecast_year"]
    stat = sorted(key for key, row in years.items() if row.get("src") == "StatsCan" and key != forecast)
    estimates = [
        key for key in (crop.get("aafc_years") or [])
        if key != forecast and (years.get(key) or {}).get("src") == "AAFC"
    ]
    return [key for key in [*stat[-5:], *estimates, forecast] if key in years]


def test_cgc_rows_place_the_rank_under_stocks_to_use():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    rows = page.split("function canadaBalanceRows()", 1)[1].split("const CANADA_CALC", 1)[0]
    assert rows.index("{k:'su'") < rows.index("{k:'stu_pctile'")
    assert "S/U percentile rank ('+canadaSuHistory().length+'yr hist)" in rows
    assert "function canadaStuPctile" in page
    assert "hist.filter(x=>x<=v).length / hist.length" in page
    statcan = page.split("function statcanBalanceHtml()", 1)[1].split("function refreshBalance()", 1)[0]
    cgc_page = page.split("function renderCanolaCgcPage(root)", 1)[1].split("const WHEAT_CLASS_LABEL", 1)[0]
    assert "if(row.k==='stu_pctile'){ body += compareBlank()" in statcan
    assert "if(row.k==='stu_pctile'){ body += compareBlank()" in cgc_page
    assert "yearCellClass(row, cy, fc, shownV, null)" in cgc_page


def _server():
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _launch(playwright):
    import shutil
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    attempts = []
    if chrome:
        attempts.append({"executable_path": chrome, "headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]})
    attempts.append({"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]})
    last = None
    for kwargs in attempts:
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:
            last = exc
    pytest.skip(f"Chromium is not installed for the CGC percentile test: {last}")


def _cgc_sheet(page):
    return page.evaluate(
        """() => {
          const table = document.querySelector('#balance-sheet table');
          const headers = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
          const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
            const cells = [...tr.children];
            return {
              label: (cells[0] && cells[0].textContent || '').replace(/\\s+/g, ' ').trim(),
              values: cells.slice(1, -2).map(td => td.textContent.trim()),
              classes: cells.slice(1, -2).map(td => td.className),
              prior: cells[cells.length-2] ? cells[cells.length-2].textContent.trim() : '',
              priorTitle: cells[cells.length-2] ? ((cells[cells.length-2].querySelector('.na') || cells[cells.length-2]).getAttribute('title') || '') : '',
              chg: cells[cells.length-1] ? cells[cells.length-1].textContent.trim() : '',
              chgTitle: cells[cells.length-1] ? ((cells[cells.length-1].querySelector('.na') || cells[cells.length-1]).getAttribute('title') || '') : '',
              yearTitles: cells.slice(1, -2).map(td => {
                const mark = td.querySelector('.na');
                return mark ? (mark.getAttribute('title') || '') : (td.getAttribute('title') || '');
              })
            };
          });
          return {
            headers, rows,
            scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth,
            title: (document.querySelector('#balance-sheet .panel-title') || {}).textContent || ''
          };
        }"""
    )


def test_cgc_sheet_ranks_against_the_full_statcan_aafc_history():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    crop = json.loads((ROOT / "data" / "sd.json").read_text(encoding="utf-8"))["crops"]["canola"]
    history = _history(crop)
    values = [item[1] for item in history]
    shown = _sheet_years(crop)
    expected = [_ordinal(_rank(_su(crop["years"][key]), values)) for key in shown]
    latest = expected[-1]
    short_window = [_su(crop["years"][key]) for key in shown]
    short_rank = _ordinal(_rank(short_window[-1], short_window))
    assert len(history) > len(shown)
    assert latest != short_rank

    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html",
                    wait_until="networkidle",
                )
                page.wait_for_selector("#balance-sheet table")
                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#canada-source")
                page.locator("#canada-source").get_by_role("button", name="CGC", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                sheet = _cgc_sheet(page)
                assert sheet["title"] == "CGC"
                assert sheet["scroll"] is True
                labels = [row["label"] for row in sheet["rows"]]
                stu_at = labels.index("Stocks to use")
                rank_label = f"S/U percentile rank ({len(history)}yr hist)"
                assert labels[stu_at + 1] == rank_label
                rank = sheet["rows"][stu_at + 1]
                assert rank["values"] == expected
                assert rank["prior"] == "—"
                assert rank["chg"] == "—"
                assert rank["priorTitle"] == "Not available"
                assert rank["chgTitle"] == "Not available"
                colours = page.evaluate(
                    """() => {
                      const row = [...document.querySelectorAll('#balance-sheet tbody tr')]
                        .find(tr => /S\\/U percentile/.test(tr.textContent));
                      return [...row.querySelectorAll('td')].slice(1, -2).map(td => ({
                        cls: td.className,
                        text: td.textContent.trim()
                      }));
                    }"""
                )
                for cell in colours:
                    rank_n = int("".join(ch for ch in cell["text"] if ch.isdigit()) or "0")
                    if rank_n <= 25:
                        assert "pctile-low" in cell["cls"]
                    elif rank_n >= 75:
                        assert "pctile-high" in cell["cls"]
                    else:
                        assert "pctile-neutral" in cell["cls"]

                page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                avg_sheet = _cgc_sheet(page)
                avg_rank = next(row for row in avg_sheet["rows"] if row["label"] == rank_label)
                forecast = crop["forecast_year"]
                start = int(forecast[:4])
                window = [f"{start - i}-{start - i + 1}" for i in range(10, 0, -1)]
                window_ranks = [_rank(_su(crop["years"][key]), values) for key in window]
                assert all(item is not None for item in window_ranks)
                mean_rank = sum(window_ranks) / 10
                latest_rank = _rank(_su(crop["years"][forecast]), values)
                assert avg_rank["prior"] == _ordinal(mean_rank)
                chg = latest_rank - mean_rank
                rounded = int(round(chg))
                expected_chg = "0" if rounded == 0 else (("+" if rounded > 0 else "-") + str(abs(rounded)))
                assert avg_rank["chg"] == expected_chg
                assert avg_sheet["scroll"] is True

                missing = page.evaluate(
                    """() => {
                      const years = SD.crops.canola.years;
                      Object.keys(years).forEach(key => { years[key].end = null; });
                      refreshBalance();
                      const row = [...document.querySelectorAll('#balance-sheet tbody tr')]
                        .find(tr => /S\\/U percentile/.test(tr.textContent));
                      const cells = [...row.querySelectorAll('td')];
                      return {
                        label: cells[0].textContent.trim(),
                        texts: cells.slice(1).map(td => td.textContent.trim()),
                        titles: cells.slice(1).map(td => {
                          const mark = td.querySelector('.na');
                          return mark ? mark.getAttribute('title') : '';
                        })
                      };
                    }"""
                )
                assert missing["label"] == "S/U percentile rank (0yr hist)"
                assert missing["texts"] == ["—"] * len(missing["texts"])
                assert missing["titles"] == ["Not available"] * len(missing["titles"])

                page.evaluate(
                    """() => {
                      const root = document.createElement('div');
                      root.id = 'cgc-page-probe';
                      document.body.appendChild(root);
                    }"""
                )
                # Restore published ending stocks from the file, then render the unused CGC page helper.
                page.evaluate(
                    """async () => {
                      SD = null;
                      window._sdPromise = null;
                      await loadSd();
                      const root = document.getElementById('cgc-page-probe');
                      root.innerHTML = '';
                      renderCanolaCgcPage(root);
                    }"""
                )
                helper = page.evaluate(
                    """() => {
                      const table = document.querySelector('#cgc-page-probe table');
                      const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
                        const cells = [...tr.children];
                        return {
                          label: (cells[0] && cells[0].textContent || '').replace(/\\s+/g, ' ').trim(),
                          values: cells.slice(1, -2).map(td => td.textContent.trim()),
                          classes: cells.slice(1, -2).map(td => td.className),
                          prior: cells[cells.length-2] ? cells[cells.length-2].textContent.trim() : '',
                          chg: cells[cells.length-1] ? cells[cells.length-1].textContent.trim() : ''
                        };
                      });
                      return rows;
                    }"""
                )
                helper_labels = [row["label"] for row in helper]
                helper_stu = helper_labels.index("Stocks to use")
                helper_rank = helper[helper_stu + 1]
                assert helper_rank["label"] == rank_label
                assert helper_rank["values"] == expected
                assert helper_rank["prior"] == "—"
                assert helper_rank["chg"] == "—"
                latest_cls = helper_rank["classes"][-1]
                latest_n = int("".join(ch for ch in helper_rank["values"][-1] if ch.isdigit()) or "0")
                if latest_n <= 25:
                    assert "pctile-low" in latest_cls
                elif latest_n >= 75:
                    assert "pctile-high" in latest_cls
                else:
                    assert "pctile-neutral" in latest_cls
            finally:
                browser.close()
    finally:
        httpd.shutdown()
