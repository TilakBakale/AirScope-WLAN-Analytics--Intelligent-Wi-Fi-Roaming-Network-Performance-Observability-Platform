from __future__ import annotations

import asyncio
import json
from typing import Any

from utils.logging_setup import get_logger

log = get_logger(__name__)


def _ps_escape_single(s: str) -> str:
    return s.replace("'", "''")


def _build_reachability_script(dns_targets: list[str], http_targets: list[str], http_timeout_sec: int) -> str:
    dns_list = ",".join(f"'{_ps_escape_single(x)}'" for x in dns_targets)
    http_list = ",".join(f"'{_ps_escape_single(x)}'" for x in http_targets)
    return rf"""
$ErrorActionPreference = 'Stop'
$out = New-Object System.Collections.Generic.List[object]
foreach ($n in @({dns_list})) {{
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  try {{
    Resolve-DnsName -Name $n -DnsOnly -ErrorAction Stop | Out-Null
    $sw.Stop()
    $out.Add(@{{ kind='dns'; target=$n; success=$true; latency_ms=[math]::Round($sw.Elapsed.TotalMilliseconds,2); error=$null }})
  }} catch {{
    $sw.Stop()
    $out.Add(@{{ kind='dns'; target=$n; success=$false; latency_ms=$null; error=$_.Exception.Message }})
  }}
}}
foreach ($u in @({http_list})) {{
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  try {{
    Invoke-WebRequest -Uri $u -Method Head -TimeoutSec {int(http_timeout_sec)} -UseBasicParsing -ErrorAction Stop | Out-Null
    $sw.Stop()
    $out.Add(@{{ kind='http'; target=$u; success=$true; latency_ms=[math]::Round($sw.Elapsed.TotalMilliseconds,2); error=$null }})
  }} catch {{
    $sw.Stop()
    $out.Add(@{{ kind='http'; target=$u; success=$false; latency_ms=$null; error=$_.Exception.Message }})
  }}
}}
$out | ConvertTo-Json -Depth 5 -Compress
"""


async def run_reachability_checks(
    dns_targets: list[str],
    http_targets: list[str],
    http_timeout_sec: float = 10.0,
    proc_timeout_sec: float = 45.0,
) -> list[dict[str, Any]]:
    """DNS (Resolve-DnsName) and HTTP HEAD (Invoke-WebRequest) checks via PowerShell."""
    if not dns_targets and not http_targets:
        return []
    script = _build_reachability_script(list(dns_targets), list(http_targets), int(max(3, http_timeout_sec)))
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
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=proc_timeout_sec)
    except asyncio.TimeoutError:
        proc.kill()
        log.warning("reachability PowerShell timed out")
        return []
    text = (out_b or b"").decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        err = (err_b or b"").decode("utf-8", errors="replace").strip()
        log.debug("reachability ps stderr: %s", err[:500])
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.warning("reachability JSON parse failed: %s", text[:400])
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "")
        target = str(row.get("target") or "")
        success = bool(row.get("success"))
        lat = row.get("latency_ms")
        latency = float(lat) if lat is not None and lat != "" else None
        err = row.get("error")
        err_s = str(err) if err else None
        if err_s and len(err_s) > 2000:
            err_s = err_s[:2000] + "…"
        out.append(
            {
                "kind": kind if kind in ("dns", "http") else "unknown",
                "target": target,
                "success": success,
                "latency_ms": latency,
                "error_detail": err_s,
            }
        )
    return out
