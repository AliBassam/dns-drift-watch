"""Watcher loop — one tick = snapshot every (domain, rtype), diff, alert."""

from __future__ import annotations

import logging
import time

from .alerts import Drift, dispatch
from .config import Config
from .resolver import query_records
from .storage import Store


log = logging.getLogger("dns_drift_watch")


def run_once(cfg: Config, store: Store, *, seed_only: bool = False) -> int:
    """Run one polling pass over all configured domains/types.

    Returns the number of drift events emitted.
    `seed_only=True` populates state without firing alerts (first run).
    """
    drift_count = 0
    for d in cfg.domains:
        for rtype in d.types:
            try:
                values, ns_ip = query_records(d.name, rtype, authoritative=d.authoritative)
            except Exception as e:  # noqa: BLE001
                log.warning("query failed: %s/%s: %s", d.name, rtype, e)
                store.record_tick(d.name, rtype, None, ok=False, error=str(e))
                continue

            store.record_tick(d.name, rtype, ns_ip, ok=True)
            had_state = bool(store.current_values(d.name, rtype))
            added, removed = store.apply_snapshot(d.name, rtype, values)

            if seed_only or not had_state:
                # first observation — record state but don't alarm
                continue

            if added or removed:
                drift_count += 1
                dispatch(
                    Drift(
                        domain=d.name,
                        rtype=rtype,
                        added=added,
                        removed=removed,
                        critical=rtype in cfg.critical_types,
                    ),
                    cfg.alerts,
                )
    return drift_count


def run_forever(cfg: Config, store: Store) -> None:
    log.info("dns-drift-watch starting — %d domain(s), interval=%ds",
             len(cfg.domains), cfg.interval_seconds)
    # First pass seeds state silently if DB is empty for those records.
    run_once(cfg, store)
    while True:
        try:
            time.sleep(cfg.interval_seconds)
            n = run_once(cfg, store)
            if n:
                log.info("tick: %d drift event(s)", n)
        except KeyboardInterrupt:
            log.info("interrupt — exiting cleanly")
            return
        except Exception as e:  # noqa: BLE001
            log.exception("tick failed: %s", e)
            time.sleep(min(60, cfg.interval_seconds))
