"""Dark mode uses the Deep Slate palette, and light-mode colours stay put."""
from __future__ import annotations

import re
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")

DARK = {
    "--bg": "#111418",
    "--bg1": "#181c22",
    "--bg2": "#1e232b",
    "--th-bg": "#1e232b",
    "--section-bg": "#1e232b",
    "--row-alt": "#15191f",
    "--row-latest": "#26231a",
    "--border": "#282f3a",
    "--border2": "#343d4a",
    "--text": "#e6eaf0",
    "--amber": "#f5a623",
    "--green": "#2e8f52",
    "--red": "#b83838",
}

LIGHT = {
    "--bg": "#FFFFFF",
    "--bg1": "#F7F8FA",
    "--bg2": "#F0F1F4",
    "--border": "#E0E2E8",
    "--border2": "#C8CCD4",
    "--text": "#1A1D24",
    "--text2": "#3A3F4A",
    "--text3": "#6B7280",
    "--na": "#8b909a",
    "--amber": "#B8720A",
    "--green": "#0E7A3A",
    "--red": "#C4302B",
    "--th-bg": "#F2F3F6",
    "--section-bg": "#ECEDF0",
    "--row-alt": "#F7F8FA",
    "--row-latest": "#FFF3DC",
}

JET_BLACK = re.compile(
    r"background\s*:\s*(#000(?:000)?|rgb\(\s*0\s*,\s*0\s*,\s*0\s*\))",
    re.I,
)


def _block(selector: str) -> str:
    return PAGE.split(selector, 1)[1].split("}", 1)[0]


def _vars(block: str) -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+)", block))


def test_dark_mode_uses_the_deep_slate_palette():
    values = _vars(_block("body.dark{"))
    for name, expected in DARK.items():
        assert values[name].strip().lower() == expected.lower(), (name, values[name])
    assert values["--bg"].strip().lower() != "#000"
    assert "#000" not in _block("body.dark{")


def test_light_mode_colours_are_unchanged():
    values = _vars(_block("body.light{"))
    for name, expected in LIGHT.items():
        assert values[name].strip() == expected, (name, values[name])


def test_chrome_backgrounds_follow_theme_variables():
    gate = PAGE.split('id="pw-gate"', 1)[1].split(">", 1)[0]
    header = PAGE.split('id="site-header"', 1)[1].split(">", 1)[0]
    tabs = PAGE.split('id="page-tabs"', 1)[1].split(">", 1)[0]
    assert "background:var(--bg)" in gate
    assert "background:var(--bg)" in header
    assert "background:var(--bg)" in tabs
    assert "background:#000" not in gate
    assert "background:#000" not in header
    assert "background:#000" not in tabs


def test_repo_has_no_jet_black_backgrounds():
    files = [ROOT / "index.html", ROOT / "terminal-tables.css", *sorted((ROOT / "js").glob("*.js"))]
    leftovers = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for match in JET_BLACK.finditer(text):
            leftovers.append(f"{path.name}: {match.group(0)}")
        if re.search(r"--bg\s*:\s*#000\b", text):
            leftovers.append(f"{path.name}: --bg:#000")
    assert leftovers == []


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
        attempts.append({"executable_path": chrome, "headless": True})
    attempts.append({"headless": True})
    last = None
    for kwargs in attempts:
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:
            last = exc
    pytest.skip(f"Chromium is not installed for theme tests: {last}")


def _rgb(page, selector: str) -> str:
    return page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel);
          return el ? getComputedStyle(el).backgroundColor : null;
        }""",
        selector,
    )


def test_dark_and_light_chrome_paint_the_theme_background():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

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
                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(17, 20, 24)'"
                )
                dark_bg = "rgb(17, 20, 24)"
                for sel in ("body", "#site-header", "#page-tabs", "#topbar"):
                    assert _rgb(page, sel) == dark_bg, (sel, _rgb(page, sel))
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-topbar")
                assert _rgb(page, "#cftc-topbar") == dark_bg
                assert _rgb(page, "#site-header") == dark_bg

                page.locator('.global-theme-btn[data-t="light"]').click()
                page.wait_for_function("() => document.body.classList.contains('light')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(255, 255, 255)'"
                )
                light_bg = "rgb(255, 255, 255)"
                for sel in ("body", "#site-header", "#page-tabs", "#cftc-topbar"):
                    assert _rgb(page, sel) == light_bg, (sel, _rgb(page, sel))
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
