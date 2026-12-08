"""F&O universe selection.

instruments rows store exchange, instrument_type, is_fno, and is_active.
There is no index table and NIFTY is not registered by the schema.
instrument_type is informational. An index is a scan candidate only when
it is an active NSE instrument with is_fno true and it is not the
configured benchmark symbol. Ordinary stocks stay out because is_fno is false.
"""

from dataclasses import dataclass

from src.agents.momentum.errors import ScannerError
from src.market_data.models import NSE


@dataclass(frozen=True)
class InstrumentRef:
    """The instrument fields the scanner needs. This is not a new table."""

    symbol: str
    exchange: str = NSE
    instrument_type: str = "EQUITY"
    is_fno: bool = False
    is_active: bool = True

    def __post_init__(self):
        symbol = str(self.symbol).strip().upper()
        exchange = str(self.exchange).strip().upper()
        instrument_type = str(self.instrument_type).strip().upper() or "EQUITY"
        if not symbol:
            raise ScannerError("symbol is required")
        object.__setattr__(self, "symbol", symbol)
        object.__setattr__(self, "exchange", exchange)
        object.__setattr__(self, "instrument_type", instrument_type)

    @classmethod
    def from_mapping(cls, row):
        return cls(
            symbol=row["symbol"],
            exchange=row.get("exchange", NSE),
            instrument_type=row.get("instrument_type", "EQUITY"),
            is_fno=row["is_fno"],
            is_active=row["is_active"],
        )


def select_fno_universe(instruments, benchmark_symbol):
    """Keep active NSE F&O names and leave the benchmark out of the lists."""
    benchmark = str(benchmark_symbol).strip().upper()
    selected = []
    seen = set()
    for raw in instruments:
        item = raw if isinstance(raw, InstrumentRef) else InstrumentRef.from_mapping(raw)
        if item.exchange != NSE:
            continue
        if not isinstance(item.is_active, bool) or not item.is_active:
            continue
        if not isinstance(item.is_fno, bool) or not item.is_fno:
            continue
        if item.symbol == benchmark or item.symbol in seen:
            continue
        seen.add(item.symbol)
        selected.append(item)
    return tuple(selected)
