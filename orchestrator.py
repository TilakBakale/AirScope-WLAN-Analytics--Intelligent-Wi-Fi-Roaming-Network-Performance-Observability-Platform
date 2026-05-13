from __future__ import annotations

import asyncio
import json
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Deque

from analytics.alerts import AlertConfig, AlertEvaluator
from analytics.metrics import PingSample, compute_ping_stats
from analytics.ping import ping_once_async
from analytics.throughput import ThroughputSampler
from analytics.correlation import summarize_recent_correlation
from database.manager import Database
from roaming.engine import RoamingEngine, RoamingEventRecord
from telemetry.collector import WlanTelemetryCollector
from telemetry.models import WirelessInterfaceSnapshot
from telemetry.power_status import collect_power_status
from telemetry.reachability import run_reachability_checks
from telemetry.wifi_snapshots import collect_wifi_networks_bssid, collect_wifi_profiles_snapshot
from telemetry.wlan_events import fetch_wlan_autoconfig_events
from utils.config import load_config, resolve_project_path
from utils.ist_time import ist_iso, now_ist
from utils.logging_setup import get_logger
from utils.network import get_default_ipv4_gateway

log = get_logger(__name__)


class MonitorOrchestrator:
    """Coordinates async telemetry collection, roaming detection, analytics, and SQLite writes."""

    def __init__(self, cfg: dict[str, Any], project_root: Path) -> None:
        self.cfg = cfg
        self.project_root = project_root

        db_path = resolve_project_path(project_root, cfg["database"]["path"])
        self.db = Database(db_path)

        self._wlan = WlanTelemetryCollector(cfg["telemetry"].get("netsh_command", "netsh wlan show interfaces"))
        self._tp = ThroughputSampler(interface_name_substring=None)

        acfg = cfg.get("alerts", {})
        self._alerts = AlertEvaluator(
            AlertConfig(
                rssi_weak_dbm=float(acfg.get("rssi_weak_dbm", -70)),
                rssi_critical_dbm=float(acfg.get("rssi_critical_dbm", -75)),
                latency_spike_ms=float(acfg.get("latency_spike_ms", 150)),
                packet_loss_percent_spike=float(acfg.get("packet_loss_percent_spike", 5)),
                throughput_collapse_ratio=float(acfg.get("throughput_collapse_ratio", 0.35)),
                sticky_client_minutes=float(acfg.get("sticky_client_minutes", 5)),
                sticky_rssi_dbm=float(acfg.get("sticky_rssi_dbm", -75)),
            )
        )

        rcfg = cfg.get("roaming", {})
        self._roaming = RoamingEngine(
            ping_pong_window_seconds=float(cfg.get("alerts", {}).get("ping_pong_window_seconds", 45)),
            ping_pong_min_transitions=int(cfg.get("alerts", {}).get("ping_pong_min_transitions", 3)),
            on_roam=self._handle_roam,
        )

        self._ping_targets: list[str] = list(cfg["network"].get("ping_targets", ["8.8.8.8"]))
        self._wlan_history: Deque[WirelessInterfaceSnapshot] = deque(maxlen=4000)
        self._ping_history: Deque[PingSample] = deque(maxlen=8000)

        self._stop = asyncio.Event()

    def _handle_roam(self, ev: RoamingEventRecord) -> None:
        try:
            self.db.insert_roaming_event(ev.to_db_row())
        except Exception as exc:
            log.exception("Failed to persist roaming event: %s", exc)

    async def run(self) -> None:
        netcfg = self.cfg["network"]
        telcfg = self.cfg["telemetry"]
        tpcfg = self.cfg["throughput"]

        ping_interval = float(netcfg.get("ping_interval_seconds", 1.0))
        ping_timeout = float(netcfg.get("ping_timeout_seconds", 3.0))
        wlan_interval = float(telcfg.get("poll_interval_seconds", 3.0))
        tp_interval = float(tpcfg.get("sample_interval_seconds", 2.0))
        analytics_interval = max(5.0, wlan_interval * 2)

        targets = list(self._ping_targets)
        if bool(netcfg.get("gateway_ping", True)):
            gw = await get_default_ipv4_gateway()
            if gw:
                targets = [gw] + [t for t in targets if t != gw]
                log.info("Using default gateway %s as primary ping target", gw)

        tasks = [
            self._wlan_loop(wlan_interval),
            self._ping_loop(targets, ping_interval, ping_timeout),
            self._throughput_loop(tp_interval),
            self._analytics_loop(analytics_interval),
        ]
        integ = self.cfg.get("integrations", {})
        rc = integ.get("reachability", {})
        if rc.get("enabled", True):
            tasks.append(
                self._reachability_loop(
                    float(rc.get("interval_seconds", 12.0)),
                    list(rc.get("dns_targets", ["google.com", "cloudflare.com"])),
                    list(rc.get("http_targets", ["https://www.msftconnecttest.com/connecttest.txt"])),
                    float(rc.get("http_timeout_seconds", 10.0)),
                )
            )
        ws = integ.get("wifi_snapshots", {})
        if ws.get("enabled", True):
            tasks.append(
                self._wifi_snapshots_loop(
                    float(ws.get("interval_seconds", 90.0)),
                    bool(ws.get("run_networks_bssid", True)),
                )
            )
        ev = integ.get("wlan_event_log", {})
        if ev.get("enabled", True):
            tasks.append(
                self._wlan_event_log_loop(
                    float(ev.get("interval_seconds", 15.0)),
                    str(ev.get("log_name", "Microsoft-Windows-WLAN-AutoConfig/Operational")),
                    int(ev.get("max_events_per_poll", 100)),
                )
            )
        pw = integ.get("power", {})
        if pw.get("enabled", True):
            tasks.append(self._power_loop(float(pw.get("interval_seconds", 20.0))))

        await asyncio.gather(*tasks)

    def stop(self) -> None:
        self._stop.set()

    async def _wlan_loop(self, interval_s: float) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            try:
                snap = await self._wlan.collect_primary()
                if snap:
                    self._wlan_history.append(snap)
                    row = snap.to_db_row()
                    await asyncio.to_thread(self.db.insert_wireless_sample, row)

                    for pr in self._alerts.on_wireless(snap):
                        await asyncio.to_thread(
                            self.db.insert_alert,
                            pr["ts"],
                            pr["severity"],
                            pr["kind"],
                            pr["message"],
                            pr.get("context"),
                        )

                    ev = self._roaming.process_snapshot(snap)
                    if ev:
                        log.warning(
                            "Roaming detected: SSID=%s %s -> %s (handoff_ms=%s, ping_pong=%s)",
                            ev.ssid,
                            ev.prev_bssid,
                            ev.new_bssid,
                            ev.handoff_ms,
                            ev.ping_pong,
                        )
            except Exception as exc:
                log.exception("WLAN telemetry error: %s", exc)

            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(0.1, interval_s - elapsed))

    async def _ping_loop(self, targets: list[str], interval_s: float, timeout_s: float) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            for host in targets:
                ts = now_ist()
                try:
                    ok, rtt = await ping_once_async(host, timeout_s=timeout_s)
                except Exception as exc:
                    log.debug("ping error %s: %s", host, exc)
                    ok, rtt = False, None
                self._roaming.ingest_ping(ts, host, ok, rtt)
                ps = PingSample(ts=ts, target=host, success=ok, rtt_ms=rtt)
                self._ping_history.append(ps)
                await asyncio.to_thread(self.db.insert_ping_sample, ts, host, ok, rtt)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(0.05, interval_s - elapsed))

    async def _throughput_loop(self, interval_s: float) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            try:
                reading = await asyncio.to_thread(self._tp.sample)
                if reading:
                    await asyncio.to_thread(
                        self.db.insert_throughput_sample,
                        reading.ts,
                        reading.iface,
                        reading.tx_bps,
                        reading.rx_bps,
                        reading.tx_bytes_total,
                        reading.rx_bytes_total,
                    )
                    for pr in self._alerts.on_throughput_collapse(reading.rx_bps, reading.ts):
                        await asyncio.to_thread(
                            self.db.insert_alert,
                            pr["ts"],
                            pr["severity"],
                            pr["kind"],
                            pr["message"],
                            pr.get("context"),
                        )
            except Exception as exc:
                log.exception("Throughput sampling error: %s", exc)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(0.2, interval_s - elapsed))

    async def _analytics_loop(self, interval_s: float) -> None:
        window = timedelta(minutes=2)
        while not self._stop.is_set():
            await asyncio.sleep(interval_s)
            try:
                stats = compute_ping_stats(self._ping_history, window)
                ts = now_ist()
                for pr in self._alerts.on_ping_stats(stats, ts):
                    await asyncio.to_thread(
                        self.db.insert_alert,
                        pr["ts"],
                        pr["severity"],
                        pr["kind"],
                        pr["message"],
                        pr.get("context"),
                    )

                roam_stats = await asyncio.to_thread(self.db.roaming_stats, 60)
                corr = summarize_recent_correlation(self._wlan_history, self._ping_history, timedelta(minutes=5))

                extras = {"correlation": corr}
                snap_row = {
                    "ts": ist_iso(ts),
                    "window_seconds": float(window.total_seconds()),
                    "avg_rtt_ms": stats.get("avg_rtt_ms"),
                    "jitter_ms": stats.get("jitter_ms"),
                    "loss_percent": stats.get("loss_percent"),
                    "avg_tx_bps": None,
                    "avg_rx_bps": None,
                    "roaming_count": int(roam_stats.get("roams", 0)),
                    "ping_pong": int(roam_stats.get("ping_pong_events", 0)),
                    "sticky_client": 0,
                    "extras_json": json.dumps(extras),
                }
                await asyncio.to_thread(self.db.insert_analytics_snapshot, snap_row)
            except Exception as exc:
                log.exception("Analytics loop error: %s", exc)

    async def _reachability_loop(
        self, interval_s: float, dns_targets: list[str], http_targets: list[str], http_timeout: float
    ) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            try:
                rows = await run_reachability_checks(dns_targets, http_targets, http_timeout)
                ts = now_ist()
                for r in rows:
                    await asyncio.to_thread(
                        self.db.insert_reachability_sample,
                        ts,
                        r["kind"],
                        r["target"],
                        r["success"],
                        r.get("latency_ms"),
                        r.get("error_detail"),
                    )
            except Exception as exc:
                log.exception("Reachability loop: %s", exc)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(0.5, interval_s - elapsed))

    async def _wifi_snapshots_loop(self, interval_s: float, run_neighbors: bool) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            ts = now_ist()
            ts_iso = ist_iso(ts)
            try:
                prof = await collect_wifi_profiles_snapshot()
                prow = {
                    "ts": ts_iso,
                    "success": 1 if prof.get("success") else 0,
                    "profile_count": prof.get("profile_count"),
                    "profiles_json": json.dumps(prof.get("profile_names") or []),
                    "error_detail": prof.get("error_detail"),
                    "raw_text": (prof.get("raw_text") or "")[:100000],
                }
                await asyncio.to_thread(self.db.insert_wifi_profiles_snapshot, prow)
                if run_neighbors:
                    neigh = await collect_wifi_networks_bssid()
                    nrow = {
                        "ts": ts_iso,
                        "success": 1 if neigh.get("success") else 0,
                        "error_detail": neigh.get("error_detail"),
                        "raw_text": (neigh.get("raw_text") or "")[:250000],
                    }
                    await asyncio.to_thread(self.db.insert_wifi_neighbors_snapshot, nrow)
            except Exception as exc:
                log.exception("Wi-Fi snapshots loop: %s", exc)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(1.0, interval_s - elapsed))

    async def _wlan_event_log_loop(self, interval_s: float, log_name: str, max_events: int) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            try:
                events, err = await fetch_wlan_autoconfig_events(log_name, max_events)
                if err:
                    log.debug("WLAN event log: %s", err)
                ingested = now_ist()
                for e in events:
                    await asyncio.to_thread(
                        self.db.insert_wlan_event,
                        ingested,
                        log_name,
                        int(e["record_id"]),
                        e.get("time_created"),
                        e.get("provider"),
                        e.get("event_id"),
                        e.get("level"),
                        e.get("message"),
                    )
            except Exception as exc:
                log.exception("WLAN event log loop: %s", exc)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(1.0, interval_s - elapsed))

    async def _power_loop(self, interval_s: float) -> None:
        while not self._stop.is_set():
            t0 = asyncio.get_running_loop().time()
            try:
                data = await collect_power_status()
                ts_snap = now_ist()
                ts_iso = ist_iso(ts_snap)
                row = {
                    "ts": ts_iso,
                    "success": 1 if data.get("success") else 0,
                    "scheme_guid": data.get("scheme_guid"),
                    "scheme_name": data.get("scheme_name"),
                    "power_line_status": data.get("power_line_status"),
                    "ac_online": data.get("ac_online"),
                    "battery_percent": data.get("battery_percent"),
                    "battery_status_code": data.get("battery_status_code"),
                    "raw_json": (data.get("raw_json") or "")[:16000],
                    "error_detail": data.get("error_detail"),
                }
                await asyncio.to_thread(self.db.insert_power_sample, row)
            except Exception as exc:
                log.exception("Power loop: %s", exc)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(1.0, interval_s - elapsed))


async def run_forever(cfg: dict[str, Any], project_root: Path) -> None:
    orch = MonitorOrchestrator(cfg, project_root)
    await orch.run()
