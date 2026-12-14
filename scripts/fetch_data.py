#!/usr/bin/env python3
"""Fetch FPL league data and write data/league.json.

Weekly loser = lowest NET points in a finished gameweek,
where net = gameweek points - transfer hit. Ties share the "loss".
Exits non-zero (leaving the previous JSON untouched) if anything fails.
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LEAGUE_ID = 234723
BASE = "https://fantasy.premierleague.com/api"
OUT = Path(__file__).resolve().parent.parent / "data" / "league.json"


def get(path, retries=4):
    req = urllib.request.Request(
        f"{BASE}{path}", headers={"User-Agent": "Mozilla/5.0 (league-dashboard)"}
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as exc:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            print(f"retry {path}: {exc}", file=sys.stderr)
            time.sleep(2 ** attempt * 2)


def main():
    boot = get("/bootstrap-static/")
    finished = {e["id"] for e in boot["events"] if e["finished"]}
    current_gw = next((e["id"] for e in boot["events"] if e["is_current"]), None)

    standings, page = [], 1
    while True:
        s = get(f"/leagues-classic/{LEAGUE_ID}/standings/?page_standings={page}")
        standings += s["standings"]["results"]
        if not s["standings"]["has_next"]:
            break
        page += 1
    league_name = s["league"]["name"]
    players = {p["id"]: p["web_name"] for p in boot["elements"]}

    managers = {}
    for r in standings:
        hist = get(f"/entry/{r['entry']}/history/")
        gws = {}
        for g in hist["current"]:
            if g["event"] in finished:
                gws[g["event"]] = {
                    "gross": g["points"],
                    "hit": g["event_transfers_cost"],
                    "net": g["points"] - g["event_transfers_cost"],
                    "bench": g["points_on_bench"],
                }
        managers[r["entry"]] = {
            "id": r["entry"],
            "manager": r["player_name"],
            "team": r["entry_name"],
            "chips": {c["event"]: c["name"] for c in hist["chips"]},
            "gws": gws,
            "transfers": [
                {"out": players[t["element_out"]], "in": players[t["element_in"]]}
                for t in get(f"/entry/{r['entry']}/transfers/")
                if t["event"] == current_gw
            ],
            # hit for the current GW, which may not be finished yet
            "current_hit": next(
                (g["event_transfers_cost"] for g in hist["current"] if g["event"] == current_gw), 0
            ),
        }
        time.sleep(0.3)

    # Weekly results (finished gameweeks only)
    weeks = []
    for gw in sorted(finished):
        scores = [
            (m["id"], m["gws"][gw]["net"]) for m in managers.values() if gw in m["gws"]
        ]
        if not scores:
            continue
        low = min(n for _, n in scores)
        high = max(n for _, n in scores)
        weeks.append(
            {
                "gw": gw,
                "losers": [i for i, n in scores if n == low],
                "loser_net": low,
                "winners": [i for i, n in scores if n == high],
                "winner_net": high,
            }
        )

    # Cumulative net-of-hits total (the "true" league total) per manager
    table = []
    for m in managers.values():
        net_total = sum(g["net"] for g in m["gws"].values())
        hits = sum(g["hit"] for g in m["gws"].values())
        losses = sum(1 for w in weeks if m["id"] in w["losers"])
        table.append({**m, "net_total": net_total, "hits_total": hits, "losses": losses})

    data = {
        "league": league_name,
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "current_gw": current_gw,
        "last_finished_gw": max(finished) if finished else None,
        "standings_order": [r["entry"] for r in standings],
        "managers": table,
        "weeks": weeks,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # Leave the file alone if only the timestamp would change (avoids empty commits)
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        new = json.loads(json.dumps(data))
        old.pop("updated", None)
        new.pop("updated", None)
        if old == new:
            print("No changes")
            return
    OUT.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"Wrote {OUT} ({len(table)} managers, {len(weeks)} finished GWs)")


if __name__ == "__main__":
    main()
