"""Paper broker: simulated fills with explicit slippage and fees. The only broker in this package.

Fills are at a reference price moved against you by `slippage_bps`, plus a per-share fee with a
minimum per order. The defaults are assumptions, not a quote from any broker: change them to match
yours (Alpaca stock trades are commission-free, but spread and slippage are real).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from worlds.trading.models import Fill, Side


@dataclass(frozen=True)
class Costs:
    slippage_bps: float = 2.0  # 0.02% against you on every fill
    fee_per_share: float = 0.0
    fee_min: float = 0.0

    def fee(self, qty: int) -> float:
        return max(self.fee_min, self.fee_per_share * qty) if qty else 0.0


class PaperBroker:
    mode = "paper"

    def __init__(self, costs: Costs | None = None) -> None:
        self.costs = costs or Costs()
        self.fills: list[Fill] = []

    def fill(
        self, client_id: str, symbol: str, side: Side, qty: int, ref_price: float, ts: datetime
    ) -> Fill:
        if qty < 1:
            raise ValueError("quantity must be at least 1")
        slip = ref_price * self.costs.slippage_bps / 10_000
        price = ref_price + slip if side == "buy" else ref_price - slip
        f = Fill(client_id, symbol, side, qty, round(price, 4), self.costs.fee(qty), ts)
        self.fills.append(f)
        return f
