"""Plan at most one hour of publication jobs, in the exchange's local time."""
from datetime import datetime, timedelta, timezone
import json
import os
import sys
from zoneinfo import ZoneInfo

UTC = timezone.utc
SESSIONS = (("Asia/Seoul", 9, 0), ("America/New_York", 9, 30))
STEP = timedelta(minutes=5)


def session(now):
    for zone, hour, minute in SESSIONS:
        here = now.astimezone(ZoneInfo(zone))
        start = here.replace(hour=hour, minute=minute, second=0, microsecond=0)
        end = start + timedelta(hours=6, minutes=30)
        if start.weekday() < 5 and start - timedelta(hours=1) <= here <= end:
            return start.astimezone(UTC), end.astimezone(UTC)
    return None


def plan(now, first, manual=False):
    hours = session(now)
    slots = []
    for delay in range(0 if first else 5, 61, 5):
        tick = now + timedelta(minutes=delay)
        # Include one final observation after the bell, but never backfill missed slots.
        if (hours and hours[0] <= tick < hours[1] + STEP) or (first and manual and not delay):
            slots.append({"minutes": delay, "timer": f"market-wait-{delay:02d}m",
                          "due": int(tick.timestamp())})
    more = bool(slots and hours and now + timedelta(hours=1) < hours[1])
    return slots, more


def other_session(runs, current):
    return any(r["id"] < current and r["event"] in ("schedule", "push", "workflow_dispatch")
               and r["status"] in ("waiting", "in_progress", "queued", "pending", "requested")
               for r in runs)


def timely(due, now):
    return -15 <= now - due < 285


if __name__ == "__main__":
    if sys.argv[1] == "slot":
        due = int(sys.argv[2])
        age = int(datetime.now(UTC).timestamp()) - due
        print("Timer offset (seconds)", age, file=sys.stderr)
        if age < -15:
            raise RuntimeError("Expected environment wait timer is missing")
        print("ready=" + str(timely(due, due + age)).lower())
    else:
        first = sys.argv[1] == "first"
        runs = json.load(sys.stdin)["workflow_runs"] if first else []
        if other_session(runs, int(os.environ["GITHUB_RUN_ID"])):
            slots, more = [], False
            print("Another publication session is active.", file=sys.stderr)
        else:
            slots, more = plan(datetime.now(UTC), first, os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch")
        print("slots=" + json.dumps(slots, separators=(",", ":")))
        print("more=" + str(more).lower())
        print("Planned offsets (minutes):", [s["minutes"] for s in slots], file=sys.stderr)
