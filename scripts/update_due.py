#!/usr/bin/env python3
"""Print run=true if the data needs refreshing (used by the hourly schedule).

Two reasons to refresh, both read live from FPL:
  1. a gameweek deadline passed recently (new transfers and chips), or
  2. FPL has finished a gameweek that data/league.json doesn't include yet.
"""
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

from fetch_data import get

# FPL is often unavailable for a while right after a deadline, hence the delay.
# The window spans several hourly runs in case GitHub delays or skips one.
AFTER = timedelta(minutes=30)
UNTIL = timedelta(hours=3, minutes=30)


DATA = Path(__file__).resolve().parent.parent / "data" / "league.json"


def new_gameweek_finished(events):
    finished = [e["id"] for e in events if e["finished"]]
    try:
        have = json.loads(DATA.read_text(encoding="utf-8")).get("last_finished_gw") or 0
    except (OSError, ValueError):
        return True  # no usable data yet, so refresh
    return bool(finished) and max(finished) > have


def due(events, now):
    if new_gameweek_finished(events):
        return True
    for e in events:
        deadline = datetime.fromisoformat(e["deadline_time"].replace("Z", "+00:00"))
        if AFTER <= now - deadline <= UNTIL:
            return True
    return False


if __name__ == "__main__":
    try:
        events = get("/bootstrap-static/", retries=2)["events"]
        result = due(events, datetime.now(timezone.utc))
    except Exception as exc:  # noqa: BLE001 - a later hourly run will try again
        print(f"deadline check failed: {exc}", file=sys.stderr)
        result = False
    print(f"run={'true' if result else 'false'}")
