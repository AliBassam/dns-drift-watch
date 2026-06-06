"""Config loader — YAML + env-var overrides for secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class TelegramCfg:
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""


@dataclass
class WebhookCfg:
    enabled: bool = False
    url: str = ""


@dataclass
class StdoutCfg:
    enabled: bool = True


@dataclass
class AlertCfg:
    telegram: TelegramCfg = field(default_factory=TelegramCfg)
    webhook: WebhookCfg = field(default_factory=WebhookCfg)
    stdout: StdoutCfg = field(default_factory=StdoutCfg)


@dataclass
class DomainCfg:
    name: str
    types: list[str]
    authoritative: bool = True


@dataclass
class Config:
    interval_seconds: int = 900
    domains: list[DomainCfg] = field(default_factory=list)
    alerts: AlertCfg = field(default_factory=AlertCfg)
    critical_types: list[str] = field(default_factory=lambda: ["NS", "MX", "CAA", "DNSKEY", "DS"])


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}

    domains = [
        DomainCfg(
            name=d["name"],
            types=[t.upper() for t in d.get("types", ["A", "AAAA", "MX", "TXT", "NS"])],
            authoritative=d.get("authoritative", True),
        )
        for d in raw.get("domains", [])
    ]

    a = raw.get("alerts") or {}
    tg = a.get("telegram") or {}
    wh = a.get("webhook") or {}
    so = a.get("stdout") or {}

    alerts = AlertCfg(
        telegram=TelegramCfg(
            enabled=bool(tg.get("enabled", False)),
            bot_token=tg.get("bot_token") or os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            chat_id=tg.get("chat_id") or os.environ.get("TELEGRAM_CHAT_ID", ""),
        ),
        webhook=WebhookCfg(
            enabled=bool(wh.get("enabled", False)),
            url=wh.get("url") or os.environ.get("DNS_DRIFT_WEBHOOK_URL", ""),
        ),
        stdout=StdoutCfg(enabled=bool(so.get("enabled", True))),
    )

    return Config(
        interval_seconds=int(raw.get("interval_seconds", 900)),
        domains=domains,
        alerts=alerts,
        critical_types=[t.upper() for t in raw.get("critical_types", ["NS", "MX", "CAA", "DNSKEY", "DS"])],
    )
