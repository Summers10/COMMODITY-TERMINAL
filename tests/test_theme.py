"""Dark mode uses the Deep Slate palette, and light mode uses a high-contrast bronze accent."""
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
    "--header-bg": "#181c22",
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
    "--header-bg": "#FFF8EE",
    "--border": "#E0E2E8",
    "--border2": "#C8CCD4",
    "--text": "#1A1D24",
    "--text2": "#3A3F4A",
    "--text3": "#6B7280",
    "--na": "#8b909a",
    "--amber": "#9A5B00",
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


def test_light_mode_uses_the_high_contrast_palette():
    values = _vars(_block("body.light{"))
    for name, expected in LIGHT.items():
        assert values[name].strip() == expected, (name, values[name])
    assert "#f5a623" not in _block("body.light{").lower()
    assert "#B8720A" not in _block("body.light{")


def test_chrome_backgrounds_follow_theme_variables():
    assert "#site-header{padding:14px 20px;border-bottom:1px solid var(--amber);background:var(--header-bg)" in PAGE
    assert "#page-tabs{display:flex;align-items:center;border-bottom:2px solid var(--amber);background:var(--header-bg)}" in PAGE
    assert ".page-topbar{position:sticky;top:0;z-index:10;box-sizing:border-box;height:48px;min-height:48px;max-height:48px;padding:0 20px;border-bottom:1px solid var(--amber);background:var(--bg)" in PAGE
    assert "#site-header h1{" in PAGE and "color:var(--amber)" in PAGE.split("#site-header h1{", 1)[1].split("}", 1)[0]
    assert ".page-tab.active{color:var(--amber)}" in PAGE
    assert ".global-theme-btn.active{background:var(--amber);color:#000}" in PAGE
    assert "body.light .global-theme-btn.active{color:#FFFFFF}" in PAGE
    assert "body.light .tbtn.active{color:#FFFFFF}" in PAGE
    header = PAGE.split('id="site-header"', 1)[1].split(">", 1)[0]
    tabs = PAGE.split('id="page-tabs"', 1)[1].split(">", 1)[0]
    assert "#f5a623" not in header
    assert "#f5a623" not in tabs
    assert "background:#000" not in header
    assert "background:#000" not in tabs


def test_password_gate_always_uses_the_dark_palette():
    assert "html{background:#111418}" in PAGE
    gate_css = PAGE.split("#pw-gate{", 1)[1].split("#site-header{", 1)[0]
    assert "background:#111418" in gate_css
    assert "background:#181c22" in gate_css
    assert "#282f3a" in gate_css
    assert "#e6eaf0" in gate_css
    assert "#f5a623" in gate_css
    assert "var(--bg)" not in gate_css
    assert "var(--amber)" not in gate_css
    assert "body.light #pw-gate" not in PAGE
    gate = PAGE.split('id="pw-gate"', 1)[1].split(">", 1)[0]
    assert "background:var(--bg)" not in gate
    assert "background:#000" not in gate
    assert 'class="pw-card"' in PAGE


def test_light_mode_never_hardcodes_dark_gold():
    dark = _block("body.dark{")
    gate_css = PAGE.split("#pw-gate{", 1)[1].split("#site-header{", 1)[0]
    rest = PAGE.replace("body.dark{" + dark + "}", "", 1).replace("#pw-gate{" + gate_css, "", 1)
    assert "#f5a623" not in rest.lower()
    assert "#f5a623" in dark.lower()
    assert "#f5a623" in gate_css.lower()
    assert PAGE.lower().count("#f5a623") == 1 + gate_css.lower().count("#f5a623")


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
                dark_header = "rgb(24, 28, 34)"
                for sel in ("body", "#topbar"):
                    assert _rgb(page, sel) == dark_bg, (sel, _rgb(page, sel))
                for sel in ("#site-header", "#page-tabs"):
                    assert _rgb(page, sel) == dark_header, (sel, _rgb(page, sel))
                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-topbar")
                assert _rgb(page, "#cftc-topbar") == dark_bg
                assert _rgb(page, "#site-header") == dark_header

                page.locator('.global-theme-btn[data-t="light"]').click()
                page.wait_for_function("() => document.body.classList.contains('light')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(255, 255, 255)'"
                )
                light_bg = "rgb(255, 255, 255)"
                light_header = "rgb(255, 248, 238)"
                for sel in ("body", "#cftc-topbar"):
                    assert _rgb(page, sel) == light_bg, (sel, _rgb(page, sel))
                for sel in ("#site-header", "#page-tabs"):
                    assert _rgb(page, sel) == light_header, (sel, _rgb(page, sel))

                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(100)
                for sel in ("#site-header", "#page-tabs"):
                    assert _rgb(page, sel) == light_header, ("phone light", sel, _rgb(page, sel))
                assert _rgb(page, "#cftc-topbar") == light_bg
                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                for sel in ("#site-header", "#page-tabs"):
                    assert _rgb(page, sel) == dark_header, ("phone dark", sel, _rgb(page, sel))
                assert _rgb(page, "#cftc-topbar") == dark_bg
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def _lin(channel: float) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _luminance(rgb: str) -> float:
    parts = [float(n) for n in re.findall(r"[\d.]+", rgb)[:3]]
    red, green, blue = (_lin(n) for n in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(fg: str, bg: str) -> float:
    lighter, darker = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


LIGHT_ACCENT = "rgb(154, 91, 0)"
DARK_GOLD = "rgb(245, 166, 35)"
WHITE = "rgb(255, 255, 255)"
BLACK = "rgb(0, 0, 0)"


def test_light_and_dark_accents_keep_strong_contrast():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    script = """() => {
      const pick = (sel) => {
        const el = document.querySelector(sel);
        if (!el) return null;
        const style = getComputedStyle(el);
        return {color: style.color, background: style.backgroundColor, borderBottom: style.borderBottomColor, borderTop: style.borderTopColor};
      };
      return {
        title: pick('#site-header h1'),
        header: pick('#site-header'),
        tabs: pick('#page-tabs'),
        activeTab: pick('#page-tabs .page-tab.active'),
        lightToggle: pick('.global-theme-btn[data-t="light"]'),
        darkToggle: pick('.global-theme-btn[data-t="dark"]'),
        pageTitle: pick('#topbar h1, #cftc-topbar h1, #summary-topbar h1'),
        section: pick('.sec-hdr'),
        commodity: pick('#comm-toggle .tbtn.active'),
        unit: pick('#unit-toggle .tbtn.active'),
        panelToggle: pick('#balance-toggle .tbtn.active'),
        body: getComputedStyle(document.body).backgroundColor,
        amber: getComputedStyle(document.body).getPropertyValue('--amber').trim()
      };
    }"""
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
                page.wait_for_selector("#unit-toggle .tbtn.active")

                def assert_light(label, sample):
                    assert sample["amber"].lower() == "#9a5b00", (label, sample["amber"])
                    assert sample["title"]["color"] == LIGHT_ACCENT, (label, sample["title"])
                    assert sample["activeTab"]["color"] == LIGHT_ACCENT, (label, sample["activeTab"])
                    assert sample["pageTitle"]["color"] == LIGHT_ACCENT, (label, sample["pageTitle"])
                    assert sample["header"]["borderBottom"] == LIGHT_ACCENT, (label, sample["header"])
                    assert sample["tabs"]["borderBottom"] == LIGHT_ACCENT, (label, sample["tabs"])
                    assert sample["lightToggle"]["background"] == LIGHT_ACCENT, (label, sample["lightToggle"])
                    assert sample["lightToggle"]["color"] == WHITE, (label, sample["lightToggle"])
                    for key in ("title", "activeTab"):
                        ratio = _contrast(sample[key]["color"], sample["header"]["background"])
                        assert ratio >= 4.5, (label, key, ratio, sample[key], sample["header"])
                    page_ratio = _contrast(sample["pageTitle"]["color"], sample["body"])
                    assert page_ratio >= 4.5, (label, "pageTitle", page_ratio, sample["pageTitle"])
                    toggle_ratio = _contrast(sample["lightToggle"]["color"], sample["lightToggle"]["background"])
                    assert toggle_ratio >= 4.5, (label, "LIGHT toggle", toggle_ratio)
                    blob = str(sample).lower()
                    assert "245, 166, 35" not in blob, (label, sample)
                    assert "#f5a623" not in blob, (label, sample)

                light = page.evaluate(script)
                assert_light("fundamentals", light)
                assert light["section"]["color"] == LIGHT_ACCENT
                assert light["commodity"]["background"] == LIGHT_ACCENT
                assert light["commodity"]["color"] == WHITE
                assert _contrast(light["commodity"]["color"], light["commodity"]["background"]) >= 4.5
                assert light["unit"]["background"] == LIGHT_ACCENT
                assert light["unit"]["color"] == WHITE
                assert light["panelToggle"]["background"] == LIGHT_ACCENT
                assert light["panelToggle"]["color"] == WHITE
                assert _contrast(light["section"]["color"], light["body"]) >= 4.5

                page.locator("button.page-tab[data-page=cftc]").click()
                page.wait_for_selector("#cftc-topbar h1")
                cftc = page.evaluate(script)
                assert_light("cftc", cftc)
                assert page.locator("#cftc-topbar h1").inner_text().strip().upper() == "CFTC COMMITMENT OF TRADERS"

                page.locator("button.page-tab[data-page=summary]").click()
                page.wait_for_selector("#summary-topbar h1")
                data = page.evaluate(script)
                assert_light("data", data)

                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                page.locator("button.page-tab[data-page=usda]").click()
                page.wait_for_selector("#topbar h1")
                dark = page.evaluate(script)
                assert dark["amber"].lower() == "#f5a623"
                assert dark["title"]["color"] == DARK_GOLD
                assert dark["activeTab"]["color"] == DARK_GOLD
                assert dark["pageTitle"]["color"] == DARK_GOLD
                assert dark["darkToggle"]["background"] == DARK_GOLD
                assert dark["darkToggle"]["color"] == BLACK
                assert dark["commodity"]["background"] == DARK_GOLD
                assert dark["commodity"]["color"] == BLACK
                assert dark["header"]["borderBottom"] == DARK_GOLD
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


SLATE = "rgb(17, 20, 24)"
PANEL = "rgb(24, 28, 34)"
SLATE_BORDER = "rgb(40, 47, 58)"
SLATE_TEXT = "rgb(230, 234, 240)"
LIGHT_CANVAS = "rgb(255, 255, 255)"


def test_password_gate_stays_dark_in_light_and_dark_theme_states():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    httpd = _server()
    sample = """() => {
      const pick = (sel) => {
        const el = document.querySelector(sel);
        if (!el) return null;
        const style = getComputedStyle(el);
        return {
          background: style.backgroundColor,
          color: style.color,
          border: style.borderTopColor,
          display: style.display
        };
      };
      return {
        html: getComputedStyle(document.documentElement).backgroundColor,
        bodyClass: document.body.className,
        body: getComputedStyle(document.body).backgroundColor,
        gate: pick('#pw-gate'),
        card: pick('#pw-gate .pw-card'),
        title: pick('#pw-gate .pw-title'),
        input: pick('#pw-input'),
        enter: pick('#pw-gate .pw-enter'),
        amber: getComputedStyle(document.body).getPropertyValue('--amber').trim()
      };
    }"""
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.add_init_script("localStorage.setItem('theme','light')")
                page.goto(
                    f"http://127.0.0.1:{httpd.server_address[1]}/index.html",
                    wait_until="domcontentloaded",
                )
                page.wait_for_selector("#pw-gate")

                def assert_gate_dark(label, shot):
                    assert shot["gate"]["display"] != "none", (label, shot["gate"])
                    assert shot["html"] == SLATE, (label, "html", shot["html"])
                    assert shot["gate"]["background"] == SLATE, (label, shot["gate"])
                    assert shot["card"]["background"] == PANEL, (label, shot["card"])
                    assert shot["card"]["border"] == SLATE_BORDER, (label, shot["card"])
                    assert shot["title"]["color"] == DARK_GOLD, (label, shot["title"])
                    assert shot["input"]["background"] == SLATE, (label, shot["input"])
                    assert shot["input"]["color"] == SLATE_TEXT, (label, shot["input"])
                    assert shot["input"]["border"] == SLATE_BORDER, (label, shot["input"])
                    assert shot["enter"]["background"] == DARK_GOLD, (label, shot["enter"])
                    assert shot["enter"]["color"] == BLACK, (label, shot["enter"])
                    assert shot["gate"]["background"] != LIGHT_CANVAS, (label, shot["gate"])
                    assert shot["html"] != LIGHT_CANVAS, (label, shot["html"])

                light = page.evaluate(sample)
                assert "light" in light["bodyClass"]
                assert light["amber"].lower() == "#9a5b00"
                assert_gate_dark("saved light theme", light)

                page.evaluate(
                    """() => {
                      document.body.classList.remove('light');
                      document.body.classList.add('dark');
                      localStorage.setItem('theme', 'dark');
                    }"""
                )
                dark = page.evaluate(sample)
                assert "dark" in dark["bodyClass"]
                assert dark["amber"].lower() == "#f5a623"
                assert_gate_dark("dark theme", dark)

                page.evaluate(
                    """() => {
                      document.body.classList.remove('dark');
                      document.body.classList.add('light');
                      localStorage.setItem('theme', 'light');
                    }"""
                )
                light_again = page.evaluate(sample)
                assert light_again["amber"].lower() == "#9a5b00"
                assert_gate_dark("light theme restored", light_again)

                page.fill("#pw-input", "Winnipeg")
                page.click("#pw-gate .pw-enter")
                page.wait_for_function("() => document.getElementById('pw-gate').style.display === 'none'")
                page.wait_for_selector("#balance-sheet table")
                unlocked_light = page.evaluate(
                    "() => getComputedStyle(document.body).backgroundColor"
                )
                assert unlocked_light == LIGHT_CANVAS
                page.locator('.global-theme-btn[data-t="dark"]').click()
                page.wait_for_function("() => document.body.classList.contains('dark')")
                page.wait_for_function(
                    "() => getComputedStyle(document.body).backgroundColor === 'rgb(17, 20, 24)'"
                )
                unlocked_dark = page.evaluate(
                    "() => getComputedStyle(document.body).backgroundColor"
                )
                assert unlocked_dark == SLATE
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

