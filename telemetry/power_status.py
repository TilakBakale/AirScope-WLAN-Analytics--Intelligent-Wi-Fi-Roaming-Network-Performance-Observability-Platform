from __future__ import annotations

import asyncio
import json
import re
from typing import Any

_POWER_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
$ps = [System.Windows.Forms.SystemInformation]::PowerStatus
$line = (powercfg /getactivescheme 2>$null | Out-String).Trim()
$guid = ''
if ($line -match 'GUID:\s*([a-fA-F0-9-]+)') { $guid = $Matches[1] }
$bat = Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
$batPct = $null; $bst = $null
if ($bat) {
  $batPct = $bat.EstimatedChargeRemaining
  $bst = $bat.BatteryStatus
}
@{
  scheme_line = $line
  scheme_guid = $guid
  power_line_status = $ps.PowerLineStatus.ToString()
  battery_life_percent = if ($ps.BatteryLifePercent -lt 0) { $null } else { $ps.BatteryLifePercent }
  win32_battery_percent = $batPct
  win32_battery_status = $bst
} | ConvertTo-Json -Compress
"""


async def collect_power_status(timeout_sec: float = 15.0) -> dict[str, Any]:
    """Active power scheme line/GUID, AC vs battery, and battery % when available."""
    proc = await asyncio.create_subprocess_exec(
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        _POWER_SCRIPT,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        proc.kill()
        return {"success": False, "error_detail": "timeout", "raw_json": "{}"}
    text = (out_b or b"").decode("utf-8", errors="replace").strip()
    if not text:
        return {
            "success": False,
            "error_detail": (err_b or b"").decode("utf-8", errors="replace")[:2000] or "empty",
            "raw_json": "{}",
        }
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {"success": False, "error_detail": "json_parse", "raw_json": text[:8000]}
    if not isinstance(data, dict):
        return {"success": False, "error_detail": "bad_shape", "raw_json": text[:8000]}

    guid = str(data.get("scheme_guid") or "")
    line = str(data.get("scheme_line") or "")
    pls = str(data.get("power_line_status") or "")
    blp = data.get("battery_life_percent")
    wbp = data.get("win32_battery_percent")
    wbs = data.get("win32_battery_status")

    ac_online: int | None = None
    if pls.lower() == "online":
        ac_online = 1
    elif pls.lower() == "offline":
        ac_online = 0
    elif pls.lower() == "unknown":
        ac_online = None

    bat_pct: float | None = None
    for candidate in (blp, wbp):
        if candidate is None:
            continue
        try:
            bat_pct = float(candidate)
            break
        except (TypeError, ValueError):
            continue

    friendly = line
    m = re.search(r"\(([^)]+)\)\s*$", line)
    if m:
        friendly = m.group(1).strip()

    return {
        "success": True,
        "scheme_guid": guid or None,
        "scheme_name": friendly[:500] if friendly else None,
        "power_line_status": pls or None,
        "ac_online": ac_online,
        "battery_percent": bat_pct,
        "battery_status_code": int(wbs) if wbs is not None and str(wbs).isdigit() else None,
        "raw_json": json.dumps(data)[:16000],
        "error_detail": None,
    }
