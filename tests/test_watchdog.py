import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/market-data"))
import watchdog


class HeartbeatTests(unittest.TestCase):
    def test_session_boundaries(self):
        for hour, minute, expected in [(2, 14, []), (2, 15, ["a_share"]), (4, 30, []),
                                       (5, 44, []), (5, 45, ["a_share"]), (15, 15, ["us_stock"])]:
            now = datetime(2026, 12, 17, hour, minute, tzinfo=timezone.utc)
            self.assertEqual([r[0] for r in watchdog.overdue(now, {})], expected)
        state = {"heartbeat": {"us_stock": "2026-12-17T15:00:00+00:00"}}
        self.assertEqual(list(watchdog.overdue(now, state)), [])

    @patch.dict("os.environ", SERVERCHAN_SENDKEY="test")
    @patch("watchdog.send")
    @patch("watchdog.subprocess.run")
    def test_retry_notification_without_second_dispatch(self, run, send):
        with tempfile.TemporaryDirectory() as tmp, patch.object(watchdog, "STATE_PATH", Path(tmp)/"empty"):
            cache = Path(tmp)/"cache.json"
            now = datetime(2026, 12, 17, 16, tzinfo=timezone.utc)
            send.side_effect = [RuntimeError(), None]
            with self.assertRaises(RuntimeError):
                watchdog.check(now, cache)
            watchdog.check(now, cache)
            watchdog.check(now, cache)
            run.assert_called_once()
            self.assertEqual(send.call_count, 2)
