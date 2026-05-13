"""Network helpers (default gateway discovery on Windows)."""

from __future__ import annotations

import asyncio
import re
from typing import Optional


async def get_default_ipv4_gateway() -> Optional[str]:
    """
    Best-effort default IPv4 gateway via PowerShell (no extra Python deps).
    Returns None if unavailable.
    """
    cmd = (
        "powershell -NoProfile -Command "
        "\"(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue "
        "| Sort-Object RouteMetric | Select-Object -First 1 -ExpandProperty NextHop)\""
    )
    try:
        proc = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out_b, _ = await proc.communicate()
        text = (out_b or b"").decode("utf-8", errors="replace").strip()
        if not text:
            return None
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", text):
            return text
        return None
    except Exception:
        return None
