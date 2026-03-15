import tempfile
import unittest
from pathlib import Path

from exception_pr_service.state import StateStore


class StateStoreTests(unittest.TestCase):
    def test_dedupe_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            store = StateStore(path)
            fingerprint = "abc"

            self.assertTrue(store.should_process(fingerprint, dedupe_window_seconds=3600))
            store.mark_processed(fingerprint)
            store.persist()

            reloaded = StateStore(path)
            self.assertFalse(reloaded.should_process(fingerprint, dedupe_window_seconds=3600))


if __name__ == "__main__":
    unittest.main()
