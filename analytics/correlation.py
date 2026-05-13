from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable

from telemetry.models import WirelessInterfaceSnapshot
from utils.ist_time import ensure_ist, now_ist

from .metrics import PingSample, compute_ping_stats


def _ist(dt: datetime) -> datetime:
    return ensure_ist(dt)


def summarize_recent_correlation(
    wlan: Iterable[WirelessInterfaceSnapshot],
    pings: Iterable[PingSample],
    window: timedelta = timedelta(minutes=5),
) -> dict[str, Any]:
    """
    Lightweight correlation summary for reporting: compares average signal/PHY rates
    with ping stability over the same rolling window.
    """
    now = now_ist()
    start = now - window
    wl = [s for s in wlan if _ist(s.collected_at) >= start]
    ping_list = list(pings)

    sig = [s.rssi_dbm for s in wl if s.rssi_dbm is not None]
    pct = [s.signal_percent for s in wl if s.signal_percent is not None]
    rxr = [s.receive_rate_mbps for s in wl if s.receive_rate_mbps is not None]

    ping_stats = compute_ping_stats(ping_list, window)

    return {
        "window_minutes": window.total_seconds() / 60.0,
        "wlan_samples": len(wl),
        "avg_rssi_dbm": (sum(sig) / len(sig)) if sig else None,
        "avg_signal_percent": (sum(pct) / len(pct)) if pct else None,
        "avg_receive_rate_mbps": (sum(rxr) / len(rxr)) if rxr else None,
        "ping": ping_stats,
    }
