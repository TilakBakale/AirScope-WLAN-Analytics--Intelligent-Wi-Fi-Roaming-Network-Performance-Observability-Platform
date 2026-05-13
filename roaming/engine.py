from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Deque

from telemetry.models import WirelessInterfaceSnapshot
from utils.ist_time import ensure_ist, ist_iso


def _ensure_ist(dt: datetime) -> datetime:
    return ensure_ist(dt)


PingRecord = tuple[datetime, str, bool, float | None]


@dataclass
class RoamingEventRecord:
    ts: datetime
    ssid: str | None
    prev_bssid: str | None
    new_bssid: str | None
    rssi_before: float | None
    rssi_after: float | None
    signal_pct_before: float | None
    signal_pct_after: float | None
    handoff_ms: float | None
    ping_pong: bool
    notes: str | None = None

    def to_db_row(self) -> dict[str, Any]:
        return {
            "ts": ist_iso(_ensure_ist(self.ts)),
            "ssid": self.ssid,
            "prev_bssid": self.prev_bssid,
            "new_bssid": self.new_bssid,
            "rssi_before": self.rssi_before,
            "rssi_after": self.rssi_after,
            "signal_pct_before": self.signal_pct_before,
            "signal_pct_after": self.signal_pct_after,
            "handoff_ms": self.handoff_ms,
            "ping_pong": 1 if self.ping_pong else 0,
            "notes": self.notes,
        }


class RoamingEngine:
    """
    Detects same-SSID BSSID changes as roaming, estimates handoff latency from ping history,
    and flags ping-pong when many transitions occur inside a short window.
    """

    def __init__(
        self,
        ping_pong_window_seconds: float = 45.0,
        ping_pong_min_transitions: int = 3,
        on_roam: Callable[[RoamingEventRecord], None] | None = None,
    ) -> None:
        self._ping_pong_window = timedelta(seconds=ping_pong_window_seconds)
        self._ping_pong_min = ping_pong_min_transitions
        self._on_roam = on_roam

        self._last: WirelessInterfaceSnapshot | None = None
        self._recent_bssids: Deque[tuple[datetime, str | None]] = deque(maxlen=64)
        self._ping_history: Deque[PingRecord] = deque(maxlen=2000)

    def ingest_ping(self, ts: datetime, target: str, success: bool, rtt_ms: float | None) -> None:
        self._ping_history.append((_ensure_ist(ts), target, success, rtt_ms))

    def prune_ping_history(self, older_than: datetime) -> None:
        ot = _ensure_ist(older_than)
        while self._ping_history and self._ping_history[0][0] < ot:
            self._ping_history.popleft()

    def process_snapshot(self, snap: WirelessInterfaceSnapshot) -> RoamingEventRecord | None:
        prev = self._last
        self._last = snap
        ts = _ensure_ist(snap.collected_at)

        if snap.bssid:
            self._recent_bssids.append((ts, snap.bssid))

        if prev is None:
            return None
        same_ssid = (prev.ssid and snap.ssid and prev.ssid == snap.ssid)
        bssid_changed = prev.bssid and snap.bssid and prev.bssid != snap.bssid
        if not (same_ssid and bssid_changed):
            return None

        handoff_ms = self._estimate_handoff_ms(ts)
        ping_pong = self._is_ping_pong(ts)

        ev = RoamingEventRecord(
            ts=ts,
            ssid=snap.ssid,
            prev_bssid=prev.bssid,
            new_bssid=snap.bssid,
            rssi_before=prev.rssi_dbm,
            rssi_after=snap.rssi_dbm,
            signal_pct_before=prev.signal_percent,
            signal_pct_after=snap.signal_percent,
            handoff_ms=handoff_ms,
            ping_pong=ping_pong,
            notes=None,
        )
        if self._on_roam:
            self._on_roam(ev)
        return ev

    def _is_ping_pong(self, ts: datetime) -> bool:
        window_start = ts - self._ping_pong_window
        series = [(t, b) for t, b in self._recent_bssids if t >= window_start and b]
        if len(series) < 2:
            return False
        collapsed: list[tuple[datetime, str]] = []
        for t, b in sorted(series, key=lambda x: x[0]):
            if not collapsed or collapsed[-1][1] != b:
                collapsed.append((t, b))
        switches = sum(1 for i in range(1, len(collapsed)) if collapsed[i][1] != collapsed[i - 1][1])
        return switches >= self._ping_pong_min

    def _estimate_handoff_ms(self, roam_detected_at: datetime) -> float | None:
        """
        Approximate handoff latency as elapsed time from the last successful ICMP before the
        AP transition is observed to the first successful ICMP after that observation.
        """
        t_roam = _ensure_ist(roam_detected_at)

        targets: set[str] = {r[1] for r in self._ping_history}
        best: float | None = None
        for tgt in targets:
            last_ok_before: datetime | None = None
            first_ok_after: datetime | None = None
            for ts, target, ok, _rtt in self._ping_history:
                if target != tgt:
                    continue
                if ts < t_roam and ok:
                    last_ok_before = ts
                if ts >= t_roam and ok and first_ok_after is None:
                    first_ok_after = ts
            if last_ok_before and first_ok_after and first_ok_after >= last_ok_before:
                delta_ms = (first_ok_after - last_ok_before).total_seconds() * 1000.0
                if best is None or delta_ms < best:
                    best = delta_ms
        return best
