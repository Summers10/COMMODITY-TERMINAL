#!/usr/bin/env python3
"""
Basic USDA FAS PSD fetcher — grains only (Wheat, Corn, Soybeans, Canola).
Bulk CSV download from PSD Online, no API key required.
Saves data/psd_data.json.
"""
import os, sys, json, urllib.request, urllib.error, csv, io, zipfile, re, subprocess, html as html_lib
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo

try:
    from .not_released import NotReleased, placeholder_reason, skip_unreleased
except ImportError:
    from not_released import NotReleased, placeholder_reason, skip_unreleased
 
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "psd_data.json")
 
ATTR_MAP = {
    "Area Harvested": "ah", "Beginning Stocks": "bs",
    "Domestic Consumption": "dc", "Ending Stocks": "es",
    "Exports": "ex", "Feed Dom. Consumption": "fd",
    "FSI Consumption": "fi", "Imports": "im",
    "Production": "pr", "Yield": "yl",
    "TY Exports": "te", "TY Imports": "ti",
    "Total Distribution": "td", "Total Supply": "ts",
    "Feed Domestic Consumption": "fd",
    "Total Dom. Consumption": "dc",
    "Domestic Use": "dc",  # confirmed: this is what Cotton actually uses (not "Domestic Consumption")
    "Human Dom. Consumption": "dc",  # confirmed: this is what Sugar actually uses
    "Other Disappearance": "dc",  # Sugar domestic use is Human Dom. Consumption plus Other Disappearance
    "Loss": "loss",  # Cotton WASDE/PSD loss; part of total use, not mill use
}
 
SUM_ATTRS = {"ah", "bs", "dc", "es", "ex", "fd", "fi", "im", "pr", "te", "ti", "td", "ts", "loss"}
 
COMM_MAP = {
    "Wheat": "Wheat",
    "Corn": "Corn",
    "Soybeans": "Soybeans", "Soybean Oilseed": "Soybeans", "Oilseed, Soybean": "Soybeans",
    "Rapeseed": "Rapeseed/Canola", "Oilseed, Rapeseed": "Rapeseed/Canola", "Canola": "Rapeseed/Canola",
    "Oats": "Oats",
    "Oil, Palm": "Palm Oil",
    "Oil, Soybean": "Soybean Oil",
    "Oil, Rapeseed": "Rapeseed Oil",
    "Oil, Sunflowerseed": "Sunflower Oil",
    "Meal, Soybean": "Soybean Meal",
    "Meal, Rapeseed": "Rapeseed Meal",
    "Meal, Sunflowerseed": "Sunflower Meal",
    "Cotton": "Cotton",
    "Coffee, Green": "Coffee",        # confirmed exact string from a prior fetch log
    "Sugar, Centrifugal": "Sugar",    # confirmed exact string from a prior fetch log
    # Note: Cocoa is NOT tracked by USDA PSD at all (confirmed — no cocoa-related string
    # showed up anywhere in the "Unmapped" commodity list either). That's ICCO's domain,
    # not USDA's. Don't re-add a Cocoa entry here.
}
 
COUNTRIES = {
    "Algeria", "Argentina", "Australia", "Bangladesh", "Brazil", "Cameroon", "Canada",
    "China", "Colombia", "Cote d'Ivoire", "Ecuador", "Egypt", "Ethiopia", "European Union",
    "Ghana", "Honduras", "India", "Indonesia",
    "Iran", "Japan", "Kazakhstan", "Malaysia", "Mexico", "Morocco", "Nigeria",
    "Pakistan", "Paraguay", "Philippines", "Russia", "South Korea", "Taiwan",
    "Thailand", "Turkey", "Ukraine", "United States", "Vietnam",
}
 
COUNTRY_MAP = {
    "European Union (EU-27)": "European Union",
    "European Union-27": "European Union",
    "EU-27": "European Union", "EU27": "European Union",
    "Korea, South": "South Korea", "Korea, Republic of": "South Korea",
}
 
MIN_YEAR = 2015
BASE = "https://apps.fas.usda.gov/psdonline/downloads"
 
 
def download_zip(filename):
    url = f"{BASE}/{filename}"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "*/*",
    })
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()
 
 
# --- "Data as of" for the USDA numbers: the latest WASDE release this pull can reflect -------------
# The PSD bulk file doesn't say which release its numbers come from (its Calendar_Year/Month columns
# look like marketing-year fields, not release dates), so the release is inferred from USDA's published
# WASDE schedule: the latest release that was out (noon ET + ~1h for PSD to update) when we pulled.
# Entirely non-fatal: any problem here just means the page shows no WASDE date, plus a loud warning.
# The old https://www.usda.gov/oce/commodity/wasde address returns 403, so it is not used.
WASDE_URLS = [
    "https://www.usda.gov/about-usda/general-information/staff-offices/office-chief-economist/commodity-markets/wasde-report",
]
# Used only if the page can't be read. Both years confirmed against usda.gov's own schedule (12:00 ET).
FALLBACK_WASDE_SCHEDULE = [
    "2026-01-12", "2026-02-10", "2026-03-10", "2026-04-09", "2026-05-12", "2026-06-11",
    "2026-07-10", "2026-08-12", "2026-09-11", "2026-10-09", "2026-11-10", "2026-12-10",
    "2027-01-12", "2027-02-10", "2027-03-10", "2027-04-09", "2027-05-12", "2027-06-11",
    "2027-07-09", "2027-08-12", "2027-09-10", "2027-10-08", "2027-11-10", "2027-12-10",
]
WASDE_PSD_LATENCY = timedelta(hours=1)
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
 
 
def parse_wasde_schedule(page_html):
    """Pull every 'In YYYY the WASDE report will be released on Jan. 12, Feb. 10, ...' sentence."""
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", page_html))
    text = re.sub(r"\s+", " ", text)
    found = set()
    for m in re.finditer(r"In (\d{4}) the WASDE report will be released on", text):
        year = int(m.group(1))
        window = text[m.end(): m.end() + 260]
        got, last_month = [], 0
        for tok in re.finditer(r"([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2})(?!\d)", window):
            mon = _MONTHS.get(tok.group(1).lower())
            if mon is None or mon <= last_month:   # months must keep increasing; stops at the next sentence
                break
            last_month = mon
            try:
                got.append(date(year, mon, int(tok.group(2))))
            except ValueError:
                break
        if len(got) >= 6:                           # a real full-year list, not a stray fragment
            found.update(got)
    return sorted(found)
 
 
def fetch_wasde_schedule():
    last_err = None
    for url in WASDE_URLS:
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml",
            })
            with urllib.request.urlopen(req, timeout=30) as resp:
                sched = parse_wasde_schedule(resp.read().decode("utf-8", errors="replace"))
            if len(sched) >= 12:
                return sched
            last_err = f"{url}: only {len(sched)} release dates found"
        except Exception as e:
            last_err = f"{url}: {type(e).__name__}: {e}"
    raise ValueError(last_err or "no schedule found")
 
 
def resolve_wasde_release(schedule, now_utc):
    """Latest scheduled release (noon ET) that was already out, plus PSD update latency, at now_utc."""
    et = ZoneInfo("America/New_York")
    out = [d for d in schedule if datetime(d.year, d.month, d.day, 12, 0, tzinfo=et) + WASDE_PSD_LATENCY <= now_utc]
    return max(out) if out else None
 
 
def get_wasde_meta(now_utc):
    """Never raises. Returns (meta_fields, schedule, release_date) describing which WASDE the pulled data reflects."""
    problem = None
    try:
        schedule, source = fetch_wasde_schedule(), "usda.gov WASDE page"
    except Exception as e:
        schedule, source = [date.fromisoformat(d) for d in FALLBACK_WASDE_SCHEDULE], "built-in schedule"
        problem = f"could not read the WASDE schedule from usda.gov ({e}); using the built-in 2026-2027 schedule"
    release = resolve_wasde_release(schedule, now_utc)
    if release is None:
        problem = (problem + "; " if problem else "") + "no WASDE release found on or before today"
    elif now_utc.date() - release > timedelta(days=45):
        problem = (problem + "; " if problem else "") + f"latest known WASDE ({release}) is over 45 days old - schedule may be out of date"
    if problem:
        print(f"WARNING: WASDE date: {problem}", file=sys.stderr)
        print(f"::warning title=USDA data-as-of date::{problem}")
    print(f"WASDE release this data reflects: {release} (source: {source})")
    return {"wasde_release": release.isoformat() if release else None, "wasde_source": source}, schedule, release
 
 
# --- Prior WASDE snapshot -------------------------------------------------------------------------
# PSD only publishes the latest estimates, so "what did the previous WASDE say?" comes from this repo's own
# history: the workflow commits data/psd_data.json every day, so the version committed just BEFORE the current
# WASDE came out holds the previous release's numbers. Only the latest market year per commodity is kept (that is
# the column the tables compare). Non-fatal: if git history isn't available the page just shows no prior column.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PSD_REPO_PATH = "data/psd_data.json"
PRIOR_KEYS = ("ah", "bs", "pr", "im", "dc", "ex", "es", "loss")
 
 
def _git(*args):
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=90)
 
 
def get_prior_snapshot(result, current_release, schedule):
    """Never raises. Returns the _prior block, or None (after a loud warning) if it can't be built."""
    problem = None
    try:
        if current_release is None:
            raise ValueError("current WASDE release unknown")
        cutoff = datetime(current_release.year, current_release.month, current_release.day, 12, 0,
                          tzinfo=ZoneInfo("America/New_York"))
        log = _git("log", f"--until={cutoff.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
                   "-n", "1", "--format=%H", "--", PSD_REPO_PATH)
        commit = log.stdout.strip()
        if log.returncode != 0 or not commit:
            raise ValueError("no earlier commit of psd_data.json found - the workflow checkout must use fetch-depth: 0 "
                             f"(git said: {log.stderr.strip() or 'nothing'})")
        shown = _git("show", f"{commit}:{PSD_REPO_PATH}")
        if shown.returncode != 0:
            raise ValueError(f"could not read {PSD_REPO_PATH} at {commit[:10]}: {shown.stderr.strip()}")
        old = json.loads(shown.stdout)
        fetched = (old.get("_meta") or {}).get("fetched_at")
        if not fetched:
            raise ValueError(f"commit {commit[:10]} has no fetched_at - can't tell which release it holds")
        fetched_dt = datetime.strptime(fetched, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        prior_release = resolve_wasde_release(schedule, fetched_dt)
        if prior_release is None or prior_release >= current_release:
            raise ValueError(f"commit {commit[:10]} (pulled {fetched}) does not hold an earlier release than {current_release}")
 
        data, n_rows = {}, 0
        for comm, countries in result.items():
            if comm.startswith("_") or comm not in old:
                continue
            years = {y for yrs in countries.values() for y in yrs}
            if not years:
                continue
            latest = max(years)
            for country, yrs in countries.items():
                rec = ((old.get(comm) or {}).get(country) or {}).get(latest)
                if not rec:
                    continue
                slim = {k: rec[k] for k in PRIOR_KEYS if k in rec}
                if slim:
                    data.setdefault(comm, {}).setdefault(country, {})[latest] = slim
                    n_rows += 1
        if not data:
            raise ValueError(f"commit {commit[:10]} shares no commodity/country rows with the current data")
        print(f"Prior WASDE snapshot: release {prior_release} from commit {commit[:10]} (pulled {fetched}) - "
              f"{len(data)} commodities, {n_rows} country rows")
        return {"release": prior_release.isoformat(), "commit": commit[:10], "fetched_at": fetched, "data": data}
    except Exception as e:
        problem = f"{type(e).__name__}: {e}"
    print(f"WARNING: prior-WASDE comparison unavailable - {problem}", file=sys.stderr)
    print(f"::warning title=Prior WASDE comparison unavailable::{problem}")
    return None


WORLD_PRIOR_KEYS = ("ah", "bs", "pr", "im", "ts", "dc", "ex", "es", "yl", "loss")


def _load_json_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "COMMODITY-TERMINAL"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def grain_world_at_release(prior_release):
    """Read-only World rows for the prior WASDE release from GRAIN-TERMINAL.

    Returns (commodity -> year -> fields, commit sha). Never writes to that repo.
    """
    try:
        listed = subprocess.run(
            ["gh", "api", "repos/Summers10/GRAIN-TERMINAL/commits?path=data/psd_data.json&per_page=40"],
            capture_output=True, text=True, timeout=60,
        )
        commits = json.loads(listed.stdout) if listed.returncode == 0 else []
    except Exception as e:
        print(f"WARNING: GRAIN-TERMINAL commit list failed ({e})", file=sys.stderr)
        commits = []
    prior_d = date.fromisoformat(prior_release)
    newer, older = [], None
    for c in commits:
        cdt = datetime.fromisoformat(c["commit"]["committer"]["date"].replace("Z", "+00:00")).date()
        if cdt >= prior_d:
            newer.append(c["sha"])
        else:
            older = c["sha"]
            break
    candidates = []
    if newer:
        candidates.append(newer[-1])
    if older:
        candidates.append(older)
    known = "b07a2a51cabd626f8959bfebb8773c949c055af3"
    if known not in candidates:
        candidates.append(known)
    for sha in candidates:
        url = f"https://raw.githubusercontent.com/Summers10/GRAIN-TERMINAL/{sha}/data/psd_data.json"
        try:
            doc = _load_json_url(url)
        except Exception as e:
            print(f"WARNING: could not read GRAIN-TERMINAL {sha[:10]} ({e})", file=sys.stderr)
            continue
        prel = (doc.get("_prior") or {}).get("release")
        meta_rel = (doc.get("_meta") or {}).get("wasde_release")
        worlds = {}
        if prel == prior_release:
            for comm, countries in ((doc.get("_prior") or {}).get("data") or {}).items():
                world = (countries or {}).get("World")
                if isinstance(world, dict) and world:
                    worlds[comm] = world
            if worlds:
                print(f"GRAIN-TERMINAL prior World from {sha[:10]} _prior release {prel}")
                return worlds, sha
        if meta_rel == prior_release:
            for comm, countries in doc.items():
                if comm.startswith("_") or not isinstance(countries, dict):
                    continue
                world = countries.get("World")
                if isinstance(world, dict) and world:
                    worlds[comm] = world
            if worlds:
                print(f"GRAIN-TERMINAL prior World from {sha[:10]} wasde_release {meta_rel}")
                return worlds, sha
    print(f"WARNING: no GRAIN-TERMINAL World snapshot for {prior_release}", file=sys.stderr)
    return {}, None


def fill_world_prior_gaps(result, merged, grain_worlds, grain_sha, wheat_use):
    """Fill missing World prior fields. Own history wins; GRAIN fills gaps.

    A wheat domestic-use figure that is actually WASDE total use is treated as a
    gap when GRAIN has a different domestic-consumption figure.
    """
    sources = {}
    label = f"GRAIN-TERMINAL {grain_sha[:10]}" if grain_sha else "GRAIN-TERMINAL"
    for comm, countries in result.items():
        if comm.startswith("_") or not isinstance(countries, dict) or "World" not in countries:
            continue
        years = [y for y in countries["World"] if str(y).isdigit()]
        if not years:
            continue
        latest = max(years)
        slot = merged.setdefault(comm, {}).setdefault("World", {}).setdefault(latest, {})
        grain = ((grain_worlds or {}).get(comm) or {}).get(latest) or {}
        src = {}
        for key in WORLD_PRIOR_KEYS:
            have = slot.get(key)
            grain_val = grain.get(key)
            if have is None:
                if grain_val is not None:
                    slot[key] = grain_val
                    src[key] = label
                elif have is not None:
                    src[key] = "own history"
                else:
                    src[key] = "missing"
            else:
                src[key] = "own history"
        sources[comm] = src
    return sources
 
 
def _store_psd_value(slot, comm_name, attr, short, val):
    """Write one PSD attribute. Sugar domestic use is the sum of the published parts."""
    if comm_name == "Sugar" and short == "dc" and attr in ("Human Dom. Consumption", "Other Disappearance"):
        slot[short] = slot.get(short, 0) + val
        return
    slot[short] = val


def parse_csv_zip(zipdata, result, world_by_country, unmapped_attrs, official_world):
    count = 0
    unseen = set()
    zf = zipfile.ZipFile(io.BytesIO(zipdata))
    for fname in zf.namelist():
        if not fname.lower().endswith('.csv'):
            continue
        print(f"    Parsing {fname}...", end=" ", flush=True)
        fc = 0
        with zf.open(fname) as f:
            text = io.TextIOWrapper(f, encoding='utf-8-sig')
            reader = csv.DictReader(text)
            for row in reader:
                comm = row.get("Commodity_Description", "")
                if comm not in COMM_MAP:
                    unseen.add(comm)
                    continue
                comm_name = COMM_MAP[comm]
 
                country = row.get("Country_Name", "")
                country = COUNTRY_MAP.get(country, country)
 
                attr = row.get("Attribute_Description", "")
                short = ATTR_MAP.get(attr)
                if not short:
                    # Track attributes we're dropping, per mapped commodity, so a commodity
                    # reporting a field under an unexpected name (like Cotton's consumption
                    # figure) is actually visible instead of silently discarded.
                    unmapped_attrs.setdefault(comm_name, set()).add(attr)
                    continue
 
                year = row.get("Market_Year", "")
                try:
                    if int(year) < MIN_YEAR:
                        continue
                except (ValueError, TypeError):
                    continue
 
                value = row.get("Value", "0")
                if value:
                    value = value.replace(",", "").strip()
                try:
                    v = float(value) if value else 0
                except (ValueError, TypeError):
                    continue
 
                val = round(v, 2) if short == "yl" else int(round(v))
 
                if country == "World":
                    # PSD's own world aggregate, when the bulk file prints one.
                    slot = official_world.setdefault(comm_name, {}).setdefault(year, {})
                    _store_psd_value(slot, comm_name, attr, short, val)
                elif short in SUM_ATTRS:
                    # Every PSD country, not only the ones kept for the country tables.
                    slot = world_by_country.setdefault(comm_name, {}).setdefault(year, {}).setdefault(short, {})
                    if comm_name == "Sugar" and short == "dc" and country in slot:
                        slot[country] += val
                    else:
                        slot[country] = val

                if country in COUNTRIES:
                    slot = result.setdefault(comm_name, {}).setdefault(country, {}).setdefault(year, {})
                    _store_psd_value(slot, comm_name, attr, short, val)
                    fc += 1
 
        print(f"{fc} records")
        count += fc
 
    if unseen:
        print(f"    Unmapped (ignored, not in scope): {sorted(unseen)}")
    return count
 
 
def build_world(result, world_by_country, official_world):
    """One World row per commodity and marketing year.

    Prefer the World aggregate PSD itself publishes. Otherwise sum every country
    in the bulk file. Yield is not summed: a sum of yields is not a yield.
    """
    for comm in set(world_by_country) | set(official_world):
        years = set(world_by_country.get(comm, {})) | set(official_world.get(comm, {}))
        world = {}
        for year in years:
            official = official_world.get(comm, {}).get(year)
            if official:
                world[year] = dict(official)
                continue
            summed = {}
            for attr, countries in world_by_country.get(comm, {}).get(year, {}).items():
                if attr == "yl":
                    continue
                summed[attr] = sum(countries.values())
            if summed:
                world[year] = summed
        if world:
            result.setdefault(comm, {})["World"] = world


def fetch_wasde_pdf_text():
    """Latest released WASDE PDF. A not-yet-available page is skipped, not published."""
    import io
    import pdfplumber
    page_url = "https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates"
    req = urllib.request.Request(page_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            html = resp.read().decode("utf-8", "replace")
    except Exception as e:
        # Last known direct file, used only when the index page itself cannot be read.
        html = 'href="https://esmis.nal.usda.gov/sites/default/release-files/796099/wasde1026.pdf"'
        print(f"WASDE index unavailable ({e}); trying the direct October 2026 file", file=sys.stderr)
    found = {}
    for href, code in re.findall(r'href="([^"]+wasde(\d{4})\.pdf)"', html):
        if href.startswith("/"):
            href = "https://esmis.nal.usda.gov" + href
        found.setdefault(code, href)
    if not found:
        raise ValueError("no WASDE pdf link on the ESMIS publication page")
    notes = []
    saw_placeholder = False
    saw_error = False
    for code in ordered_wasde_codes(found):
        href = found.get(code) or f"https://www.usda.gov/oce/commodity/wasde/wasde{code}.pdf"
        try:
            req = urllib.request.Request(href, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                blob = resp.read()
        except Exception as e:
            notes.append(f"{href} was not downloaded ({e})")
            saw_error = True
            continue
        kind = wasde_body_kind(blob)
        if kind == "placeholder":
            saw_placeholder = True
            notes.append(f"{href} is not released yet")
            continue
        if kind != "pdf" or len(blob) < 100_000:
            raise ValueError(f"WASDE download was not a PDF ({len(blob)} bytes) from {href}")
        with pdfplumber.open(io.BytesIO(blob)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        if "WASDE" not in text:
            raise ValueError("WASDE PDF had no extractable text")
        if notes:
            print("WASDE PDF notes: " + "; ".join(notes))
        return text, href
    detail = "; ".join(notes) if notes else "no candidates"
    if saw_placeholder and not saw_error:
        raise NotReleased(f"WASDE PDF is not released yet ({detail})")
    raise ValueError(f"no released WASDE PDF ({detail})")


WASDE_PAGE = (
    "https://www.usda.gov/about-usda/general-information/staff-offices/"
    "office-chief-economist/commodity-markets/wasde-report"
)


def _wasde_code_key(code):
    month, year = int(code[:2]), int(code[2:])
    if not 1 <= month <= 12:
        return (0, 0)
    return (2000 + year, month)


def wasde_body_kind(blob: bytes) -> str:
    """'xml', 'pdf', 'placeholder', or 'corrupt'.

    USDA answers the next month's URL with HTTP 200 and a short HTML page that
    says the file is not yet available. That is not a released report.
    """
    if blob.startswith(b"%PDF"):
        return "pdf"
    sample = blob[:8000].lower()
    if b"<report" in sample:
        return "xml"
    if placeholder_reason(blob):
        return "placeholder"
    return "corrupt"


def previous_wasde_code(code: str):
    month, year = int(code[:2]), int(code[2:])
    if not 1 <= month <= 12:
        return None
    if month == 1:
        return f"12{(year - 1) % 100:02d}"
    return f"{month - 1:02d}{year:02d}"


def ordered_wasde_codes(codes):
    """Newest first. The month before the newest is included so an unreleased link can fall back."""
    unique = sorted(set(codes), key=_wasde_code_key, reverse=True)
    if not unique:
        return []
    prev = previous_wasde_code(unique[0])
    if prev and prev not in unique and _wasde_code_key(prev) != (0, 0):
        unique.append(prev)
    return unique


def select_released_wasde(candidates, getter):
    """Return the first released XML. Skip a not-yet-available page. A corrupt body fails.

    If every candidate is the unreleased placeholder, raise NotReleased so the
    fetcher exits 0 and leaves the previous file. A download error still fails.
    """
    notes = []
    saw_placeholder = False
    saw_error = False
    for download, official in candidates:
        try:
            blob = getter(download)
        except Exception as e:
            notes.append(f"{download} was not downloaded ({e})")
            saw_error = True
            continue
        kind = wasde_body_kind(blob)
        if kind == "placeholder":
            saw_placeholder = True
            notes.append(f"{download} is not released yet")
            continue
        if kind != "xml":
            raise ValueError(f"WASDE download was not XML ({len(blob)} bytes) from {download}")
        return blob, download, official, notes
    detail = "; ".join(notes) if notes else "no candidates"
    if saw_placeholder and not saw_error:
        raise NotReleased(f"WASDE is not released yet ({detail})")
    raise ValueError(f"no released WASDE XML ({detail})")


def latest_wasde_xml_url():
    """The newest wasdeMMYY.xml link on the USDA page. It may still be the unreleased month."""
    return usda_wasde_candidates()[0][0]


def _wasde_page(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "replace")


def usda_wasde_candidates():
    """(download URL, official URL) newest first, including the month before the newest link."""
    page = _wasde_page(WASDE_PAGE)
    codes = ordered_wasde_codes(
        re.findall(r"https://www\.usda\.gov/oce/commodity/wasde/wasde(\d{4})\.xml", page)
    )
    if not codes:
        raise ValueError("the USDA WASDE page listed no oce/commodity/wasde XML file")
    return [
        (f"https://www.usda.gov/oce/commodity/wasde/wasde{code}.xml",) * 2
        for code in codes
    ]


def esmis_wasde_candidates():
    """Same wasdeMMYY.xml files, from the ESMIS release page the PDF fetch already uses."""
    page_url = "https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates"
    page = _wasde_page(page_url)
    found = {}
    for href, code in re.findall(r'href="([^"]*wasde(\d{4})\.xml)"', page):
        if href.startswith("/"):
            href = "https://esmis.nal.usda.gov" + href
        found[code] = href
    if not found:
        raise ValueError("the ESMIS WASDE page listed no XML file")
    out = []
    for code in ordered_wasde_codes(found):
        href = found.get(code) or f"https://www.usda.gov/oce/commodity/wasde/wasde{code}.xml"
        official = f"https://www.usda.gov/oce/commodity/wasde/wasde{code}.xml"
        out.append((href, official))
    return out


def esmis_wasde_xml_url():
    href, official = esmis_wasde_candidates()[0]
    return href, official


def resolve_wasde_xml():
    """Prefer the usda.gov file. GitHub-hosted runners are often answered 403, so use the identical ESMIS copy."""
    try:
        url = latest_wasde_xml_url()
        return url, url, None
    except Exception as e:
        blocked = f"usda.gov: {e}"
    href, official = esmis_wasde_xml_url()
    return href, official, blocked


def _download_wasde(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def load_wasde_xml_bytes():
    """The newest released WASDE XML. An unreleased placeholder is skipped, not published."""
    notes = []
    candidates = []
    try:
        candidates.extend(usda_wasde_candidates())
    except Exception as e:
        notes.append(f"usda.gov: {e}")
    try:
        for item in esmis_wasde_candidates():
            if item not in candidates:
                candidates.append(item)
    except Exception as e:
        notes.append(f"ESMIS: {e}")
    try:
        blob, url, official, skipped = select_released_wasde(candidates, _download_wasde)
    except ValueError:
        if notes and not candidates:
            raise ValueError("WASDE XML was not downloaded (" + "; ".join(notes) + ")")
        raise
    return blob, url, official, notes + skipped


def fetch_wheat_by_class():
    """U.S. wheat by class from the official WASDE XML. Raises if the table is not there."""
    from wasde_tables import parse_wheat_by_class
    blob, url, official, notes = load_wasde_xml_bytes()
    if wasde_body_kind(blob) != "xml":
        raise ValueError(f"WASDE download was not XML ({len(blob)} bytes) from {url}")
    doc = parse_wheat_by_class(blob, url)
    doc["official_url"] = official
    if notes:
        doc["fetch_note"] = "; ".join(notes)
        print("  WASDE XML notes: " + doc["fetch_note"])
    doc["fetched_at"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    from wheat_class import load_ers_supply_text, merge_wheat_class

    def _get(target):
        req = urllib.request.Request(target, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.read()

    ers_text, ers_meta = load_ers_supply_text(_get)
    print(f"  ERS wheat history via {ers_meta.get('via')}: {ers_meta.get('file_url')}")
    return merge_wheat_class(doc, ers_text, ers_meta)


def write_wheat_class(doc):
    path = os.path.join(os.path.dirname(OUT), "wheat_class.json")
    with open(path, "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    print(f"Saved {path} ({os.path.getsize(path):,} bytes) from {doc.get('source_url')}")


def main():
    print("Fetching FAS PSD data (grains-only, bulk CSV)...")
 
    files_to_try = ["psd_alldata_csv.zip", "psd_grains_csv.zip", "psd_oilseeds_csv.zip"]
 
    result = {}
    world_by_country = {}
    official_world = {}
    unmapped_attrs = {}
    downloaded = []
 
    for filename in files_to_try:
        try:
            print(f"  {filename}...", end=" ", flush=True)
            data = download_zip(filename)
            print(f"OK ({len(data):,} bytes)")
            count = parse_csv_zip(data, result, world_by_country, unmapped_attrs, official_world)
            if count > 0:
                downloaded.append(filename)
            if filename == "psd_alldata_csv.zip" and count > 0:
                break  # alldata covers everything we need; skip redundant category files
        except urllib.error.HTTPError as e:
            print(f"{e.code} {e.reason}")
        except Exception as e:
            print(f"error: {e}")
 
    if unmapped_attrs:
        print("\nUnmapped attributes per commodity (dropped — not in ATTR_MAP):")
        for comm_name, attrs in sorted(unmapped_attrs.items()):
            print(f"  {comm_name}: {sorted(attrs)}")
 
    if not result:
        print("\nERROR: No data fetched from any source.", file=sys.stderr)
        sys.exit(1)
 
    # World history is the PSD world aggregate when the file has one, otherwise the
    # sum of every PSD country (deduped). WASDE is applied afterwards as a check.
    print("\nBuilding World rows from PSD...")
    build_world(result, world_by_country, official_world)
    for comm in ("Wheat", "Corn", "Soybeans", "Rapeseed/Canola"):
        w = result.get(comm, {}).get("World", {})
        latest = max(w) if w else None
        pr = (w.get(latest) or {}).get("pr") if latest else None
        print(f"  {comm} {latest}: production {pr:,} " if pr else f"  {comm}: no World production")

    print("\nReading the latest WASDE world and U.S. tables...")
    try:
        from wasde_tables import apply_to_psd, parse_wasde
        wasde_text, wasde_url = fetch_wasde_pdf_text()
        wasde_parsed = parse_wasde(wasde_text)
        us_psd = result.get("Wheat", {}).get("United States", {}).get("2026", {}).get("pr")
        us_wasde = wasde_parsed["wheat_us"]["current"]["pr"]
        if us_psd is None or abs(us_psd - us_wasde) > 100:
            raise ValueError(f"U.S. wheat production PSD {us_psd} vs WASDE {us_wasde}")
        prior_wasde = apply_to_psd(result, wasde_parsed)
        from wasde_tables import attach_official_us_units
        attach_official_us_units(result, prior_wasde, wasde_text)
        print(f"  WASDE-{wasde_parsed.get('wasde_number')} {wasde_parsed.get('dated')} from {wasde_url}")
        print(f"  World wheat 2026/27 production {result['Wheat']['World']['2026']['pr']:,} thousand MT")
    except NotReleased as e:
        skip_unreleased(str(e))
    except Exception as e:
        print(f"\nERROR: WASDE world tables were not applied ({e}). Refusing to publish.", file=sys.stderr)
        sys.exit(1)

    # Sanity check against known plausible production ranges (latest complete MY).
    # Units are commodity-specific: 1000 MT for grains/oils/meals, 1000 bales for cotton
    # (kept in cotton's native USDA unit rather than force-converting to MT).
    SANITY_RANGES = {
        "Wheat":            (700_000, 900_000),
        "Corn":             (1_100_000, 1_400_000),
        "Soybeans":         (350_000, 500_000),
        "Rapeseed/Canola":  (70_000, 110_000),
        "Oats":             (18_000, 30_000),
        "Palm Oil":         (70_000, 92_000),
        "Soybean Oil":      (60_000, 82_000),
        "Rapeseed Oil":     (28_000, 42_000),
        "Sunflower Oil":    (18_000, 28_000),
        "Soybean Meal":     (220_000, 320_000),
        "Rapeseed Meal":    (36_000, 58_000),
        "Sunflower Meal":   (18_000, 34_000),
        "Cotton":           (100_000, 145_000),
        "Coffee":           (150_000, 200_000),  # confirmed: reported in thousands of 60kg bags, not MT
        "Sugar":            (165_000, 200_000),
    }
    SANITY_UNITS = {"Cotton": "k bales", "Coffee": "k bags (60kg)"}
    print("\nSanity checking World production...")
    warnings = []
    REQUIRE_WORLD = {"Wheat", "Corn", "Soybeans", "Soybean Oil", "Cotton"}
    for comm, (lo, hi) in SANITY_RANGES.items():
        unit = SANITY_UNITS.get(comm, "kMT")
        world = result.get(comm, {}).get("World", {})
        if not world:
            if comm in REQUIRE_WORLD:
                warnings.append(f"  {comm}: NO published WASDE World row")
            else:
                print(f"  {comm}: world not in the parsed WASDE tables (shown as not available)")
            continue
        latest_yr, latest_pr = None, 0
        for yr in sorted(world.keys(), reverse=True):
            pr = world[yr].get("pr", 0) or 0
            if pr > 0:
                latest_yr, latest_pr = yr, pr
                break
        if latest_pr == 0:
            warnings.append(f"  {comm}: production = 0 (unexpected)")
        elif not (lo <= latest_pr <= hi):
            warnings.append(f"  {comm} {latest_yr}: production = {latest_pr:,} out of expected range [{lo:,}, {hi:,}] — POSSIBLE BUG")
        else:
            print(f"  OK {comm} {latest_yr}: {latest_pr:,} {unit} (within [{lo:,}, {hi:,}])")
 
    # Domestic consumption is required to compute Stocks/Use % — check it isn't entirely
    # missing (e.g. a commodity reporting its consumption under an attribute name not yet
    # in ATTR_MAP), separately from the production-range check above.
    print("\nSanity checking World consumption (dc) is populated...")
    for comm in COMM_MAP.values():
        world = result.get(comm, {}).get("World", {})
        if not world:
            continue
        recent_years = sorted(world.keys(), reverse=True)[:3]
        dc_values = [world[yr].get("dc") for yr in recent_years]
        if all(v is None or v == 0 for v in dc_values):
            warnings.append(f"  {comm}: World 'Domestic Consumption' (dc) is 0/missing for all of the last "
                             f"{len(recent_years)} years — Stocks/Use % will be blank. This commodity likely "
                             f"reports consumption under an attribute name not in ATTR_MAP.")
 
    if warnings:
        print("\nSANITY CHECK WARNINGS:")
        for w in warnings:
            print(w)
        # Fail loud: do not silently ship data that fails sanity checks
        sys.exit(1)
 
    meta = {"fetched_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
    wasde_meta, schedule, release = get_wasde_meta(datetime.now(timezone.utc))
    meta.update(wasde_meta)
    meta["wasde_number"] = wasde_parsed.get("wasde_number")
    meta["world_note"] = "World rows are the PSD world aggregate, or the sum of every PSD country when PSD does not print one. The current marketing year uses the WASDE figure when the two disagree by more than rounding."
    # Prior month is the WASDE Sep column of this edition (the previous month's estimate).
    prior_release = None
    if release is not None:
        earlier = [d for d in schedule if d < release]
        prior_release = max(earlier).isoformat() if earlier else None
    # Country rows that WASDE's summary tables do not print (Canada wheat, Brazil
    # soybeans, and so on) take the previous PSD vintage. WASDE's own previous-month
    # column replaces those keys where it exists.
    git_prior = get_prior_snapshot(result, release, schedule)
    merged = {}
    if git_prior and git_prior.get("data"):
        merged = git_prior["data"]
    grain_worlds, grain_sha = grain_world_at_release(prior_release) if prior_release else ({}, None)
    wheat_use = ((wasde_parsed.get("wheat_world") or {}).get("prior") or {}).get("dc")
    prior_sources = fill_world_prior_gaps(result, merged, grain_worlds, grain_sha, wheat_use)
    for comm, countries in (prior_wasde or {}).items():
        for country, years in countries.items():
            for year, fields in years.items():
                slot = merged.setdefault(comm, {}).setdefault(country, {}).setdefault(year, {})
                for key, val in fields.items():
                    if val is None:
                        continue
                    slot[key] = val
                    if country == "World":
                        prior_sources.setdefault(comm, {})[key] = "WASDE previous-month column"
    print("\nWorld prior sources:")
    for comm in sorted(prior_sources):
        fields = prior_sources[comm]
        bits = ", ".join(f"{k}={fields[k]}" for k in ("pr", "es", "dc", "ah", "bs", "im", "ex", "ts") if k in fields)
        print(f"  {comm}: {bits}")
    meta["world_prior_sources"] = prior_sources
    prior = {
        "release": prior_release,
        "source": "WASDE previous-month column, else this repo's prior PSD vintage, else GRAIN-TERMINAL's prior-release World row",
        "data": merged,
    } if merged else None
 
    # The page only reads these balance-sheet fields. Drop the rest so the file stays small.
    keep = set(PRIOR_KEYS) | {"ts", "yl", "ah_ac", "yl_bu"}
    for comm, countries in result.items():
        if comm.startswith("_"):
            continue
        for years in countries.values():
            for rec in years.values():
                if isinstance(rec, dict):
                    for key in list(rec):
                        if key not in keep:
                            del rec[key]

    print("\nReading U.S. wheat by class from the WASDE XML...")
    try:
        wheat_class = fetch_wheat_by_class()
        if str(wheat_class.get("wasde_number")) != str(wasde_parsed.get("wasde_number")):
            raise ValueError(
                f"XML is WASDE-{wheat_class.get('wasde_number')} but the PDF is WASDE-{wasde_parsed.get('wasde_number')}"
            )
    except NotReleased as e:
        skip_unreleased(str(e))
    except Exception as e:
        print(f"\nERROR: U.S. wheat by class was not read ({e}). Refusing to publish.", file=sys.stderr)
        sys.exit(1)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    write_wheat_class(wheat_class)
    with open(OUT, "w") as f:
        result["_meta"] = meta
        if prior:
            result["_prior"] = prior
        json.dump(result, f, separators=(",", ":"))
        f.write("\n")
 
    size = os.path.getsize(OUT)
    comms = sorted(k for k in result.keys() if not k.startswith("_"))
    print(f"\nDownloaded from: {', '.join(downloaded)}")
    print(f"Commodities ({len(comms)}): {', '.join(comms)}")
    for c in comms:
        print(f"  {c}: {len(result[c])} entries {'(+World)' if 'World' in result[c] else ''}")
    print(f"Saved {OUT} ({size:,} bytes)")
 
 
if __name__ == "__main__":
    main()
 
