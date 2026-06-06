"""Alert dispatchers — stdout, Telegram, generic webhook."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass

import requests

from .config import AlertCfg


@dataclass
class Drift:
    domain: str
    rtype: str
    added: set[str]
    removed: set[str]
    critical: bool


def _format_text(d: Drift) -> str:
    flag = "🚨 CRITICAL DRIFT" if d.critical else "⚠️ drift"
    parts = [f"{flag}: {d.domain} / {d.rtype}"]
    if d.added:
        parts.append("  + " + "\n  + ".join(sorted(d.added)))
    if d.removed:
        parts.append("  - " + "\n  - ".join(sorted(d.removed)))
    return "\n".join(parts)


def dispatch(d: Drift, cfg: AlertCfg) -> None:
    text = _format_text(d)

    if cfg.stdout.enabled:
        print(text, flush=True)

    if cfg.telegram.enabled and cfg.telegram.bot_token and cfg.telegram.chat_id:
        try:
            requests.post(
                f"https://api.telegram.org/bot{cfg.telegram.bot_token}/sendMessage",
                json={"chat_id": cfg.telegram.chat_id, "text": text},
                timeout=10,
            )
        except Exception as e:  # noqa: BLE001
            print(f"[alerts] telegram failed: {e}", file=sys.stderr)

    if cfg.webhook.enabled and cfg.webhook.url:
        payload = {
            "ts": int(time.time()),
            "domain": d.domain,
            "rtype": d.rtype,
            "added": sorted(d.added),
            "removed": sorted(d.removed),
            "critical": d.critical,
        }
        try:
            requests.post(cfg.webhook.url, data=json.dumps(payload),
                          headers={"Content-Type": "application/json"}, timeout=10)
        except Exception as e:  # noqa: BLE001
            print(f"[alerts] webhook failed: {e}", file=sys.stderr)
