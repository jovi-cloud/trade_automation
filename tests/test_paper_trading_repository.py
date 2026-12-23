"""PostgreSQL integration test for L10.4 shadow trades.

Requires migration 006 to be applied. Everything runs inside one transaction
that is rolled back, so no rows are left behind.
"""

import unittest
import uuid
from datetime import date, datetime
from decimal import Decimal

from src.database.connection import get_connection
from src.market_data.session import IST
from src.paper_trading import PaperTradeResult, PostgresPaperTradeRepository
from src.paper_trading.models import DIRECTION_LONG, EXIT_TARGET

TEST_SESSION = date(2099, 1, 5)


def _sample(signal_id):
    t = datetime(2099, 1, 5, 9, 15, tzinfo=IST)
    return PaperTradeResult(
        signal_id=signal_id, session_date=TEST_SESSION, direction=DIRECTION_LONG,
        signal_time=t, entry_time=t, entry_price=Decimal("100"),
        stop_price=Decimal("95"), target_price=Decimal("110"), exit_time=t,
        exit_price=Decimal("110"), exit_reason=EXIT_TARGET,
        gross_points=Decimal("10"), cost_points=Decimal("2"), net_points=Decimal("8"),
        same_bar_conflict=False,
    )


class PaperTradeRepositoryTests(unittest.TestCase):
    def test_insert_is_idempotent_and_reads_back_in_points(self):
        conn = get_connection()
        try:
            repo = PostgresPaperTradeRepository(conn)
            signal_id = f"TEST:{uuid.uuid4()}"
            self.assertTrue(repo.record_result(_sample(signal_id)))
            self.assertFalse(repo.record_result(_sample(signal_id)))
            rows = [r for r in repo.list_session_results(TEST_SESSION) if r.signal_id == signal_id]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].net_points, Decimal("8"))
            self.assertEqual(rows[0].unit, "INDEX_POINTS")
        finally:
            conn.rollback()
            conn.close()


if __name__ == "__main__":
    unittest.main()
