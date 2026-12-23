"""PostgreSQL repository for L10.4 shadow trades (paper_shadow_trades table).

The caller owns the connection and the transaction. Methods do not commit,
so tests can roll back without leaving rows behind.
"""

from __future__ import annotations

from datetime import date

import psycopg

from src.paper_trading.errors import PaperTradingPersistenceError
from src.paper_trading.models import UNIT_INDEX_POINTS, PaperTradeResult

_INSERT_SHADOW_TRADE = """
INSERT INTO paper_shadow_trades (
    signal_id, symbol, session_date, direction, signal_time, entry_time,
    entry_price, stop_price, target_price, exit_time, exit_price, exit_reason,
    gross_points, cost_points, net_points, same_bar_conflict, unit
) VALUES (
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s
)
ON CONFLICT (signal_id) DO NOTHING
RETURNING trade_id
"""

_SELECT_SESSION = """
SELECT signal_id, symbol, session_date, direction, signal_time, entry_time,
       entry_price, stop_price, target_price, exit_time, exit_price, exit_reason,
       gross_points, cost_points, net_points, same_bar_conflict, unit
FROM paper_shadow_trades
WHERE session_date = %s
ORDER BY entry_time ASC
"""


class PostgresPaperTradeRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def record_result(self, result: PaperTradeResult) -> bool:
        """Insert one closed shadow trade. Return False if this signal_id was already stored."""
        return self.record_result_id(result) is not None

    def record_result_id(self, result: PaperTradeResult) -> int | None:
        """Insert one closed shadow trade and return its trade_id, or None if already stored."""
        if result.unit != UNIT_INDEX_POINTS:
            raise PaperTradingPersistenceError("shadow trades must be stored in INDEX_POINTS")
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    _INSERT_SHADOW_TRADE,
                    (
                        result.signal_id,
                        result.symbol,
                        result.session_date,
                        result.direction,
                        result.signal_time,
                        result.entry_time,
                        result.entry_price,
                        result.stop_price,
                        result.target_price,
                        result.exit_time,
                        result.exit_price,
                        result.exit_reason,
                        result.gross_points,
                        result.cost_points,
                        result.net_points,
                        result.same_bar_conflict,
                        result.unit,
                    ),
                )
                row = cursor.fetchone()
                return row[0] if row is not None else None
        except psycopg.Error as exc:
            raise PaperTradingPersistenceError(f"failed to record shadow trade: {exc}") from exc

    def list_session_results(self, session_date: date) -> list[PaperTradeResult]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(_SELECT_SESSION, (session_date,))
                rows = cursor.fetchall()
        except psycopg.Error as exc:
            raise PaperTradingPersistenceError(f"failed to read shadow trades: {exc}") from exc
        return [
            PaperTradeResult(
                signal_id=row[0],
                symbol=row[1],
                session_date=row[2],
                direction=row[3],
                signal_time=row[4],
                entry_time=row[5],
                entry_price=row[6],
                stop_price=row[7],
                target_price=row[8],
                exit_time=row[9],
                exit_price=row[10],
                exit_reason=row[11],
                gross_points=row[12],
                cost_points=row[13],
                net_points=row[14],
                same_bar_conflict=row[15],
                unit=row[16],
            )
            for row in rows
        ]
