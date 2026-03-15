import unittest

from exception_pr_service.detector import extract_exception_events
from exception_pr_service.loki import LogEntry


class DetectorTests(unittest.TestCase):
    def test_extracts_exception_event_and_service(self) -> None:
        entries = [
            LogEntry(
                timestamp_ns=1,
                line="Traceback (most recent call last)\\nValueError: invalid input",
                labels={"service": "payments-api"},
            )
        ]

        events = extract_exception_events(entries)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].service, "payments-api")
        self.assertIn("ValueError", events[0].message)
        self.assertTrue(events[0].fingerprint)

    def test_ignores_non_exception_logs(self) -> None:
        entries = [LogEntry(timestamp_ns=1, line="request finished in 20ms", labels={"service": "x"})]
        self.assertEqual(extract_exception_events(entries), [])


if __name__ == "__main__":
    unittest.main()
