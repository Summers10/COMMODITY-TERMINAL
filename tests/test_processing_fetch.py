"""ESMIS listing failures must not drop a crush refresh or its saved history."""
from __future__ import annotations

import urllib.error

import pytest

from scripts import fetch_processing


def _page(names):
    links = "".join(f'<a href="/files/{name}">{name}</a>' for name in names)
    return f"<html>{links}</html>".encode()


def test_later_listing_page_timeout_keeps_reports_already_found(monkeypatch):
    pages = {
        0: _page(["cafo1226.txt", "cafo1126.txt"]),
        1: _page(["cafo1026.txt"]),
    }

    def fake_get(url):
        page = int(url.rsplit("page=", 1)[1])
        if page >= 2:
            raise urllib.error.HTTPError(url, 504, "Gateway Time-out", hdrs=None, fp=None)
        return pages[page]

    monkeypatch.setattr(fetch_processing, "get", fake_get)
    urls, complete = fetch_processing.esmis_txt(
        fetch_processing.FATS, fetch_processing.re.compile(r"^cafo\d{4}\.txt$")
    )
    assert complete is False
    assert [url.rsplit("/", 1)[-1] for url in urls] == [
        "cafo1226.txt",
        "cafo1126.txt",
        "cafo1026.txt",
    ]


def test_first_listing_page_failure_still_raises(monkeypatch):
    def fake_get(url):
        raise urllib.error.HTTPError(url, 504, "Gateway Time-out", hdrs=None, fp=None)

    monkeypatch.setattr(fetch_processing, "get", fake_get)
    with pytest.raises(urllib.error.HTTPError):
        fetch_processing.esmis_txt(
            fetch_processing.FATS, fetch_processing.re.compile(r"^cafo\d{4}\.txt$")
        )


def test_unread_archive_months_stay_and_a_new_print_replaces_its_month():
    saved = {
        "months": [
            {"period": "2026-08", "value": 220.0},
            {"period": "2026-09", "value": 230.0},
            {"period": "2026-10", "value": 237.8},
        ]
    }
    fresh = {
        "2026-10": {"value": 238.1, "release": "2026-12-01"},
        "2026-11": {"value": 240.0, "release": "2026-12-01"},
    }
    merged = fetch_processing.keep_saved_months(fresh, saved)
    assert merged["2026-08"]["value"] == 220.0
    assert merged["2026-09"]["value"] == 230.0
    assert merged["2026-10"]["value"] == 238.1
    assert merged["2026-11"]["value"] == 240.0
    assert "2026-07" not in merged
