"""The week-over-week table shows the current marketing year. Pace keeps the rest."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_week_over_week_keeps_the_current_marketing_year_only():
    current = "Sep 2026/Aug 2027"
    weeks = {
        "2026-12-03": {"CORN - UNMILLED": {"mkt_year": current, "accumulated_exports": 16, "weekly_exports": 1}},
        "2025-12-04": {"CORN - UNMILLED": {"mkt_year": "Sep 2025/Aug 2026", "accumulated_exports": 80}},
        "2026-09-03": {"CORN - UNMILLED": {"mkt_year": current, "accumulated_exports": 1, "weekly_exports": None}},
        "2026-09-03#2026/2027": {"CORN - UNMILLED": {"mkt_year": current, "accumulated_exports": 1, "weekly_exports": 9}},
        "2026-09-03#2025/2026": {"CORN - UNMILLED": {"mkt_year": "Sep 2025/Aug 2026", "accumulated_exports": 86}},
    }
    script = r"""
const api = require('./js/exports_wow.js');
const job = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8'));
const got = api.wowCurrentWeeks(job.weeks, 'CORN - UNMILLED', job.current);
process.stdout.write(JSON.stringify(got));
"""
    path = ROOT / "tests" / "_wow_job.json"
    path.write_text(json.dumps({"weeks": weeks, "current": current}))
    try:
        proc = subprocess.run(["node", "-e", script, str(path)], cwd=ROOT, check=True, capture_output=True, text=True)
    finally:
        path.unlink(missing_ok=True)
    got = json.loads(proc.stdout)
    assert [row["iso"] for row in got] == ["2026-12-03", "2026-09-03"]
    assert got[1]["rec"]["weekly_exports"] == 9
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    fn = page.split("function buildExportsWowTable", 1)[1].split("function buildExportsCountryTable", 1)[0]
    assert "Marketing year" not in fn
    assert "exp-cap" not in fn
    assert "Current marketing year only" in fn
