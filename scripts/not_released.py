"""A publisher page that says the report is not out yet is a skip, not an error.

USDA answers the next month's WASDE URL with HTTP 200 and a short HTML page
that says the file is not yet available. Fetchers leave the previous file in
place and exit 0. A later workflow treats that as a green skip.
"""
from __future__ import annotations

import sys


class NotReleased(Exception):
    """The response is the publisher's not-yet-released placeholder."""


def placeholder_reason(blob: bytes) -> str | None:
    """The phrase USDA prints on an unreleased file, or None."""
    if not blob:
        return None
    sample = blob[:8000].lower()
    if b"not yet available" in sample:
        return "not yet available"
    if b"not yet released" in sample:
        return "not yet released"
    return None


def skip_unreleased(message: str) -> None:
    """Exit 0. The previous data file stays as it was."""
    print(f"SKIP: {message}. Previous file left in place.", file=sys.stderr)
    print(f"::notice title=Not released yet::{message}")
    raise SystemExit(0)


def skip_if_unreleased(blob: bytes, label: str) -> None:
    reason = placeholder_reason(blob)
    if reason is not None:
        skip_unreleased(f"{label} is {reason}")
