"""Smoke tests for storage diff/snapshot semantics."""

from __future__ import annotations

import os
import tempfile
import unittest

from dns_drift_watch.storage import Store


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = self.tmp.name
        self.store = Store(self.db)

    def tearDown(self) -> None:
        try:
            os.unlink(self.db)
        except OSError:
            pass

    def test_seed_then_no_drift(self) -> None:
        added, removed = self.store.apply_snapshot("ex.com", "A", ["1.1.1.1", "2.2.2.2"])
        self.assertEqual(added, {"1.1.1.1", "2.2.2.2"})
        self.assertEqual(removed, set())

        added, removed = self.store.apply_snapshot("ex.com", "A", ["1.1.1.1", "2.2.2.2"])
        self.assertEqual(added, set())
        self.assertEqual(removed, set())

    def test_drift_detected(self) -> None:
        self.store.apply_snapshot("ex.com", "A", ["1.1.1.1"])
        added, removed = self.store.apply_snapshot("ex.com", "A", ["9.9.9.9"])
        self.assertEqual(added, {"9.9.9.9"})
        self.assertEqual(removed, {"1.1.1.1"})

        events = self.store.recent_events()
        kinds = {(e["change"], e["value"]) for e in events}
        self.assertIn(("added", "9.9.9.9"), kinds)
        self.assertIn(("removed", "1.1.1.1"), kinds)

    def test_partial_change(self) -> None:
        self.store.apply_snapshot("ex.com", "MX", ["10 mx1.ex.com.", "20 mx2.ex.com."])
        added, removed = self.store.apply_snapshot(
            "ex.com", "MX", ["10 mx1.ex.com.", "30 mx3.ex.com."]
        )
        self.assertEqual(added, {"30 mx3.ex.com."})
        self.assertEqual(removed, {"20 mx2.ex.com."})

    def test_current_values_isolated_per_domain(self) -> None:
        self.store.apply_snapshot("a.com", "A", ["1.1.1.1"])
        self.store.apply_snapshot("b.com", "A", ["2.2.2.2"])
        self.assertEqual(self.store.current_values("a.com", "A"), {"1.1.1.1"})
        self.assertEqual(self.store.current_values("b.com", "A"), {"2.2.2.2"})


if __name__ == "__main__":
    unittest.main()
