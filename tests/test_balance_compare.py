"""Balance sheets compare the current year with the prior report or a 10-year average."""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WIN = [str(y) for y in range(2016, 2026)]


def test_balance_compare_source_has_no_pace_toggle():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "paceButton()" not in page
    assert "id=\"compare-toggle\"" in page
    assert "10-year average is the arithmetic mean of " in page
    assert "Nothing is estimated or interpolated." in page
    assert "pctile-low" in page and "pctile-high" in page
    assert "td.pctile-low,td.latest.pctile-low{color:var(--red)" in page
    assert "td.pctile-high,td.latest.pctile-high{color:var(--green)" in page
    psd = json.loads((ROOT / "data" / "psd_data.json").read_text(encoding="utf-8"))
    for comm in ("Corn", "Soybeans", "Wheat", "Rapeseed/Canola"):
        years = sorted(y for y in psd[comm]["United States"] if y.isdigit())
        assert years[0] <= "2016"
        for year in WIN:
            rec = psd[comm]["United States"][year]
            for key in ("bs", "pr", "im", "dc", "ex", "es"):
                assert rec.get(key) is not None, (comm, year, key)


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
    pytest.skip(f"Chromium is not installed for the balance compare test: {last}")


def _sheet(page):
    return page.evaluate(
        """() => {
          const table = document.querySelector('#balance-sheet table');
          const headers = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
          const pace = !!document.querySelector('#balance-sheet .pace-btn');
          const priorOn = document.querySelector('#compare-toggle [data-mode="prior"]').classList.contains('active');
          const rows = [...table.querySelectorAll('tbody tr')].map(tr => {
            const cells = [...tr.children];
            return {
              label: (cells[0] && cells[0].textContent || '').replace(/\\s+/g, ' ').trim(),
              latest: cells[cells.length-3] ? cells[cells.length-3].className : '',
              latestText: cells[cells.length-3] ? cells[cells.length-3].textContent.trim() : '',
              cmp: cells[cells.length-2] ? cells[cells.length-2].textContent.trim() : '',
              cmpTitle: cells[cells.length-2] ? (cells[cells.length-2].getAttribute('title') || '') : '',
              yearClasses: cells.slice(1, -2).map(td => td.className)
            };
          });
          const tip = [...document.querySelectorAll('#balance-sheet .prov-card li')].map(li => li.textContent.trim());
          return {
            headers, pace, priorOn, rows, tip,
            scroll: document.documentElement.scrollWidth <= document.documentElement.clientWidth,
            hdr: Math.round(document.querySelector('#balance-sheet .panel-hdr').getBoundingClientRect().height)
          };
        }"""
    )


def test_prior_default_and_ten_year_average_toggle():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    psd = json.loads((ROOT / "data" / "psd_data.json").read_text(encoding="utf-8"))
    corn_avg = round(sum(psd["Corn"]["United States"][y]["pr"] for y in WIN) / 10)
    httpd = _server()
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("sessionStorage.setItem('pw-ok','1')")
                page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html?comm=Corn", wait_until="networkidle")
                page.wait_for_selector("#balance-sheet table")
                page.locator("#comm-toggle").get_by_role("button", name="Corn", exact=True).click()
                page.locator("#balance-toggle").get_by_role("button", name="US", exact=True).click()
                page.wait_for_selector("#compare-toggle")
                first = _sheet(page)
                assert first["pace"] is False
                assert first["priorOn"] is True
                assert first["headers"][-2] == "Prior"
                assert first["hdr"] == 40
                assert first["scroll"] is True
                prod = next(r for r in first["rows"] if r["label"] == "Production")
                assert "latest" in prod["latest"]
                pct = next(r for r in first["rows"] if r["label"].startswith("S/U percentile"))
                assert any("pctile-" in cls for cls in pct["yearClasses"])
                colours = page.evaluate(
                    """() => {
                      const row = [...document.querySelectorAll('#balance-sheet tbody tr')].find(tr => /S\\/U percentile/.test(tr.textContent));
                      return [...row.querySelectorAll('td')].slice(1, -2).map(td => {
                        const cls = td.className;
                        const color = getComputedStyle(td).color;
                        return {cls, color, text: td.textContent.trim()};
                      });
                    }"""
                )
                # Low percentile is red, high percentile is green, the middle is neutral.
                for cell in colours:
                    if "pctile-low" in cell["cls"]:
                        assert "pctile-high" not in cell["cls"]
                    if cell["text"] in ("—", ""):
                        continue
                    rank = int("".join(ch for ch in cell["text"] if ch.isdigit()) or "0")
                    if rank <= 25:
                        assert "pctile-low" in cell["cls"]
                    elif rank >= 75:
                        assert "pctile-high" in cell["cls"]
                    else:
                        assert "pctile-neutral" in cell["cls"]
                assert any("2016/17 through 2025/26" in line for line in first["tip"])

                page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                avg = _sheet(page)
                assert avg["headers"][-2] == "10-yr avg"
                assert avg["hdr"] == first["hdr"]
                prod_avg = next(r for r in avg["rows"] if r["label"] == "Production")
                assert prod_avg["cmp"].replace(",", "") == str(corn_avg)
                page.locator("#compare-toggle").get_by_role("button", name="Prior", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                back = _sheet(page)
                assert back["headers"][-2] == "Prior"

                for comm, sheet in (("Soybeans", "US"), ("Wheat", "US"), ("Canola", "Canada")):
                    page.locator("#comm-toggle").get_by_role("button", name=comm, exact=True).click()
                    page.wait_for_selector("#balance-sheet table")
                    if comm == "Canola":
                        page.locator("#balance-toggle").get_by_role("button", name="Canada", exact=True).click()
                    else:
                        page.locator("#balance-toggle").get_by_role("button", name=sheet, exact=True).click()
                    page.wait_for_selector("#compare-toggle")
                    got = _sheet(page)
                    assert got["headers"][-2] == "Prior"
                    assert got["pace"] is False
                    page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                    page.wait_for_selector("#balance-sheet table thead th")
                    avg_got = _sheet(page)
                    assert avg_got["headers"][-2] == "10-yr avg"
                    assert avg_got["scroll"] is True
                    page.locator("#compare-toggle").get_by_role("button", name="Prior", exact=True).click()

                page.locator("#comm-toggle").get_by_role("button", name="Wheat", exact=True).click()
                page.locator("#balance-toggle").get_by_role("button", name="World", exact=True).click()
                page.wait_for_selector("#world-scope")
                world = _sheet(page)
                assert world["headers"][-2] == "Prior"
                page.locator("#world-scope").get_by_role("button", name="World", exact=True).click()
                page.wait_for_selector("#balance-sheet table")
                page.locator("#balance-toggle").get_by_role("button", name="US", exact=True).click()
                page.locator("#us-wheat-scope").get_by_role("button", name="By class", exact=True).click()
                page.wait_for_selector("#wheat-class-toggle")
                klass = _sheet(page)
                assert klass["headers"][-2] == "Prior"
                assert klass["pace"] is False
                page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                klass_avg = _sheet(page)
                assert klass_avg["headers"][-2] == "10-yr avg"
                assert klass_avg["scroll"] is True
                page.locator("#compare-toggle").get_by_role("button", name="Prior", exact=True).click()

                page.locator("#comm-toggle").get_by_role("button", name="Canola", exact=True).click()
                page.wait_for_selector("#canada-source")
                page.locator("#canada-source").get_by_role("button", name="CGC", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                cgc = _sheet(page)
                assert cgc["headers"][-2] == "Prior"
                assert cgc["pace"] is False
                cgc_labels = [row["label"] for row in cgc["rows"]]
                assert cgc_labels[cgc_labels.index("Stocks to use") + 1].startswith("S/U percentile rank (")
                cgc_rank = next(row for row in cgc["rows"] if row["label"].startswith("S/U percentile"))
                assert cgc_rank["cmp"] == "—"
                page.locator("#compare-toggle").get_by_role("button", name="10-yr avg", exact=True).click()
                page.wait_for_selector("#balance-sheet table thead th")
                cgc_avg = _sheet(page)
                assert cgc_avg["headers"][-2] == "10-yr avg"
                assert any("2016/17 through 2025/26" in line for line in cgc_avg["tip"])
            finally:
                browser.close()
    finally:
        httpd.shutdown()
