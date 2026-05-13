from __future__ import annotations

import asyncio
import json
from typing import Any

from utils.logging_setup import get_logger

log = get_logger(__name__)


def _build_event_script(log_name: str, max_events: int) -> str:
    ln = log_name.replace("'", "''")
    return rf"""
$ErrorActionPreference = 'SilentlyContinue'
$log = '{ln}'
try {{
  $ev = @(Get-WinEvent -LogName $log -MaxEvents {int(max_events)} -ErrorAction Stop)
}} catch {{
  @{{ error = $_.Exception.Message; events = @() }} | ConvertTo-Json -Compress
  exit 0
}}
$list = foreach ($e in $ev) {{
  $m = $e.Message
  if ($null -eq $m) {{ $m = '' }}
  if ($m.Length -gt 3500) {{ $m = $m.Substring(0, 3500) }}
  $m = $m -replace '[\r\n]+', ' '
  $utcKind = [DateTimeKind]::Utc
  $utcDt = [DateTime]::SpecifyKind($e.TimeCreated.ToUniversalTime(), $utcKind)
  $tzi = [System.TimeZoneInfo]::FindSystemTimeZoneById('India Standard Time')
  $istDt = [System.TimeZoneInfo]::ConvertTimeFromUtc($utcDt, $tzi)
  $timeCreatedIst = $istDt.ToString('o')
  @{{ record_id = $e.RecordId; time_created = $timeCreatedIst; provider = $e.ProviderName; id = $e.Id; level = $e.LevelDisplayName; message = $m }}
}}
@{{ error = $null; events = @($list) }} | ConvertTo-Json -Depth 6 -Compress
"""


async def fetch_wlan_autoconfig_events(
    log_name: str = "Microsoft-Windows-WLAN-AutoConfig/Operational",
    max_events: int = 120,
    timeout_sec: float = 30.0,
) -> tuple[list[dict[str, Any]], str | None]:
    """Returns (events, parse_error). Each event: record_id, time_created, provider, id, level, message."""
    script = _build_event_script(log_name, max(1, min(max_events, 500)))
    proc = await asyncio.create_subprocess_exec(
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        script,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        proc.kill()
        return [], "timeout"
    text = (out_b or b"").decode("utf-8", errors="replace").strip()
    if not text:
        return [], "empty_output"
    try:
        root = json.loads(text)
    except json.JSONDecodeError as exc:
        return [], f"json_error:{exc}"

    if isinstance(root, list):
        root = root[0] if root else {}
    if not isinstance(root, dict):
        return [], "bad_shape"

    err = root.get("error")
    events = root.get("events")
    if err and not events:
        return [], str(err)

    if events is None:
        return [], None
    if isinstance(events, dict):
        events = [events]
    if not isinstance(events, list):
        return [], None

    out: list[dict[str, Any]] = []
    for e in events:
        if not isinstance(e, dict):
            continue
        try:
            rid = int(e.get("record_id"))
        except (TypeError, ValueError):
            continue
        eid = e.get("id")
        try:
            eid_i = int(eid) if eid is not None else None
        except (TypeError, ValueError):
            eid_i = None
        out.append(
            {
                "record_id": rid,
                "time_created": str(e.get("time_created") or ""),
                "provider": str(e.get("provider") or ""),
                "event_id": eid_i,
                "level": str(e.get("level") or ""),
                "message": str(e.get("message") or "")[:4000],
            }
        )
    return out, None
