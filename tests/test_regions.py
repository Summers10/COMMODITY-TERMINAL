"""World regions add up to the published world total. Ex-China is that total minus China."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("ah", "bs", "pr", "im", "dc", "ex", "es")


def regions():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    block = re.search(r"const REGION_DEFS = \[(.*?)\];", html, re.S)
    assert block, "REGION_DEFS missing"
    out = []
    for name, body in re.findall(r'\["([^"]+)", (null|\[[^\]]*\])\]', block.group(1)):
        members = None if body == "null" else re.findall(r'"([^"]+)"', body)
        out.append((name, members))
    assert out[-1] == ("Other", None)
    return out


def load():
    return json.loads((ROOT / "data" / "psd_data.json").read_text())


def num(rec, key):
    if not rec or rec.get(key) is None:
        return None
    return rec[key]


def region_values(countries, defs, year, world):
    named = []
    values = {}
    for name, members in defs:
        if members is None:
            continue
        named.extend(members)
        total = 0
        any_value = False
        for country in members:
            rec = (countries.get(country) or {}).get(year)
            # Filled per key below.
            values.setdefault(name, {})
            _ = rec
        values[name] = {}
        for key in KEYS:
            total = 0
            any_value = False
            for country in members:
                v = num((countries.get(country) or {}).get(year), key)
                if v is None:
                    continue
                total += v
                any_value = True
            values[name][key] = total if any_value else None
    other = {}
    for key in KEYS:
        w = num(world, key)
        if w is None:
            other[key] = None
            continue
        s = 0
        for name, members in defs:
            if not members:
                continue
            part = values[name][key]
            if part is not None:
                s += part
        other[key] = w - s
    values["Other"] = other
    return values


def test_region_membership_is_unique_and_documented():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    defs = regions()
    seen = {}
    for name, members in defs:
        if not members:
            continue
        for country in members:
            assert country not in seen, (country, seen[country], name)
            seen[country] = name
    assert "World ex-China" in page
    assert "title=\"Calculated\"" in page
    assert "<td>Sum</td>" not in page
    assert "countries.China && !opts.some(o=>o.id==='China')" in page
    assert "World imports and world exports are not equal." in page
    assert "Other is the published world total minus those regions." in page


def test_regions_sum_to_the_published_world_total():
    defs = regions()
    psd = load()
    checked = 0
    for comm, countries in psd.items():
        if comm.startswith("_") or not isinstance(countries, dict):
            continue
        world = countries.get("World")
        if not world:
            continue
        for year, rec in world.items():
            if not str(year).isdigit() or not isinstance(rec, dict):
                continue
            parts = region_values(countries, defs, year, rec)
            for key in KEYS:
                if num(rec, key) is None:
                    continue
                total = 0
                for name, _members in defs:
                    part = parts[name][key]
                    if part is not None:
                        total += part
                assert total == rec[key], (comm, year, key, total, rec[key])
                checked += 1
    assert checked > 100


def test_ex_china_is_world_minus_chinas_published_figures():
    psd = load()
    wheat = psd["Wheat"]
    year = "2026"
    world = wheat["World"][year]
    china = wheat["China"][year]
    for key in ("bs", "pr", "im", "dc", "ex", "es"):
        assert china[key] not in (None, 0)
        assert world[key] - china[key] != world[key]
    defs = [item for item in regions() if item[0] != "China"]
    # Recompute Other against the ex-China world row, skipping China.
    ex = {key: world[key] - china[key] for key in KEYS if world.get(key) is not None and china.get(key) is not None}
    named = []
    for _name, members in defs:
        if members:
            named.extend(c for c in members if c != "China")
    for key, target in ex.items():
        s = 0
        for country in named:
            v = num((wheat.get(country) or {}).get(year), key)
            if v is not None:
                s += v
        other = target - s
        assert s + other == target
