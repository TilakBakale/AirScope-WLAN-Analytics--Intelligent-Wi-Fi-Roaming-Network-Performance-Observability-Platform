from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

import psutil

from utils.ist_time import now_ist


@dataclass
class ThroughputReading:
    ts: datetime
    iface: str | None
    tx_bps: float
    rx_bps: float
    tx_bytes_total: int
    rx_bytes_total: int


class ThroughputSampler:
    """Computes interface byte rates from ``psutil`` counter deltas."""

    def __init__(self, interface_name_substring: str | None = None) -> None:
        self._iface_filter = interface_name_substring
        self._last_ts: float | None = None
        self._last_tx: int | None = None
        self._last_rx: int | None = None
        self._iface: str | None = None

    def _pick_counters(self) -> tuple[str | None, int, int]:
        io = psutil.net_io_counters(pernic=True)
        if not io:
            return None, 0, 0
        if self._iface_filter:
            for name, c in io.items():
                if self._iface_filter.lower() in name.lower():
                    return name, int(c.bytes_sent), int(c.bytes_recv)
        # Prefer non-loopback with traffic
        best = None
        best_score = -1
        for name, c in io.items():
            if "loopback" in name.lower():
                continue
            score = int(c.bytes_sent + c.bytes_recv)
            if score > best_score:
                best = name
                best_score = score
        if best is None:
            n, c = next(iter(io.items()))
            return n, int(c.bytes_sent), int(c.bytes_recv)
        c = io[best]
        return best, int(c.bytes_sent), int(c.bytes_recv)

    def sample(self) -> ThroughputReading | None:
        now = time.monotonic()
        iface, tx, rx = self._pick_counters()
        if self._last_ts is None:
            self._last_ts = now
            self._last_tx = tx
            self._last_rx = rx
            self._iface = iface
            return ThroughputReading(ts=now_ist(), iface=iface, tx_bps=0.0, rx_bps=0.0, tx_bytes_total=tx, rx_bytes_total=rx)

        dt = now - self._last_ts
        if dt <= 0:
            return None
        dtx = tx - (self._last_tx or 0)
        drx = rx - (self._last_rx or 0)
        self._last_ts = now
        self._last_tx = tx
        self._last_rx = rx
        self._iface = iface

        tx_bps = max(0.0, float(dtx) / dt)
        rx_bps = max(0.0, float(drx) / dt)
        return ThroughputReading(ts=now_ist(), iface=iface, tx_bps=tx_bps, rx_bps=rx_bps, tx_bytes_total=tx, rx_bytes_total=rx)
