from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable

import numpy as np

from utils.ist_time import ensure_ist, now_ist


def _ist(dt: datetime) -> datetime:
    return ensure_ist(dt)


@dataclass
class PingSample:
    ts: datetime
    target: str
    success: bool
    rtt_ms: float | None


def compute_ping_stats(samples: Iterable[PingSample], window: timedelta) -> dict[str, Any]:
    now = now_ist()
    start = now - window
    rows = [s for s in samples if _ist(s.ts) >= start]
    if not rows:
        return {"avg_rtt_ms": None, "jitter_ms": None, "loss_percent": None, "n": 0}

    rtts = [s.rtt_ms for s in rows if s.success and s.rtt_ms is not None]
    attempts = len(rows)
    fails = sum(1 for s in rows if not s.success)
    loss = 100.0 * fails / attempts if attempts else None
    avg = float(np.mean(rtts)) if rtts else None
    jitter = float(np.std(rtts)) if len(rtts) > 1 else (0.0 if rtts else None)
    return {"avg_rtt_ms": avg, "jitter_ms": jitter, "loss_percent": loss, "n": attempts}


def estimate_retransmission_hint(loss_percent: float | None, jitter_ms: float | None) -> str:
    if loss_percent is None:
        return "insufficient_data"
    if loss_percent >= 3 or (jitter_ms is not None and jitter_ms >= 40):
        return "elevated_transport_instability"
    if loss_percent >= 1:
        return "mild_delivery_inconsistency"
    return "stable"
