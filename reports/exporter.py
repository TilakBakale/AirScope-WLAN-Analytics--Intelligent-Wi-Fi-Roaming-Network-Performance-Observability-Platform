from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from database.manager import Database
from utils.ist_time import ist_iso, ist_minus, now_ist


def _since_iso(hours: int) -> str:
    dt = ist_minus(hours=hours)
    return ist_iso(dt)


def export_bundle(db: Database, out_dir: Path, hours: int = 24) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    since = _since_iso(hours)
    stamp = now_ist().strftime("%Y%m%d_%H%M%S")

    paths: dict[str, Path] = {}

    def dump_csv(name: str, rows: list[dict[str, Any]]) -> Path:
        p = out_dir / f"{name}_{stamp}.csv"
        if not rows:
            p.write_text("", encoding="utf-8")
            paths[name] = p
            return p
        fieldnames = list(rows[0].keys())
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k) for k in fieldnames})
        paths[name] = p
        return p

    wlan = [dict(r) for r in db.query_sql("SELECT * FROM wireless_samples WHERE ts >= ? ORDER BY ts ASC", (since,))]
    ping = [dict(r) for r in db.query_sql("SELECT * FROM ping_samples WHERE ts >= ? ORDER BY ts ASC", (since,))]
    tp = [dict(r) for r in db.query_sql("SELECT * FROM throughput_samples WHERE ts >= ? ORDER BY ts ASC", (since,))]
    roam = [dict(r) for r in db.query_sql("SELECT * FROM roaming_events WHERE ts >= ? ORDER BY ts ASC", (since,))]
    alerts = [dict(r) for r in db.query_sql("SELECT * FROM alerts WHERE ts >= ? ORDER BY ts ASC", (since,))]
    analytics = [dict(r) for r in db.query_sql("SELECT * FROM analytics_snapshots WHERE ts >= ? ORDER BY ts ASC", (since,))]
    reach = [dict(r) for r in db.query_sql("SELECT * FROM reachability_samples WHERE ts >= ? ORDER BY ts ASC", (since,))]
    wfp = [dict(r) for r in db.query_sql("SELECT * FROM wifi_profiles_snapshots WHERE ts >= ? ORDER BY ts ASC", (since,))]
    wfn = [dict(r) for r in db.query_sql("SELECT * FROM wifi_neighbors_snapshots WHERE ts >= ? ORDER BY ts ASC", (since,))]
    wlev = [dict(r) for r in db.query_sql("SELECT * FROM wlan_events WHERE ts_ingested >= ? ORDER BY ts_ingested ASC", (since,))]
    pwr = [dict(r) for r in db.query_sql("SELECT * FROM power_samples WHERE ts >= ? ORDER BY ts ASC", (since,))]

    dump_csv("wireless_samples", wlan)
    dump_csv("ping_samples", ping)
    dump_csv("throughput_samples", tp)
    dump_csv("roaming_events", roam)
    dump_csv("alerts", alerts)
    dump_csv("analytics_snapshots", analytics)
    dump_csv("reachability_samples", reach)
    dump_csv("wifi_profiles_snapshots", wfp)
    dump_csv("wifi_neighbors_snapshots", wfn)
    dump_csv("wlan_events", wlev)
    dump_csv("power_samples", pwr)

    summary = {
        "generated_at": ist_iso(now_ist()),
        "window_hours": hours,
        "counts": {
            "wireless_samples": len(wlan),
            "ping_samples": len(ping),
            "throughput_samples": len(tp),
            "roaming_events": len(roam),
            "alerts": len(alerts),
            "analytics_snapshots": len(analytics),
            "reachability_samples": len(reach),
            "wifi_profiles_snapshots": len(wfp),
            "wifi_neighbors_snapshots": len(wfn),
            "wlan_events": len(wlev),
            "power_samples": len(pwr),
        },
        "roaming_events": roam,
        "alerts_tail": alerts[-200:],
        "analytics_tail": analytics[-200:],
    }
    jp = out_dir / f"summary_{stamp}.json"
    jp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    paths["summary_json"] = jp
    return paths
