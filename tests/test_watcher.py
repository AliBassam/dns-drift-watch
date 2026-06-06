"""Test watcher seed behavior with monkey-patched resolver."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from dns_drift_watch.config import (
    AlertCfg,
    Config,
    DomainCfg,
    StdoutCfg,
    TelegramCfg,
    WebhookCfg,
)
from dns_drift_watch.storage import Store
from dns_drift_watch.watcher import run_once


class WatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = self.tmp.name
        self.store = Store(self.db)
        self.cfg = Config(
            interval_seconds=60,
            domains=[DomainCfg(name="ex.com", types=["A"], authoritative=False)],
            alerts=AlertCfg(
                telegram=TelegramCfg(),
                webhook=WebhookCfg(),
                stdout=StdoutCfg(enabled=False),
            ),
        )

    def tearDown(self) -> None:
        try:
            os.unlink(self.db)
        except OSError:
            pass

    def test_first_pass_seeds_silently_then_drift_fires(self) -> None:
        with mock.patch(
            "dns_drift_watch.watcher.query_records",
            return_value=(["1.1.1.1"], None),
        ):
            n = run_once(self.cfg, self.store)
            self.assertEqual(n, 0)  # first observation, no alert

        # state populated
        self.assertEqual(self.store.current_values("ex.com", "A"), {"1.1.1.1"})

        # next observation differs — should drift
        with mock.patch(
            "dns_drift_watch.watcher.query_records",
            return_value=(["9.9.9.9"], None),
        ):
            n = run_once(self.cfg, self.store)
            self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()
