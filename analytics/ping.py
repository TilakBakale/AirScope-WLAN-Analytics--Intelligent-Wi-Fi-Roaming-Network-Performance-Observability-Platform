from __future__ import annotations

import asyncio
import re
from typing import Optional


async def ping_once_async(host: str, timeout_s: float = 3.0) -> tuple[bool, Optional[float]]:
    """
    One ICMP probe using the Windows ping executable (no raw sockets).
    Returns (success, rtt_ms_or_none).
    """
    # -n 1 single echo; -w timeout in ms
    timeout_ms = max(500, int(timeout_s * 1000))
    cmd = f'ping -n 1 -w {timeout_ms} {host}'
    proc = await asyncio.create_subprocess_shell(
        cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_s + 1.0)
    except asyncio.TimeoutError:
        proc.kill()
        return False, None
    text = (out_b or b"").decode("utf-8", errors="replace")
    ok = proc.returncode == 0 and ("TTL=" in text or "ttl=" in text)
    rtt = parse_windows_ping_rtt(text) if ok else None
    return ok, rtt


def parse_windows_ping_rtt(ping_output: str) -> Optional[float]:
    """
    Extract RTT in milliseconds from English Windows ping output.
    Typical line: ``Reply from 8.8.8.8: bytes=32 time=12ms TTL=117``
    """
    m = re.search(r"time[=<](\d+)\s*ms", ping_output, flags=re.IGNORECASE)
    if m:
        return float(m.group(1))
    m2 = re.search(r"time[=<](\d+(?:\.\d+)?)\s*ms", ping_output, flags=re.IGNORECASE)
    if m2:
        return float(m2.group(1))
    return None
