#!/usr/bin/env python3
"""Print run=true if an FPL deadline passed recently (used by the hourly schedule).

Deadlines are read live from FPL, so rescheduled gameweeks are picked up.
"""
import sys
from datetime import datetime, timedelta, timezone

from fetch_data import get

# FPL is often unavailable for a while right after a deadline, hence the delay.
# The window spans several hourly runs in case GitHub delays or skips one.
AFTER = timedelta(minutes=30)
UNTIL = timedelta(hours=3, minutes=30)


def due(events, now):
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
