"""Hyperliquid trading fees and the cost of one round trip of the carry trade.

Fee rates are the base rates (tier 0, under $5M of 14-day volume) from the
Hyperliquid docs, read on 28 Nov 2026:
https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees

A rate is a fraction of the traded value: 0.00045 means 0.045%.
Slippage is NOT from the docs. It is an assumption that the caller passes in.
"""

PERP_TAKER_FEE = 0.00045
PERP_MAKER_FEE = 0.00015
SPOT_TAKER_FEE = 0.00070
SPOT_MAKER_FEE = 0.00040

# Open: buy the coin, short the perp. Close: sell the coin, buy back the perp.
TRADES_PER_ROUND_TRIP = 4


def fee_per_round_trip(taker: bool = True) -> float:
    """Fees for opening and closing both legs, as a fraction of notional."""
    spot_fee = SPOT_TAKER_FEE if taker else SPOT_MAKER_FEE
    perp_fee = PERP_TAKER_FEE if taker else PERP_MAKER_FEE
    return 2 * (spot_fee + perp_fee)


def slippage_per_round_trip(slippage_bps: float) -> float:
    """Slippage for all 4 trades. 1 basis point (bps) = 0.01% = 0.0001."""
    return TRADES_PER_ROUND_TRIP * slippage_bps / 10_000


def round_trip_cost(slippage_bps: float, taker: bool = True) -> float:
    """Total cost of one round trip, as a fraction of notional."""
    return fee_per_round_trip(taker) + slippage_per_round_trip(slippage_bps)