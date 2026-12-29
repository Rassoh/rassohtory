"""Cash accounting for one filled pair, in integer cents.

NOTE: this file sits close to the Crossed wires exercise. You may
want to finish mission_01.py before reading on.
"""


def settle_pair(buy_price: int, sell_price: int, fee: int) -> tuple[int, int]:
    """Return (fees, profit) for one share bought and sold at these prices."""
    fees = 2 * fee
    return fees, sell_price - buy_price - fees
