from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from telemetry.models import WirelessInterfaceSnapshot
from utils.ist_time import ensure_ist


def _ist(dt: datetime) -> datetime:
    return ensure_ist(dt)


@dataclass
class AlertConfig:
    rssi_weak_dbm: float = -70.0
    rssi_critical_dbm: float = -75.0
    latency_spike_ms: float = 150.0
    packet_loss_percent_spike: float = 5.0
    throughput_collapse_ratio: float = 0.35
    sticky_client_minutes: float = 5.0
    sticky_rssi_dbm: float = -75.0


class AlertEvaluator:
    """Emits structured alert dicts based on thresholds and simple time-series heuristics."""

    def __init__(self, cfg: AlertConfig) -> None:
        self.cfg = cfg
        self._last_alert_ts: dict[str, datetime] = {}
        self._sticky_since: datetime | None = None
        self._sticky_alerted: bool = False
        self._last_bssid: str | None = None
        self._baseline_rx: float | None = None

    def _emit_signal_alert(self, now: datetime, kind: str, alert: dict[str, Any], alerts: list[dict[str, Any]]) -> None:
        if not self._cooldown_ok(kind, now, seconds=90.0):
            return
        alerts.append(alert)

    def _emit_throttled(self, now: datetime, kind: str, alert: dict[str, Any], alerts: list[dict[str, Any]], seconds: float) -> None:
        if not self._cooldown_ok(kind, now, seconds=seconds):
            return
        alerts.append(alert)

    def _cooldown_ok(self, kind: str, now: datetime, seconds: float) -> bool:
        last = self._last_alert_ts.get(kind)
        if last and (now - last).total_seconds() < seconds:
            return False
        self._last_alert_ts[kind] = now
        return True

    def on_wireless(self, snap: WirelessInterfaceSnapshot) -> list[dict[str, Any]]:
        now = _ist(snap.collected_at)
        alerts: list[dict[str, Any]] = []

        rssi = snap.rssi_dbm
        if rssi is None and snap.signal_percent is not None:
            # Rough mapping when only percent is available (very approximate)
            rssi = -100.0 + float(snap.signal_percent)

        if rssi is not None and rssi <= self.cfg.rssi_critical_dbm:
            self._emit_signal_alert(
                now,
                "signal_critical",
                {
                    "ts": now,
                    "severity": "high",
                    "kind": "signal_critical",
                    "message": f"Signal critically low (estimated RSSI {rssi:.1f} dBm)",
                    "context": {"rssi_dbm": rssi, "bssid": snap.bssid, "ssid": snap.ssid},
                },
                alerts,
            )
        elif rssi is not None and rssi <= self.cfg.rssi_weak_dbm:
            self._emit_signal_alert(
                now,
                "signal_weak",
                {
                    "ts": now,
                    "severity": "medium",
                    "kind": "signal_weak",
                    "message": f"Weak signal (estimated RSSI {rssi:.1f} dBm)",
                    "context": {"rssi_dbm": rssi, "bssid": snap.bssid, "ssid": snap.ssid},
                },
                alerts,
            )

        # Sticky client heuristic: weak signal sustained while BSSID unchanged
        bssid = snap.bssid
        if bssid != self._last_bssid:
            self._sticky_since = None
            self._sticky_alerted = False
            self._last_bssid = bssid

        weak = rssi is not None and rssi <= self.cfg.sticky_rssi_dbm
        if weak and bssid:
            if self._sticky_since is None:
                self._sticky_since = now
            elif (now - self._sticky_since) >= timedelta(minutes=self.cfg.sticky_client_minutes) and not self._sticky_alerted:
                self._sticky_alerted = True
                alerts.append(
                    {
                        "ts": now,
                        "severity": "medium",
                        "kind": "sticky_client",
                        "message": "Client remains on current AP with prolonged weak signal",
                        "context": {
                            "since": self._sticky_since.isoformat(),
                            "bssid": bssid,
                            "ssid": snap.ssid,
                            "rssi_dbm": rssi,
                        },
                    }
                )
        else:
            self._sticky_since = None
            self._sticky_alerted = False

        return alerts

    def on_ping_stats(self, stats: dict[str, Any], ts: datetime) -> list[dict[str, Any]]:
        now = _ist(ts)
        alerts: list[dict[str, Any]] = []
        avg = stats.get("avg_rtt_ms")
        loss = stats.get("loss_percent")
        jitter = stats.get("jitter_ms")

        if isinstance(avg, (int, float)) and avg >= self.cfg.latency_spike_ms:
            self._emit_throttled(
                now,
                "latency_spike",
                {
                    "ts": now,
                    "severity": "medium",
                    "kind": "latency_spike",
                    "message": f"Elevated RTT ({avg:.1f} ms) in recent window",
                    "context": {"avg_rtt_ms": avg, "jitter_ms": jitter},
                },
                alerts,
                seconds=120.0,
            )
        if isinstance(loss, (int, float)) and loss >= self.cfg.packet_loss_percent_spike:
            self._emit_throttled(
                now,
                "packet_loss",
                {
                    "ts": now,
                    "severity": "high",
                    "kind": "packet_loss",
                    "message": f"Packet loss spike ({loss:.1f}%)",
                    "context": {"loss_percent": loss},
                },
                alerts,
                seconds=120.0,
            )
        if isinstance(jitter, (int, float)) and jitter >= 35:
            self._emit_throttled(
                now,
                "jitter",
                {
                    "ts": now,
                    "severity": "low",
                    "kind": "jitter",
                    "message": f"High jitter ({jitter:.1f} ms stddev of RTT)",
                    "context": {"jitter_ms": jitter},
                },
                alerts,
                seconds=120.0,
            )
        return alerts

    def on_throughput_collapse(self, current_rx_bps: float, ts: datetime) -> list[dict[str, Any]]:
        now = _ist(ts)
        alerts: list[dict[str, Any]] = []
        if self._baseline_rx is None:
            self._baseline_rx = current_rx_bps
            return alerts
        base = max(self._baseline_rx, 1.0)
        ratio = current_rx_bps / base
        # slowly adapt baseline upward
        if current_rx_bps > self._baseline_rx * 1.05:
            self._baseline_rx = 0.9 * self._baseline_rx + 0.1 * current_rx_bps
        if ratio <= self.cfg.throughput_collapse_ratio and current_rx_bps < self._baseline_rx * 0.5:
            self._emit_throttled(
                now,
                "throughput_collapse",
                {
                    "ts": now,
                    "severity": "medium",
                    "kind": "throughput_collapse",
                    "message": "Receive throughput collapsed relative to recent baseline",
                    "context": {"rx_bps": current_rx_bps, "baseline_rx_bps": self._baseline_rx, "ratio": ratio},
                },
                alerts,
                seconds=180.0,
            )
        return alerts
