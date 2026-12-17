import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/market-data"))
import strategy_replay as replay


class ReplayTests(unittest.TestCase):
    @patch("strategy_replay.closed_round_trips")
    def test_overlap_and_first_confirmation(self, closed):
        trade = dict(isCurrentRule=True, matchedEntry=True, market="美股",
                     entryUpdatedAt="2026-08-10T15:00", updated_at="2026-08-10T16:00",
                     entry_price="102", current_price="100")
        a, b = [dict(trade, symbol=s) for s in "AB"]
        closed.return_value = [b, a]
        sectors = {("美股", s): "设备/检测" for s in "AB"}
        rows = [dict(a, updated_at="2026-08-10T14:30", entry_status="等待", risk_note="连续确认"),
                dict(a, updated_at=trade["entryUpdatedAt"], entry_status="模拟买入")]
        self.assertEqual(replay.replay(rows, sectors, cap=True), [a])
        self.assertEqual(replay.replay(rows, sectors, chase=True), [b])
        self.assertLess(replay.snapshot_pnl(a), 0)
