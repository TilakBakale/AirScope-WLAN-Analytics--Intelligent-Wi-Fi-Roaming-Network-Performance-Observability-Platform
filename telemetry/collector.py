from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Sequence

from utils.logging_setup import get_logger

from .models import WirelessInterfaceSnapshot, ist_now
from .parser import parse_netsh_wlan_interfaces, pick_primary_interface

log = get_logger(__name__)


class WlanTelemetryCollector:
    """Async subprocess wrapper around ``netsh wlan show interfaces``."""

    def __init__(self, command: str = "netsh wlan show interfaces") -> None:
        self._command = command

    async def collect_once(self) -> list[WirelessInterfaceSnapshot]:
        ts = ist_now()
        proc = await asyncio.create_subprocess_shell(
            self._command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out_b, err_b = await proc.communicate()
        text = (out_b or b"").decode("utf-8", errors="replace")
        if proc.returncode != 0:
            err = (err_b or b"").decode("utf-8", errors="replace")
            log.warning("netsh returned code %s: %s", proc.returncode, err.strip() or text[:500])
        return parse_netsh_wlan_interfaces(text, collected_at=ts)

    async def collect_primary(self) -> WirelessInterfaceSnapshot | None:
        snaps = await self.collect_once()
        return pick_primary_interface(snaps)

    @staticmethod
    def split_command(command: str) -> Sequence[str]:
        """For tests: split a simple command string."""
        return command.split()
