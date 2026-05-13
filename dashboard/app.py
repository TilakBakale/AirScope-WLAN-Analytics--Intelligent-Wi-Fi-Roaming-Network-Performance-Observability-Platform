from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from database.manager import Database
from utils.config import resolve_project_path

IST_ZONE = "Asia/Kolkata"


def _axis_ts(series: pd.Series) -> pd.Series:
    """Normalize DB timestamps to naive Asia/Kolkata wall clock for chart X axes."""
    d = pd.to_datetime(series, errors="coerce")
    if d.dt.tz is None:
        d = d.dt.tz_localize(IST_ZONE)
    else:
        d = d.dt.tz_convert(IST_ZONE)
    return d.dt.tz_localize(None)


def _rssi_kpi_display(latest: dict[str, Any]) -> str:
    """Prefer stored dBm; if missing, derive rough dBm from signal % (same heuristic as alerts)."""
    r = latest.get("rssi_dbm")
    if r is not None:
        return f"{float(r):.1f}"
    p = latest.get("signal_percent")
    if p is not None:
        est = -100.0 + float(p)
        return f"{est:.1f} (est.)"
    return "—"


def _coalesce_rssi_series(dfw: pd.DataFrame) -> pd.Series:
    """Series for charts: measured RSSI when present, else rough estimate from signal %."""
    if dfw.empty:
        return pd.Series(dtype=float)
    if "rssi_dbm" in dfw.columns:
        r = pd.to_numeric(dfw["rssi_dbm"], errors="coerce")
    else:
        r = pd.Series(float("nan"), index=dfw.index, dtype="float64")
    if "signal_percent" not in dfw.columns:
        return r
    p = pd.to_numeric(dfw["signal_percent"], errors="coerce")
    est = -100.0 + p
    return r.combine_first(est)


def _fig_empty(title: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=title, template="plotly_dark", height=320)
    fig.add_annotation(text="No data yet — start the monitor or connect to Wi‑Fi.", showarrow=False, xref="paper", yref="paper", x=0.5, y=0.5)
    return fig


def create_app(cfg: dict[str, Any], project_root: Path) -> Dash:
    db_path = resolve_project_path(project_root, cfg["database"]["path"])
    dash_cfg = cfg.get("dashboard", {})
    history_minutes = int(dash_cfg.get("history_minutes", 120))
    refresh_ms = int(dash_cfg.get("refresh_interval_ms", 3000))

    app = Dash(__name__)
    app.title = "Wi‑Fi Roaming & Performance"

    @app.server.after_request
    def _disable_index_cache(response):  # type: ignore[misc]
        """Avoid stale Dash index / callback map when the app layout changes."""
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    app.layout = html.Div(
        className="page",
        children=[
            html.H2("Wi‑Fi Roaming & Performance Analysis"),
            html.Div(id="kpi-strip", className="kpi"),
            dcc.Interval(id="tick", interval=refresh_ms, n_intervals=0),
            dcc.Graph(id="graph-signal", style={"height": "340px"}),
            dcc.Graph(id="graph-latency", style={"height": "340px"}),
            dcc.Graph(id="graph-throughput", style={"height": "340px"}),
            dcc.Graph(id="graph-loss", style={"height": "300px"}),
            html.H4("DNS / HTTP reachability (app-like paths)"),
            dcc.Graph(id="graph-reachability", style={"height": "320px"}),
            html.H4("Power: AC vs battery & active scheme"),
            dcc.Graph(id="graph-power", style={"height": "280px"}),
            html.H4("WLAN AutoConfig events (recent)"),
            html.Div(id="wlan-events-table"),
            html.H4("Wi‑Fi profiles & neighbor scan (latest)"),
            html.Div(id="wifi-snapshots-summary"),
            html.H4("Recent roaming events"),
            html.Div(id="roam-table"),
            html.H4("Recent alerts"),
            html.Div(id="alerts-table"),
        ],
    )

    @app.callback(
        [
            Output("kpi-strip", "children"),
            Output("graph-signal", "figure"),
            Output("graph-latency", "figure"),
            Output("graph-throughput", "figure"),
            Output("graph-loss", "figure"),
            Output("graph-reachability", "figure"),
            Output("graph-power", "figure"),
            Output("wlan-events-table", "children"),
            Output("wifi-snapshots-summary", "children"),
            Output("roam-table", "children"),
            Output("alerts-table", "children"),
        ],
        Input("tick", "n_intervals"),
    )
    def refresh(_n: int):
        db = Database(db_path)
        wl = db.fetch_recent_wireless(history_minutes)
        pg = db.fetch_recent_ping(history_minutes)
        tp = db.fetch_recent_throughput(history_minutes)
        roam = db.fetch_roaming_events(history_minutes)
        alerts = db.fetch_alerts(history_minutes)[:50]
        reach = db.fetch_recent_reachability(history_minutes)
        pwr = db.fetch_recent_power(history_minutes)
        w_events = db.fetch_recent_wlan_events(history_minutes, limit=35)
        prof_snap, neigh_snap = db.latest_wifi_snapshots()
        latest_pwr = db.latest_power_sample()

        latest = db.latest_wireless() or {}
        stats = db.roaming_stats(min(history_minutes, 120))

        reach_kpi = "—"
        if reach:
            tail = reach[-8:]
            bits = [f"{t.get('kind', '?')[0].upper()}:{t.get('target', '')[:22]}…" if len(str(t.get("target", ""))) > 22 else f"{t.get('kind', '?')[0].upper()}:{t.get('target')}" for t in tail]
            okn = sum(1 for t in tail if t.get("success"))
            reach_kpi = f"{okn}/{len(tail)} ok · " + " | ".join(bits[:4])[:120]

        pwr_kpi = "—"
        if latest_pwr:
            if not latest_pwr.get("success"):
                pwr_kpi = str(latest_pwr.get("error_detail") or "power sample failed")[:80]
            else:
                ac = latest_pwr.get("ac_online")
                acs = "AC" if ac == 1 else ("Battery" if ac == 0 else "?")
                bat = latest_pwr.get("battery_percent")
                bat_s = f"{float(bat):.0f}%" if bat is not None else "n/a"
                sn = (latest_pwr.get("scheme_name") or latest_pwr.get("scheme_guid") or "")[:48]
                pwr_kpi = f"{acs} {bat_s} · {sn}"

        kpi = html.Div(
            [
                _kpi("SSID", latest.get("ssid") or "—"),
                _kpi("BSSID", latest.get("bssid") or "—"),
                _kpi("State", latest.get("state") or "—"),
                _kpi("RSSI (dBm)", _rssi_kpi_display(latest)),
                _kpi("Signal %", f"{latest.get('signal_percent'):.0f}" if latest.get("signal_percent") is not None else "—"),
                _kpi("RX Mbps", f"{latest.get('receive_rate_mbps'):.1f}" if latest.get("receive_rate_mbps") is not None else "—"),
                _kpi("Roams (2h)", str(stats.get("roams", 0))),
                _kpi("Ping‑pong flags", str(stats.get("ping_pong_events", 0))),
                _kpi("Power / scheme", pwr_kpi),
                _kpi("Last reachability", reach_kpi),
            ],
            style={"display": "flex", "flexWrap": "wrap", "gap": "12px"},
        )

        dfw = pd.DataFrame(wl)
        if not dfw.empty and "ts" in dfw.columns:
            dfw["ts"] = _axis_ts(dfw["ts"])
            dfw = dfw.dropna(subset=["ts"]).sort_values("ts")

        fig_sig = _fig_empty("Signal quality")
        if not dfw.empty:
            rssi_series = _coalesce_rssi_series(dfw)
            fig_sig = go.Figure()
            if rssi_series.notna().any():
                fig_sig.add_trace(
                    go.Scatter(
                        x=dfw["ts"],
                        y=rssi_series,
                        name="RSSI (dBm, measured or est. from %)",
                        mode="lines",
                        connectgaps=True,
                    )
                )
            if "signal_percent" in dfw.columns and dfw["signal_percent"].notna().any():
                fig_sig.add_trace(
                    go.Scatter(x=dfw["ts"], y=dfw["signal_percent"], name="Signal (%)", mode="lines", yaxis="y2", connectgaps=True)
                )
            layout = dict(
                title="RSSI / signal strength",
                template="plotly_dark",
                height=360,
                legend=dict(orientation="h"),
                yaxis=dict(title="dBm"),
            )
            if "signal_percent" in dfw.columns and dfw["signal_percent"].notna().any():
                layout["yaxis2"] = dict(title="%", overlaying="y", side="right", showgrid=False)
            fig_sig.update_layout(**layout)

        dfp = pd.DataFrame(pg)
        fig_lat = _fig_empty("Latency (ICMP)")
        if not dfp.empty:
            dfp["ts"] = _axis_ts(dfp["ts"])
            dfp = dfp.dropna(subset=["ts"]).sort_values("ts")
            ok = dfp[dfp["success"] == 1]
            fig_lat = go.Figure()
            for tgt, g in ok.groupby("target"):
                fig_lat.add_trace(go.Scatter(x=g["ts"], y=g["rtt_ms"], name=str(tgt), mode="lines+markers", connectgaps=True))
            fig_lat.update_layout(title="ICMP RTT by target", template="plotly_dark", height=360, legend=dict(orientation="h"))

        dft = pd.DataFrame(tp)
        fig_tp = _fig_empty("Throughput")
        if not dft.empty:
            dft["ts"] = _axis_ts(dft["ts"])
            dft = dft.dropna(subset=["ts"]).sort_values("ts")
            dft["rx_mbps"] = dft["rx_bps"] / 1e6
            dft["tx_mbps"] = dft["tx_bps"] / 1e6
            fig_tp = go.Figure()
            fig_tp.add_trace(go.Scatter(x=dft["ts"], y=dft["rx_mbps"], name="RX Mb/s", mode="lines", connectgaps=True))
            fig_tp.add_trace(go.Scatter(x=dft["ts"], y=dft["tx_mbps"], name="TX Mb/s", mode="lines", connectgaps=True))
            fig_tp.update_layout(title="Estimated throughput (psutil deltas)", template="plotly_dark", height=360)

        fig_loss = _fig_empty("Packet loss (rolling)")
        if not dfp.empty:
            dfp2 = dfp.copy()
            dfp2 = dfp2.sort_values("ts")
            dfp2["ok"] = dfp2["success"].astype(int)
            frames = []
            for tgt, g in dfp2.groupby("target"):
                g = g.set_index("ts").sort_index()
                if not isinstance(g.index, pd.DatetimeIndex):
                    continue
                roll = g["ok"].rolling("60s").mean()
                loss_pct = 100.0 * (1.0 - roll)
                tmp = loss_pct.reset_index()
                tmp.columns = ["ts", "loss_pct"]
                tmp["target"] = tgt
                frames.append(tmp)
            if frames:
                rr = pd.concat(frames, ignore_index=True)
                fig_loss = go.Figure()
                for tgt, g in rr.groupby("target"):
                    fig_loss.add_trace(go.Scatter(x=g["ts"], y=g["loss_pct"], name=str(tgt), mode="lines", connectgaps=True))
                fig_loss.update_layout(
                    title="Estimated ICMP loss % (60s rolling)",
                    template="plotly_dark",
                    height=320,
                    yaxis=dict(range=[0, 100]),
                )

        fig_reach = _fig_empty("DNS / HTTP reachability")
        dfr = pd.DataFrame(reach)
        if not dfr.empty and "ts" in dfr.columns:
            dfr["ts"] = _axis_ts(dfr["ts"])
            dfr = dfr.dropna(subset=["ts"]).sort_values("ts")
            dfr["label"] = dfr["kind"].astype(str) + ": " + dfr["target"].astype(str).str.slice(0, 48)
            fig_reach = go.Figure()
            for lbl, g in dfr.groupby("label"):
                fig_reach.add_trace(
                    go.Scatter(
                        x=g["ts"],
                        y=g["latency_ms"].where(g["success"] == 1),
                        name=str(lbl)[:60],
                        mode="lines+markers",
                        connectgaps=False,
                    )
                )
            fig_reach.update_layout(
                title="DNS / HTTP latency (ms) — gaps indicate failed checks",
                template="plotly_dark",
                height=320,
                legend=dict(orientation="h"),
            )

        fig_power = _fig_empty("Power status")
        dfpw = pd.DataFrame(pwr)
        if not dfpw.empty and "ts" in dfpw.columns:
            dfpw["ts"] = _axis_ts(dfpw["ts"])
            dfpw = dfpw.dropna(subset=["ts"]).sort_values("ts")
            fig_power = go.Figure()
            has_bat = "battery_percent" in dfpw.columns and dfpw["battery_percent"].notna().any()
            has_ac = "ac_online" in dfpw.columns and dfpw["ac_online"].notna().any()
            if has_bat:
                fig_power.add_trace(
                    go.Scatter(x=dfpw["ts"], y=dfpw["battery_percent"], name="Battery %", mode="lines", connectgaps=True)
                )
            if has_ac:
                yaxis = "y2" if has_bat else "y"
                fig_power.add_trace(
                    go.Scatter(
                        x=dfpw["ts"],
                        y=dfpw["ac_online"],
                        name="AC online (1=yes)",
                        mode="lines",
                        yaxis=yaxis,
                        connectgaps=True,
                    )
                )
            layout_p: dict[str, Any] = dict(
                title="Battery % and AC line status",
                template="plotly_dark",
                height=280,
                legend=dict(orientation="h"),
                yaxis=dict(title="Battery %" if has_bat else "AC (1=online)", range=[0, 100] if has_bat else [-0.1, 1.1]),
            )
            if has_bat and has_ac:
                layout_p["yaxis2"] = dict(title="AC", overlaying="y", side="right", showgrid=False, range=[-0.1, 1.1])
            fig_power.update_layout(**layout_p)

        ev_rows = []
        for e in w_events[:35]:
            msg = str(e.get("message") or "")
            if len(msg) > 160:
                msg = msg[:160] + "…"
            ev_rows.append(
                html.Tr(
                    [
                        html.Td(str(e.get("time_created") or e.get("ts_ingested"))),
                        html.Td(str(e.get("event_id"))),
                        html.Td(str(e.get("level"))),
                        html.Td(msg),
                    ]
                )
            )
        wlan_events_table = html.Table(
            [html.Tr([html.Th(h) for h in ["Time (IST)", "Id", "Level", "Message"]])] + ev_rows
        )

        snap_bits: list[Any] = []
        if prof_snap:
            names = prof_snap.get("profiles_json") or "[]"
            try:
                plist = json.loads(names)
            except json.JSONDecodeError:
                plist = []
            snap_bits.append(
                html.P(
                    f"Profiles snapshot: {prof_snap.get('profile_count', '?')} profiles "
                    f"({'ok' if prof_snap.get('success') else 'failed'}). "
                    f"Sample: {', '.join(str(x) for x in (plist or [])[:8])}"
                )
            )
        else:
            snap_bits.append(html.P("No Wi‑Fi profile snapshot yet."))
        if neigh_snap:
            raw_len = len(neigh_snap.get("raw_text") or "")
            snap_bits.append(
                html.P(
                    f"Neighbor BSSID scan: {'ok' if neigh_snap.get('success') else 'failed or empty'} "
                    f"({raw_len} chars captured). "
                    f"Error: {neigh_snap.get('error_detail') or 'none'}"
                )
            )
        else:
            snap_bits.append(html.P("No neighbor scan snapshot yet."))
        wifi_snapshots_summary = html.Div(snap_bits)

        roam_rows = []
        for r in roam[-30:]:
            roam_rows.append(
                html.Tr(
                    [
                        html.Td(str(r.get("ts"))),
                        html.Td(str(r.get("ssid"))),
                        html.Td(str(r.get("prev_bssid"))),
                        html.Td(str(r.get("new_bssid"))),
                        html.Td(str(r.get("handoff_ms"))),
                        html.Td("yes" if r.get("ping_pong") else "no"),
                    ]
                )
            )
        roam_table = html.Table(
            [html.Tr([html.Th(h) for h in ["Time", "SSID", "From BSSID", "To BSSID", "Handoff ms", "Ping‑pong"]])] + roam_rows
        )

        alert_rows = []
        for a in alerts[:30]:
            alert_rows.append(
                html.Tr(
                    [
                        html.Td(str(a.get("ts"))),
                        html.Td(str(a.get("severity"))),
                        html.Td(str(a.get("kind"))),
                        html.Td(str(a.get("message"))),
                    ]
                )
            )
        alerts_table = html.Table(
            [html.Tr([html.Th(h) for h in ["Time", "Severity", "Kind", "Message"]])] + alert_rows
        )

        return (
            kpi,
            fig_sig,
            fig_lat,
            fig_tp,
            fig_loss,
            fig_reach,
            fig_power,
            wlan_events_table,
            wifi_snapshots_summary,
            roam_table,
            alerts_table,
        )

    return app


def _kpi(label: str, value: str) -> html.Div:
    return html.Div(
        [html.Div(label, style={"fontSize": "12px", "opacity": 0.8}), html.Div(value, style={"fontSize": "18px", "fontWeight": "600"})],
        style={"border": "1px solid #333", "borderRadius": "8px", "padding": "10px 14px", "minWidth": "120px"},
    )
