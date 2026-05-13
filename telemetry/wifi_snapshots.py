from __future__ import annotations

import asyncio
import re
from typing import Any


async def _run_netsh(args: list[str], timeout: float = 60.0) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        "netsh",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return -1, "", "timeout"
    out = (out_b or b"").decode("utf-8", errors="replace")
    err = (err_b or b"").decode("utf-8", errors="replace")
    return proc.returncode or 0, out, err


def _parse_profile_names(show_profiles_output: str) -> list[str]:
    """Parse `netsh wlan show profiles` English output (All User Profile lines)."""
    names: list[str] = []
    for line in show_profiles_output.splitlines():
        m = re.search(r"All User Profile\s*:\s*(.+)$", line, flags=re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if val and val not in ("<None>", "None"):
                names.append(val)
    seen: set[str] = set()
    uniq: list[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            uniq.append(n)
    return uniq


async def collect_wifi_profiles_snapshot() -> dict[str, Any]:
    code, out, err = await _run_netsh(["wlan", "show", "profiles"], timeout=30.0)
    profiles = _parse_profile_names(out) if code == 0 else []
    return {
        "success": code == 0,
        "profile_count": len(profiles),
        "profile_names": profiles[:200],
        "raw_text": out[:120_000] if out else "",
        "error_detail": err.strip()[:4000] if err else (None if code == 0 else f"netsh exit {code}"),
    }


async def collect_wifi_networks_bssid() -> dict[str, Any]:
    """May fail without permissions or when radio is busy; still useful when it works."""
    code, out, err = await _run_netsh(["wlan", "show", "networks", "mode=bssid"], timeout=90.0)
    return {
        "success": code == 0 and bool(out.strip()),
        "raw_text": out[:500_000] if out else "",
        "error_detail": (err or "").strip()[:4000] or (None if code == 0 else f"netsh exit {code}"),
    }
