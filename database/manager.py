from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Sequence

from utils.ist_time import ist_iso, ist_minus, now_ist
from utils.logging_setup import get_logger

log = get_logger(__name__)


def _ist_iso(dt: datetime | None = None) -> str:
    return ist_iso(dt or now_ist())


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

CREATE TABLE IF NOT EXISTS wireless_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    interface_name TEXT,
    description TEXT,
    state TEXT,
    ssid TEXT,
    bssid TEXT,
    radio_type TEXT,
    authentication TEXT,
    cipher TEXT,
    channel INTEGER,
    receive_rate_mbps REAL,
    transmit_rate_mbps REAL,
    signal_percent REAL,
    rssi_dbm REAL
);

CREATE INDEX IF NOT EXISTS idx_wireless_ts ON wireless_samples(ts);

CREATE TABLE IF NOT EXISTS ping_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    target TEXT NOT NULL,
    success INTEGER NOT NULL,
    rtt_ms REAL
);

CREATE INDEX IF NOT EXISTS idx_ping_ts ON ping_samples(ts);

CREATE TABLE IF NOT EXISTS throughput_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    iface TEXT,
    tx_bps REAL NOT NULL,
    rx_bps REAL NOT NULL,
    tx_bytes_total INTEGER,
    rx_bytes_total INTEGER
);

CREATE INDEX IF NOT EXISTS idx_tp_ts ON throughput_samples(ts);

CREATE TABLE IF NOT EXISTS roaming_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    ssid TEXT,
    prev_bssid TEXT,
    new_bssid TEXT,
    rssi_before REAL,
    rssi_after REAL,
    signal_pct_before REAL,
    signal_pct_after REAL,
    handoff_ms REAL,
    ping_pong INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_roam_ts ON roaming_events(ts);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    severity TEXT NOT NULL,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    context_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(ts);

CREATE TABLE IF NOT EXISTS analytics_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    window_seconds REAL NOT NULL,
    avg_rtt_ms REAL,
    jitter_ms REAL,
    loss_percent REAL,
    avg_tx_bps REAL,
    avg_rx_bps REAL,
    roaming_count INTEGER,
    ping_pong INTEGER,
    sticky_client INTEGER,
    extras_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_analytics_ts ON analytics_snapshots(ts);

CREATE TABLE IF NOT EXISTS reachability_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    target TEXT NOT NULL,
    success INTEGER NOT NULL,
    latency_ms REAL,
    error_detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_reach_ts ON reachability_samples(ts);

CREATE TABLE IF NOT EXISTS wifi_profiles_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    success INTEGER NOT NULL,
    profile_count INTEGER,
    profiles_json TEXT,
    error_detail TEXT,
    raw_text TEXT
);
CREATE INDEX IF NOT EXISTS idx_wfp_ts ON wifi_profiles_snapshots(ts);

CREATE TABLE IF NOT EXISTS wifi_neighbors_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    success INTEGER NOT NULL,
    error_detail TEXT,
    raw_text TEXT
);
CREATE INDEX IF NOT EXISTS idx_wfn_ts ON wifi_neighbors_snapshots(ts);

CREATE TABLE IF NOT EXISTS wlan_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ingested TEXT NOT NULL,
    log_name TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    time_created TEXT,
    provider TEXT,
    event_id INTEGER,
    level TEXT,
    message TEXT,
    UNIQUE(log_name, record_id)
);
CREATE INDEX IF NOT EXISTS idx_wlan_ev_time ON wlan_events(time_created);

CREATE TABLE IF NOT EXISTS power_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    success INTEGER NOT NULL,
    scheme_guid TEXT,
    scheme_name TEXT,
    power_line_status TEXT,
    ac_online INTEGER,
    battery_percent REAL,
    battery_status_code INTEGER,
    raw_json TEXT,
    error_detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_power_ts ON power_samples(ts);
"""


class Database:
    """Thread-safe SQLite access for the monitoring pipeline and dashboard."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(SCHEMA)

    def insert_wireless_sample(self, row: dict[str, Any]) -> None:
        cols = [
            "ts",
            "interface_name",
            "description",
            "state",
            "ssid",
            "bssid",
            "radio_type",
            "authentication",
            "cipher",
            "channel",
            "receive_rate_mbps",
            "transmit_rate_mbps",
            "signal_percent",
            "rssi_dbm",
        ]
        payload = [row.get(c) for c in cols]
        sql = f"INSERT INTO wireless_samples ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})"
        with self._lock, self._connect() as conn:
            conn.execute(sql, payload)

    def insert_ping_sample(self, ts: datetime, target: str, success: bool, rtt_ms: float | None) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO ping_samples (ts, target, success, rtt_ms) VALUES (?, ?, ?, ?)",
                (_ist_iso(ts), target, 1 if success else 0, rtt_ms),
            )

    def insert_throughput_sample(
        self,
        ts: datetime,
        iface: str | None,
        tx_bps: float,
        rx_bps: float,
        tx_bytes_total: int | None,
        rx_bytes_total: int | None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO throughput_samples (ts, iface, tx_bps, rx_bps, tx_bytes_total, rx_bytes_total) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (_ist_iso(ts), iface, tx_bps, rx_bps, tx_bytes_total, rx_bytes_total),
            )

    def insert_roaming_event(self, row: dict[str, Any]) -> int:
        cols = [
            "ts",
            "ssid",
            "prev_bssid",
            "new_bssid",
            "rssi_before",
            "rssi_after",
            "signal_pct_before",
            "signal_pct_after",
            "handoff_ms",
            "ping_pong",
            "notes",
        ]
        payload = [row.get(c) for c in cols]
        sql = f"INSERT INTO roaming_events ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})"
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, payload)
            return int(cur.lastrowid)

    def insert_alert(self, ts: datetime, severity: str, kind: str, message: str, context: dict[str, Any] | None = None) -> None:
        ctx = json.dumps(context) if context else None
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO alerts (ts, severity, kind, message, context_json) VALUES (?, ?, ?, ?, ?)",
                (_ist_iso(ts), severity, kind, message, ctx),
            )

    def insert_analytics_snapshot(self, row: dict[str, Any]) -> None:
        cols = ["ts", "window_seconds", "avg_rtt_ms", "jitter_ms", "loss_percent", "avg_tx_bps", "avg_rx_bps", "roaming_count", "ping_pong", "sticky_client", "extras_json"]
        payload = [row.get(c) for c in cols]
        sql = f"INSERT INTO analytics_snapshots ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})"
        with self._lock, self._connect() as conn:
            conn.execute(sql, payload)

    def query_sql(self, sql: str, params: Sequence[Any] | None = None) -> list[sqlite3.Row]:
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, tuple(params or ()))
            return list(cur.fetchall())

    def fetch_recent_wireless(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql(
            "SELECT * FROM wireless_samples WHERE ts >= ? ORDER BY ts ASC",
            (since,),
        )
        return [dict(r) for r in rows]

    def fetch_recent_ping(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM ping_samples WHERE ts >= ? ORDER BY ts ASC", (since,))
        return [dict(r) for r in rows]

    def fetch_recent_throughput(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM throughput_samples WHERE ts >= ? ORDER BY ts ASC", (since,))
        return [dict(r) for r in rows]

    def fetch_roaming_events(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM roaming_events WHERE ts >= ? ORDER BY ts ASC", (since,))
        return [dict(r) for r in rows]

    def fetch_alerts(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM alerts WHERE ts >= ? ORDER BY ts DESC LIMIT 500", (since,))
        return [dict(r) for r in rows]

    def latest_wireless(self) -> dict[str, Any] | None:
        rows = self.query_sql("SELECT * FROM wireless_samples ORDER BY ts DESC LIMIT 1")
        return dict(rows[0]) if rows else None

    def roaming_stats(self, minutes: int = 60) -> dict[str, Any]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT COUNT(*) AS c, SUM(ping_pong) AS pp FROM roaming_events WHERE ts >= ?", (since,))
        r = dict(rows[0]) if rows else {"c": 0, "pp": 0}
        return {"roams": int(r.get("c") or 0), "ping_pong_events": int(r.get("pp") or 0)}

    def insert_reachability_sample(
        self, ts: datetime, kind: str, target: str, success: bool, latency_ms: float | None, error_detail: str | None
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO reachability_samples (ts, kind, target, success, latency_ms, error_detail) VALUES (?, ?, ?, ?, ?, ?)",
                (_ist_iso(ts), kind, target, 1 if success else 0, latency_ms, error_detail),
            )

    def insert_wifi_profiles_snapshot(self, row: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO wifi_profiles_snapshots (ts, success, profile_count, profiles_json, error_detail, raw_text) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    row["ts"],
                    int(row.get("success", 0)),
                    row.get("profile_count"),
                    row.get("profiles_json"),
                    row.get("error_detail"),
                    row.get("raw_text"),
                ),
            )

    def insert_wifi_neighbors_snapshot(self, row: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO wifi_neighbors_snapshots (ts, success, error_detail, raw_text) VALUES (?, ?, ?, ?)",
                (row["ts"], int(row.get("success", 0)), row.get("error_detail"), row.get("raw_text")),
            )

    def insert_wlan_event(
        self,
        ingested_ts: datetime,
        log_name: str,
        record_id: int,
        time_created: str | None,
        provider: str | None,
        event_id: int | None,
        level: str | None,
        message: str | None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO wlan_events (ts_ingested, log_name, record_id, time_created, provider, event_id, level, message) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (_ist_iso(ingested_ts), log_name, record_id, time_created, provider, event_id, level, message),
            )

    def insert_power_sample(self, row: dict[str, Any]) -> None:
        cols = [
            "ts",
            "success",
            "scheme_guid",
            "scheme_name",
            "power_line_status",
            "ac_online",
            "battery_percent",
            "battery_status_code",
            "raw_json",
            "error_detail",
        ]
        payload = [row.get(c) for c in cols]
        sql = f"INSERT INTO power_samples ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})"
        with self._lock, self._connect() as conn:
            conn.execute(sql, payload)

    def fetch_recent_reachability(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM reachability_samples WHERE ts >= ? ORDER BY ts ASC", (since,))
        return [dict(r) for r in rows]

    def fetch_recent_power(self, minutes: int = 120) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql("SELECT * FROM power_samples WHERE ts >= ? ORDER BY ts ASC", (since,))
        return [dict(r) for r in rows]

    def fetch_recent_wlan_events(self, minutes: int = 120, limit: int = 40) -> list[dict[str, Any]]:
        since = _ist_iso(ist_minus(minutes=minutes))
        rows = self.query_sql(
            "SELECT * FROM wlan_events WHERE ts_ingested >= ? "
            "ORDER BY COALESCE(time_created, ts_ingested) DESC LIMIT ?",
            (since, int(limit)),
        )
        return [dict(r) for r in rows]

    def latest_wifi_snapshots(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        p = self.query_sql("SELECT * FROM wifi_profiles_snapshots ORDER BY ts DESC LIMIT 1")
        n = self.query_sql("SELECT * FROM wifi_neighbors_snapshots ORDER BY ts DESC LIMIT 1")
        return (dict(p[0]) if p else None, dict(n[0]) if n else None)

    def latest_power_sample(self) -> dict[str, Any] | None:
        rows = self.query_sql("SELECT * FROM power_samples ORDER BY ts DESC LIMIT 1")
        return dict(rows[0]) if rows else None
