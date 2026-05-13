"""
Wi-Fi Roaming & Performance Analysis Framework — entry point.

Run from the project directory (where ``config.yaml`` lives):

    python main.py

Options:

    python main.py --dashboard-only   # visualize existing SQLite DB without collectors
    python main.py --export --hours 24
"""

from __future__ import annotations

import argparse
import asyncio
import threading
from pathlib import Path

from dashboard.app import create_app
from orchestrator import run_forever
from reports.exporter import export_bundle
from utils.config import load_config
from utils.logging_setup import setup_logging


def _project_root() -> Path:
    return Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="WLAN roaming & performance monitor")
    parser.add_argument("--config", type=Path, default=None, help="Path to config.yaml")
    parser.add_argument("--dashboard-only", action="store_true", help="Only start Dash (no background collectors)")
    parser.add_argument("--export", action="store_true", help="Export CSV/JSON from SQLite and exit")
    parser.add_argument("--hours", type=int, default=24, help="Export window in hours (with --export)")
    args = parser.parse_args()

    root = _project_root()
    cfg_path = args.config or (root / "config.yaml")
    cfg = load_config(cfg_path)

    log_cfg = cfg.get("logging", {})
    setup_logging(level=str(log_cfg.get("level", "INFO")), fmt=str(log_cfg.get("format")))

    if args.export:
        from database.manager import Database
        from utils.config import resolve_project_path

        db = Database(resolve_project_path(root, cfg["database"]["path"]))
        out = resolve_project_path(root, cfg.get("reports", {}).get("output_dir", "exports"))
        paths = export_bundle(db, out, hours=args.hours)
        for k, p in paths.items():
            print(f"{k}: {p}")
        return

    if not args.dashboard_only:
        t = threading.Thread(target=lambda: asyncio.run(run_forever(cfg, root)), daemon=True)
        t.start()

    app = create_app(cfg, root)
    host = str(cfg.get("dashboard", {}).get("host", "127.0.0.1"))
    port = int(cfg.get("dashboard", {}).get("port", 8050))
    run = getattr(app, "run", None)
    if callable(run):
        run(debug=False, host=host, port=port)
    else:
        app.run_server(debug=False, host=host, port=port)


if __name__ == "__main__":
    main()
