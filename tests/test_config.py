"""Smoke tests for config loader (YAML + env override)."""

from __future__ import annotations

import os
import tempfile
import textwrap
import unittest

from dns_drift_watch.config import load_config


class ConfigTests(unittest.TestCase):
    def _write(self, body: str) -> str:
        f = tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False, encoding="utf-8")
        f.write(textwrap.dedent(body))
        f.close()
        return f.name

    def test_basic_load(self) -> None:
        path = self._write(
            """
            interval_seconds: 600
            domains:
              - name: example.com
                types: [A, MX]
            alerts:
              stdout:
                enabled: true
            """
        )
        cfg = load_config(path)
        self.assertEqual(cfg.interval_seconds, 600)
        self.assertEqual(len(cfg.domains), 1)
        self.assertEqual(cfg.domains[0].name, "example.com")
        self.assertEqual(cfg.domains[0].types, ["A", "MX"])
        self.assertTrue(cfg.domains[0].authoritative)
        self.assertTrue(cfg.alerts.stdout.enabled)

    def test_telegram_env_override(self) -> None:
        path = self._write(
            """
            domains: []
            alerts:
              telegram:
                enabled: true
            """
        )
        os.environ["TELEGRAM_BOT_TOKEN"] = "envtoken"
        os.environ["TELEGRAM_CHAT_ID"] = "12345"
        try:
            cfg = load_config(path)
            self.assertEqual(cfg.alerts.telegram.bot_token, "envtoken")
            self.assertEqual(cfg.alerts.telegram.chat_id, "12345")
        finally:
            os.environ.pop("TELEGRAM_BOT_TOKEN", None)
            os.environ.pop("TELEGRAM_CHAT_ID", None)

    def test_default_critical_types(self) -> None:
        path = self._write("domains: []\n")
        cfg = load_config(path)
        self.assertIn("NS", cfg.critical_types)
        self.assertIn("CAA", cfg.critical_types)


if __name__ == "__main__":
    unittest.main()
