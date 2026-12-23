#!/usr/bin/env python3
"""Skip a daylight-saving first-run cron when local time is still before release+1 minute.

GitHub cron is UTC. Each Eastern (or other DST) first run is scheduled twice:
once at the summer UTC clock and once at the winter UTC clock. This gate lets
the matching slot proceed and skips the slot that is still early. Retry crons
and manual runs always proceed. A GitHub delay that pushes the early slot past
the local first-run minute also proceeds.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo


def parse_after(value: str) -> tuple[int, int]:
    hour, minute = value.split(":")
    return int(hour), int(minute)


def should_run(event_name: str, schedule: str, rules: dict[str, str], zone: str, now: datetime | None = None) -> tuple[bool, str]:
    if event_name != "schedule" or schedule not in rules:
        return True, "retry, manual, or non-gated schedule"
    local = (now or datetime.now(ZoneInfo(zone))).astimezone(ZoneInfo(zone))
    after = parse_after(rules[schedule])
    if (local.hour, local.minute) < after:
        return False, f"{local.isoformat()} is before {rules[schedule]} {zone}"
    return True, f"{local.isoformat()} is at or after {rules[schedule]} {zone}"


def parse_rule(raw: str) -> tuple[str, str]:
    cron, after = raw.rsplit("|", 1)
    parse_after(after)
    return cron, after


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zone", required=True)
    parser.add_argument("--rule", action="append", required=True, help="CRON|HH:MM local first-run minute")
    parser.add_argument("--now", help="ISO timestamp for tests")
    args = parser.parse_args(argv)
    rules = dict(parse_rule(item) for item in args.rule)
    now = datetime.fromisoformat(args.now) if args.now else None
    run, reason = should_run(
        os.environ.get("EVENT_NAME", ""),
        os.environ.get("SCHEDULE", ""),
        rules,
        args.zone,
        now,
    )
    print(reason)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"run={'true' if run else 'false'}\n")
    else:
        print(f"run={'true' if run else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
