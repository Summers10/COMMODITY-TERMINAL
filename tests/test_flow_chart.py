"""Seasonal charts use the history on file and leave missing periods as gaps."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(script):
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(proc.stdout)


def test_fas_week_number_and_the_pace_line_use_published_history():
    got = _run(r"""
const api = require('./js/flow_chart.js');
const hist = JSON.parse(require('fs').readFileSync('data/export_sales_history.json','utf8'));
const my = api.parseMarketingYear('Sep 2026/Aug 2027');
const idx = api.fasWeekIndex('2026-12-03', my);
const years = api.fasYears(hist.weeks, 'SOYBEANS');
const built = api.seasonalRows(years, 'Sep 2026/Aug 2027', 47360 * 1000);
const row = built.rows[idx];
const hole = api.monthlyBags([
  {period:'2026-09', value:10},
  {period:'2026-11', value:5},
  {period:'2025-09', value:8},
  {period:'2025-10', value:8},
  {period:'2025-11', value:8}
], 9);
process.stdout.write(JSON.stringify({
  idx: idx,
  week: row && row.week,
  cur: row && row.cur,
  ya: row && row.ya,
  pace: row && row.pace,
  seasons: built.seasons,
  paceOn: built.pace,
  oct: hole['2026'].weeks[2] && hole['2026'].weeks[2].acc,
  nov: hole['2026'].weeks[2] ? hole['2026'].weeks[2].acc : null
}));
""")
    assert got["idx"] == 13
    assert got["week"] == 14
    assert got["cur"] == 20068176.0
    assert got["ya"] is not None and got["ya"] < got["cur"]
    assert got["seasons"] == 5
    assert got["paceOn"] is True
    assert got["pace"] is not None and 0 < got["pace"] < 47360 * 1000
    assert got["nov"] is None


def test_a_missing_ethanol_week_does_not_invent_a_cumulative():
    got = _run(r"""
const api = require('./js/flow_chart.js');
const bags = api.weeklyBags([
  {period:'2026-09-04', value:10},
  {period:'2026-09-18', value:12},
  {period:'2025-09-05', value:9}
], 9);
const built = api.seasonalRows(bags, '2026', null);
const second = built.rows[1];
process.stdout.write(JSON.stringify({
  secondCur: second && second.cur,
  pace: built.pace,
  yoy: api.flowYoy(110, 100)
}));
""")
    assert got["secondCur"] is None
    assert got["pace"] is False
    assert abs(got["yoy"] - 10) < 1e-9


def test_demand_panel_is_one_toggle_per_commodity():
    desk = (ROOT / "js" / "desk.js").read_text(encoding="utf-8")
    assert "function renderDemand" in desk
    assert "Ethanol (NASS)" in desk
    assert "Ethanol (EIA)" in desk
    assert "label:'Production'" in desk
    assert "label:'Stocks'" in desk
    assert "label:'Soyoil production'" in desk
    assert "label:'Soyoil stocks'" in desk
    assert "demandRemember(comm, 'item'" in desk
    assert "demand-mode" not in desk
    assert "data-mode=\"chart\"" not in desk
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "renderDemand(comm)" in page
    cgc = (ROOT / "js" / "usda.js").read_text(encoding="utf-8")
    assert 'panel-title">CGC canola' not in cgc
    assert "flowToggleHtml" not in cgc
    assert "cgc:exports" not in cgc
    assert "Canada exports" in desk and "Australia exports" in desk
    assert "label:'Deliveries'" in desk and "label:'Domestic'" in desk and "label:'Stocks'" in desk
    assert "label:'CGC'" not in desk
    assert "appendCanolaWeekly" not in page
    assert 'panel-title">Demand</span>${lineToggle}${sliceToggle}<span class="hdr-end">' in desk
    assert 'hdr-end">${lineToggle}' not in desk
    assert 'panel-title">MPOB Malaysia</span>${toggle}<span class="hdr-end">${prov}' in desk
    assert 'hdr-end">${toggle}${prov}' not in desk
