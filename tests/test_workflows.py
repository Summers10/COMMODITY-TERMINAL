"""Each source fetches, commits, and can fail on its own."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "commit_fetch.sh"

EXPECTED = {
    "fetch-psd.yml": {"data/psd_data.json", "data/wheat_class.json", "tests/wasde_edition_lock.json"},
    "fetch-cftc.yml": {"data/cftc_data.json"},
    "fetch-exports.yml": {"data/export_sales.json", "data/export_sales_history.json"},
    "fetch-weather.yml": {"data/weather_data.json", "data/weather_normals.json"},
    "fetch-energy.yml": {"data/energy.json"},
    "fetch-cgc.yml": {"data/cgc.json", "data/sd.json", "data/aafc"},
    "fetch-cattle.yml": {"data/cattle.json"},
    "fetch-hogs.yml": {"data/hogs.json"},
    "fetch-processing.yml": {"data/processing.json"},
    "fetch-shares.yml": {"data/region_shares.json"},
    "fetch-palm.yml": {"data/palm.json"},
    "fetch-abs-canola.yml": {"data/abs_canola.json"},
    "fetch-spreads.yml": {"data/spreads.json", "data/spreads"},
}


def _run(cwd, *args, env=None):
    merged = os.environ.copy()
    merged.setdefault("GIT_AUTHOR_NAME", "Workflow Test")
    merged.setdefault("GIT_AUTHOR_EMAIL", "workflow-test@example.com")
    merged.setdefault("GIT_COMMITTER_NAME", "Workflow Test")
    merged.setdefault("GIT_COMMITTER_EMAIL", "workflow-test@example.com")
    if env:
        merged.update(env)
    return subprocess.run(args, cwd=cwd, env=merged, check=True, text=True, capture_output=True)


def test_export_sales_trusts_the_digicert_intermediate():
    from scripts.fetch_exports import INTERMEDIATE_CA, export_ssl_context
    assert Path(INTERMEDIATE_CA).is_file()
    assert "DigiCert Global G2 TLS RSA SHA256 2020 CA1" in str(export_ssl_context().get_ca_certs())


def _pages_stage_commands():
    text = (WF / "pages.yml").read_text()
    stage = text.split("name: Stage site", 1)[1].split("\n      - ", 1)[0]
    return [line.strip() for line in stage.splitlines() if line.strip().startswith(("cp ", "mkdir "))]


def _pages_copy_sources(command):
    parts = command.split()
    args = [part for part in parts[1:] if not part.startswith("-")]
    sources = []
    for src in args[:-1]:
        if src.endswith("/."):
            src = src[:-2]
        sources.append(src)
    return sources


def test_market_fetch_is_split_by_source():
    assert not (WF / "fetch-markets.yml").exists()
    assert {p.name for p in WF.glob("fetch-*.yml")} == set(EXPECTED)
    pages = (WF / "pages.yml").read_text()
    assert "workflow_dispatch" in pages
    assert "deploy-pages" in pages


def test_pages_staging_copies_existing_files():
    """A missing staged path fails the GitHub Pages deploy, as phone.css and phone.js did."""
    commands = _pages_stage_commands()
    copies = [command for command in commands if command.startswith("cp ")]
    assert copies
    missing = []
    for command in copies:
        for src in _pages_copy_sources(command):
            path = ROOT / src
            if not path.exists():
                missing.append(src)
            elif path.is_dir() and not any(path.iterdir()):
                missing.append(src)
    assert not missing, missing
    pages = (WF / "pages.yml").read_text()
    assert "phone.css" not in pages
    assert "phone.js" not in pages


def test_a_failed_fetch_or_sanity_check_fails_the_run():
    """A blocked publish or a missed source must leave a red check on main."""
    for name in EXPECTED:
        text = (WF / name).read_text()
        trust = text.split("Trust audit", 1)[1].split("- name:", 1)[0]
        assert "continue-on-error" not in trust, name
        if "continue-on-error: true" in text:
            assert "exit 1" in text, name
            assert "outcome == 'failure'" in text, name
    psd = (ROOT / "scripts" / "fetch_psd.py").read_text()
    assert "SANITY CHECK WARNINGS" in psd
    assert psd.count("sys.exit(1)") >= 1
    shares = (ROOT / "scripts" / "fetch_shares.py").read_text()
    assert 'raise SystemExit("production shares were not all read:' in shares
    assert not (ROOT / "scripts" / "fetch_progress.py").exists()
    assert not (ROOT / "scripts" / "fetch_prairie.py").exists()
    assert not (ROOT / "scripts" / "yield_model.py").exists()
    assert not (ROOT / "data" / "crop_progress.json").exists()
    assert not (ROOT / "data" / "prairie_crop_reports.json").exists()
    assert not (ROOT / "data" / "yield_model.json").exists()


def test_each_workflow_owns_its_files_and_can_be_dispatched():
    seen = {}
    for name, owned in EXPECTED.items():
        text = (WF / name).read_text()
        assert "workflow_dispatch:" in text
        assert "concurrency:" in text
        assert re.search(r"group: fetch-\S+", text)
        assert "cancel-in-progress: false" in text
        assert "schedule:" in text and "cron:" in text
        if "release_gate.py" in text:
            assert "needs: window" in text
            assert "scripts/release_gate.py" in text
        assert "-X theirs" not in text
        assert "gh workflow run pages.yml --ref main" in text
        match = re.search(r'commit_fetch\.sh "[^"]+" ([^\n]+)', text)
        assert match, name
        files = set(match.group(1).split())
        assert files == owned
        assert "data/signals.json" not in files
        for path in files:
            assert path not in seen, (path, seen.get(path), name)
            seen[path] = name
    readme = (ROOT / "README.md").read_text()
    for name in ("Fetch PSD and WASDE", "Fetch CFTC", "Fetch export sales", "Fetch weather", "Fetch EIA energy", "Fetch CGC canola", "Fetch cattle", "Fetch hogs", "Fetch crush and ethanol", "Fetch production shares", "Fetch MPOB palm", "Fetch ABS canola exports", "Fetch spreads"):
        assert name in readme
    for gone in ("Fetch crop progress", "Fetch yield model", "Fetch prairie crop reports"):
        assert gone not in readme
    assert "not yet available" in readme
    assert "-X theirs" not in SCRIPT.read_text()


def _repo(path):
    _run(path.parent, "git", "init", "-b", "main", str(path))
    return path


def test_commit_fetch_rebases_past_another_workflow(tmp_path):
    origin = tmp_path / "origin.git"
    _run(tmp_path, "git", "init", "--bare", "-b", "main", str(origin))
    first = _repo(tmp_path / "a")
    data = first / "data"
    data.mkdir()
    (data / "psd.json").write_text("psd0\n")
    (data / "cftc.json").write_text("cftc0\n")
    (data / "signals.json").write_text("sig0\n")
    (data / "other.json").write_text("other0\n")
    _run(first, "git", "add", "data")
    _run(first, "git", "commit", "-m", "base")
    _run(first, "git", "remote", "add", "origin", str(origin))
    _run(first, "git", "push", "-u", "origin", "main")
    second = tmp_path / "b"
    _run(tmp_path, "git", "clone", str(origin), str(second))

    (second / "data" / "cftc.json").write_text("cftcB\n")
    (second / "data" / "signals.json").write_text("sigB\n")
    env = {"GITHUB_REF_NAME": "main"}
    _run(second, "bash", str(SCRIPT), "Update CFTC", "data/cftc.json", env=env)

    (first / "data" / "psd.json").write_text("psdA\n")
    (first / "data" / "signals.json").write_text("sigA\n")
    (first / "data" / "other.json").write_text("other-dirty\n")
    _run(first, "bash", str(SCRIPT), "Update PSD", "data/psd.json", env=env)

    check = tmp_path / "check"
    _run(tmp_path, "git", "clone", str(origin), str(check))
    assert (check / "data" / "psd.json").read_text() == "psdA\n"
    assert (check / "data" / "cftc.json").read_text() == "cftcB\n"
    assert (check / "data" / "other.json").read_text() == "other0\n"
    assert "other-dirty" not in (check / "data" / "other.json").read_text()
    # The unpushed checkout still holds the file this workflow does not own.
    assert (first / "data" / "other.json").read_text() == "other-dirty\n"


def test_commit_fetch_does_nothing_when_the_source_file_is_unchanged(tmp_path):
    origin = tmp_path / "origin.git"
    _run(tmp_path, "git", "init", "--bare", "-b", "main", str(origin))
    repo = _repo(tmp_path / "repo")
    data = repo / "data"
    data.mkdir()
    (data / "weather_data.json").write_text("{}\n")
    (data / "signals.json").write_text("sig\n")
    _run(repo, "git", "add", "data")
    _run(repo, "git", "commit", "-m", "base")
    _run(repo, "git", "remote", "add", "origin", str(origin))
    _run(repo, "git", "push", "-u", "origin", "main")
    before = _run(repo, "git", "rev-parse", "HEAD").stdout.strip()
    (data / "signals.json").write_text("sig-only\n")
    _run(repo, "bash", str(SCRIPT), "Update weather", "data/weather_data.json", env={"GITHUB_REF_NAME": "main"})
    after = _run(repo, "git", "rev-parse", "HEAD").stdout.strip()
    assert before == after
