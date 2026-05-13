from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable

from .models import WirelessInterfaceSnapshot, ist_now


def _clean_key(key: str) -> str:
    return key.strip().lower()


def _clean_val(val: str) -> str:
    return val.strip()


def _split_blocks(text: str) -> list[str]:
    """netsh may print multiple interfaces separated by blank lines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if not line.strip():
            if cur:
                blocks.append(cur)
                cur = []
            continue
        cur.append(line)
    if cur:
        blocks.append(cur)
    return ["\n".join(b) for b in blocks]


def _parse_kv_block(block: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in block.splitlines():
        if ":" not in raw:
            continue
        k, v = raw.split(":", 1)
        data[_clean_key(k)] = _clean_val(v)
    return data


def _to_float(s: str | None) -> float | None:
    if s is None:
        return None
    m = re.search(r"[-+]?\d*\.?\d+", s.replace(",", "."))
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _to_int(s: str | None) -> int | None:
    f = _to_float(s)
    if f is None:
        return None
    return int(round(f))


def _parse_signal(raw: str | None) -> tuple[float | None, float | None]:
    """Return (percent 0-100, rssi_dbm) if detectable."""
    if not raw:
        return None, None
    text = raw.lower()
    pct = None
    dbm = None
    m_dbm = re.search(r"(-?\d+)\s*dbm", text)
    if m_dbm:
        dbm = float(m_dbm.group(1))
    m_pct = re.search(r"(\d+)\s*%", text)
    if m_pct:
        pct = float(m_pct.group(1))
    elif re.fullmatch(r"\d+", raw.strip()):
        pct = float(raw.strip())
    return pct, dbm


def parse_netsh_wlan_interfaces(output: str, collected_at: datetime | None = None) -> list[WirelessInterfaceSnapshot]:
    """
    Parse English ``netsh wlan show interfaces`` output into structured snapshots.
    Locale-specific labels are not supported; set OS display language to English for reliability.
    """
    ts = collected_at or ist_now()
    text = output.strip()
    if not text:
        return []

    snapshots: list[WirelessInterfaceSnapshot] = []
    # netsh often starts with a preamble line; blocks are per interface
    for block in _split_blocks(text):
        kv = _parse_kv_block(block)
        if not kv:
            continue
        name = kv.get("name")
        if not name and "ssid" not in kv and "state" not in kv:
            continue

        sig_raw = kv.get("signal")
        sig_pct, rssi = _parse_signal(sig_raw)
        # Windows 11+ often exposes dBm on its own line: "Rssi : -77" (see netsh output).
        for rssi_key in ("rssi", "signal dBm", "signal dbm"):
            if rssi_key in kv:
                v = _to_float(kv.get(rssi_key))
                if v is not None:
                    rssi = v
                    break

        # "BSSID" vs "AP BSSID" (Windows 11+ uses AP BSSID for the associated access point).
        bssid_raw = (
            kv.get("bssid")
            or kv.get("ap bssid")
            or kv.get("ap mac address")
            or kv.get("connected bssid")
        )

        snap = WirelessInterfaceSnapshot(
            collected_at=ts,
            interface_name=kv.get("name"),
            description=kv.get("description"),
            state=kv.get("state"),
            ssid=kv.get("ssid") or None,
            bssid=_normalize_mac(bssid_raw),
            radio_type=kv.get("radio type") or kv.get("radiotype"),
            authentication=kv.get("authentication"),
            cipher=kv.get("cipher"),
            channel=_to_int(kv.get("channel")),
            receive_rate_mbps=_to_float(kv.get("receive rate (mbps)") or kv.get("receive rate")),
            transmit_rate_mbps=_to_float(kv.get("transmit rate (mbps)") or kv.get("transmit rate")),
            signal_percent=sig_pct,
            rssi_dbm=rssi,
            raw=kv,
        )
        snapshots.append(snap)
    return snapshots


def _normalize_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    m = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(m) != 12:
        return mac.upper()
    parts = [m[i : i + 2].upper() for i in range(0, 12, 2)]
    return ":".join(parts)


def pick_primary_interface(snaps: Iterable[WirelessInterfaceSnapshot]) -> WirelessInterfaceSnapshot | None:
    """Prefer an associated interface (SSID + BSSID), then connected+SSID, else first."""
    snaps = list(snaps)
    if not snaps:
        return None
    for s in snaps:
        if s.ssid and s.bssid:
            return s
    for s in snaps:
        st = (s.state or "").lower()
        if "connected" in st and s.ssid:
            return s
    for s in snaps:
        st = (s.state or "").lower()
        if "connected" in st:
            return s
    return snaps[0]
