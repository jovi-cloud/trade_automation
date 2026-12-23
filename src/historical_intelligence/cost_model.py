"""Owner-approved trading cost model for historical outcome research (versioned adapter).

Approved on 2026-12-21 (M3.2 owner instruction), applied per completed trade:

* Slippage: 0.1 % of traded order value per execution side, applied separately to entry and exit.
* Transaction cost per order: max(INR 20, 0.01 % of order value), applied separately to entry and exit.
* Total transaction cost = entry order cost + exit order cost.
* Total slippage = entry slippage + exit slippage.
* Net P&L = gross P&L - total transaction cost - total slippage.

The INR 20 minimum makes cost depend on the order value, so the model needs an explicit order value.
The entry order value is a declared parameter (`order_value_inr`); the quantity is
order_value / entry price (fractional units, because the research instrument is the NIFTY 50 index
itself, which is not directly tradable). The exit order value is quantity x exit price.

Net return % = net P&L / entry order value x 100. This adapter replaces the M3.1 flat
`cost_bps` / `slippage_bps` representation (which cannot express a per-order minimum).

Results computed with this model are UNDERLYING-INDEX research results. They are not option
contract prices, spreads, fills or realised NIFTY options strategy returns.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .models import HistoricalLabError

COST_MODEL_VERSION = "owner-approved-costs.2026-12-21.v1"
RESULT_BASIS = "UNDERLYING_INDEX_RESEARCH"


@dataclass(frozen=True)
class TradeCost:
    quantity: float
    entry_value: float
    exit_value: float
    gross_pnl: float
    entry_transaction_cost: float
    exit_transaction_cost: float
    entry_slippage: float
    exit_slippage: float
    total_transaction_cost: float
    total_slippage: float
    net_pnl: float
    gross_return_pct: float
    net_return_pct: float


@dataclass(frozen=True)
class ApprovedCostModel:
    order_value_inr: float
    order_value_basis: str
    slippage_pct_per_side: float = 0.1
    transaction_pct_per_order: float = 0.01
    transaction_min_inr_per_order: float = 20.0
    version: str = COST_MODEL_VERSION
    approval_reference: str = "Owner instruction 2026-12-21 (QORVEX M3.2): approved cost model"
    result_basis: str = RESULT_BASIS

    def validate(self) -> None:
        if not self.order_value_inr or self.order_value_inr <= 0:
            raise HistoricalLabError("order value must be a positive INR amount")
        if not self.order_value_basis.strip():
            raise HistoricalLabError("the order value basis must be documented")
        if min(self.slippage_pct_per_side, self.transaction_pct_per_order, self.transaction_min_inr_per_order) < 0:
            raise HistoricalLabError("cost parameters must be non-negative")

    def order_cost(self, order_value: float) -> float:
        return max(self.transaction_min_inr_per_order, self.transaction_pct_per_order / 100.0 * order_value)

    def slippage(self, order_value: float) -> float:
        return self.slippage_pct_per_side / 100.0 * order_value

    def trade(self, entry_price: float, exit_price: float, direction: int) -> TradeCost:
        if entry_price <= 0 or exit_price <= 0:
            raise HistoricalLabError("prices must be positive")
        if direction not in (1, -1):
            raise HistoricalLabError("direction must be +1 or -1")
        qty = self.order_value_inr / entry_price
        entry_value = self.order_value_inr
        exit_value = qty * exit_price
        gross = direction * qty * (exit_price - entry_price)
        e_cost, x_cost = self.order_cost(entry_value), self.order_cost(exit_value)
        e_slip, x_slip = self.slippage(entry_value), self.slippage(exit_value)
        net = gross - (e_cost + x_cost) - (e_slip + x_slip)
        return TradeCost(qty, entry_value, exit_value, gross, e_cost, x_cost, e_slip, x_slip, e_cost + x_cost,
                         e_slip + x_slip, net, gross / entry_value * 100.0, net / entry_value * 100.0)

    def net_return_pct(self, entry_price: float, exit_price: float, direction: int) -> float:
        return self.trade(entry_price, exit_price, direction).net_return_pct

    def describe(self) -> dict[str, Any]:
        d = asdict(self)
        d["formulae"] = {
            "quantity": "order_value_inr / entry_price (fractional index units)",
            "entry_transaction_cost": "max(transaction_min_inr_per_order, transaction_pct_per_order% x entry value)",
            "exit_transaction_cost": "max(transaction_min_inr_per_order, transaction_pct_per_order% x exit value)",
            "entry_slippage": "slippage_pct_per_side% x entry value",
            "exit_slippage": "slippage_pct_per_side% x exit value",
            "net_pnl": "gross_pnl - (entry+exit transaction cost) - (entry+exit slippage)",
            "net_return_pct": "net_pnl / entry value x 100",
        }
        d["round_trip_cost_pct_at_flat_exit"] = round(
            (2 * self.order_cost(self.order_value_inr) + 2 * self.slippage(self.order_value_inr))
            / self.order_value_inr * 100.0, 6)
        return d

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode("utf-8")).hexdigest()[:16]


def order_value_from_desk_config(path: Path | str) -> tuple[float, str]:
    """Read (never write) the owner-approved maximum exposure as the research order value."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    value = float(data["risk_settings"]["max_exposure"])
    profile = data.get("risk_profile_id", "unknown")
    return value, (f"owner-approved risk_settings.max_exposure = INR {value:,.0f} (risk profile {profile}); "
                   "read-only, used as the entry order value per trade")


__all__ = ["ApprovedCostModel", "COST_MODEL_VERSION", "RESULT_BASIS", "TradeCost", "order_value_from_desk_config"]
