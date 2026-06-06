"""CLI entrypoint — `python -m dns_drift_watch <command>`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone

from .config import load_config
from .storage import Store
from .watcher import run_forever, run_once


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = Store(args.db)
    run_forever(cfg, store)
    return 0


def cmd_once(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = Store(args.db)
    n = run_once(cfg, store, seed_only=args.seed)
    print(f"drift events: {n}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = Store(args.db)
    out = {"domains": []}
    for d in cfg.domains:
        entry = {"domain": d.name, "records": {}}
        for rtype in d.types:
            entry["records"][rtype] = sorted(store.current_values(d.name, rtype))
        out["domains"].append(entry)
    print(json.dumps(out, indent=2))
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    store = Store(args.db)
    events = store.recent_events(limit=args.limit)
    for e in events:
        when = datetime.fromtimestamp(e["ts"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
        sign = "+" if e["change"] == "added" else "-"
        print(f"{when}  {e['domain']:<32} {e['rtype']:<6} {sign} {e['value']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dns-drift-watch")
    p.add_argument("-c", "--config", default="config.yml", help="path to config YAML")
    p.add_argument("-d", "--db", default="dns-drift.db", help="path to SQLite DB")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("run", help="poll forever (daemon mode)")
    sp.set_defaults(func=cmd_run)

    sp = sub.add_parser("once", help="run a single poll pass")
    sp.add_argument("--seed", action="store_true", help="populate state without alerting")
    sp.set_defaults(func=cmd_once)

    sp = sub.add_parser("status", help="print current snapshot as JSON")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("history", help="print recent drift events")
    sp.add_argument("--limit", type=int, default=50)
    sp.set_defaults(func=cmd_history)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
