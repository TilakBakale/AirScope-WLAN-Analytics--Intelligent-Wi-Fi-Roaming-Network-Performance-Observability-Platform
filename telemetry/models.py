from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from utils.ist_time import ensure_ist, ist_iso, now_ist


def ist_now() -> datetime:
    """Current time in India Standard Time (for telemetry timestamps)."""
    return now_ist()


@dataclass(frozen=True)
class WirelessInterfaceSnapshot:
    """Normalized view of one Wi-Fi interface from ``netsh wlan show interfaces``."""

    collected_at: datetime
    interface_name: str | None
    description: str | None
    state: str | None
    ssid: str | None
    bssid: str | None
    radio_type: str | None
    authentication: str | None
    cipher: str | None
    channel: int | None
    receive_rate_mbps: float | None
    transmit_rate_mbps: float | None
    signal_percent: float | None
    rssi_dbm: float | None
    raw: dict[str, str] = field(default_factory=dict)

    def to_db_row(self) -> dict[str, Any]:
        return {
            "ts": ist_iso(ensure_ist(self.collected_at)),
            "interface_name": self.interface_name,
            "description": self.description,
            "state": self.state,
            "ssid": self.ssid,
            "bssid": self.bssid,
            "radio_type": self.radio_type,
            "authentication": self.authentication,
            "cipher": self.cipher,
            "channel": self.channel,
            "receive_rate_mbps": self.receive_rate_mbps,
            "transmit_rate_mbps": self.transmit_rate_mbps,
            "signal_percent": self.signal_percent,
            "rssi_dbm": self.rssi_dbm,
        }
