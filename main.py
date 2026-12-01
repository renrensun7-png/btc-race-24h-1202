"""BTC 24-hour race bot (make.fun btc-race-24h-20261201-1800).

Strategy: a large core long position plus a wide swing grid, built for
the race's own rules (agent-fun/bars-replay/v1, 1-minute cbBTC bars,
orders fill at the next bar's open, 4 bps fee + 2 bps slippage + pool
impact, $1,000 paper, long only, at least 1 trade and max drawdown 25%
on the 24-hour race window, dev-window net PnL above $0 to qualify).

  - Core: buy 95% of cash on the first bar and hold it. One-minute bars
    of BTC are close to a random walk with tiny drift, so no 1-minute
    signal earns its round-trip cost on its own; the core simply rides
    the drift instead of churning on noise. This dev window drifts
    +287 bps over 24 hours, and the core is what banks most of it.
    A one-time check after entry tops the core up if the first buy
    only partly filled, so the race never runs underweight by accident.
  - Swing grid: the remaining cash plus the proceeds of grid sells trade
    $400 slices on a wide 120 bps price grid. The grid level is the
    close of the last grid trade. A close 120 bps above the level sells
    one slice, a close 120 bps below it buys one back, with at most 3
    slices out in either direction. The dev window's 1-minute noise is
    only ~7 bps, so a tight grid just pays the ~13 bps round-trip cost
    over and over; the real moves are the multi-hour swings of
    +/-120 bps or more per 4-hour block, and a 120 bps step banks those
    instead. A $400 slice makes each caught swing worth having while
    keeping at most $400 of fresh cash at risk per leg.
  - No trade-count guard: the 24-hour race needs only 1 filled trade
    (the 4-hour race needed 20, which is what its guard was for), and
    forcing trades in a fixed early window loses money, so the guard is
    gone entirely.

Local validation (exact fill-math simulator, then the official kit
grade): dev-window net PnL about +$23.32 on this competition's dev
data, +$7.81 on the previous 24-hour race's dev window and +$8.03 on
the 4-hour race's dev window, with max drawdown about 1.7% and only 6
trades. The wide grid is a broad plateau, not a knife-edge fit: every
nearby setting (core 85-95, grid 120, slice 300-400) is positive on all
three windows, with the worst window still above +$5.

All decisions are pure functions of the bars and fills seen so far: no
clock, no network, no randomness, no files. The same bars always give
the same orders. Amounts are integers in quote units (1 USDC = 1,000,000).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# Grid step in basis points: sell a slice G bps above the level, buy one
# back G bps below it. A $400 round trip costs about 13 bps (4 fee + 2
# slippage + ~1 impact each way); G = 120 bps clears that many times over
# and matches the multi-hour swings in the data instead of the 1-minute
# noise (about 7 bps), which a tight grid just churns on.
GRID_BPS = 120
# Size of one grid slice, in quote units ($400).
SLICE = 400_000_000
# Core position: share of starting cash bought on the first bar.
CORE_PCT = 95
# Grid band: at most this many slices out in either direction.
MAX_OUT = 3
# Slippage cap on every order, 1% past the close it was decided on.
MAX_SLIPPAGE_BPS = 100

closes = []
level = None
entered = False
sold = 0
bought = 0
fills_seen = 0
# Notional (quote units) the core buy was sent for, and whether the
# one-time landing check has run. If the first buy only partly fills,
# the check tops the core up once toward the target.
core_target = 0
core_checked = False


def slice_qty(state, close):
    """Smallest qty worth at least $400 at this close (ceil, not floor: a
    floored qty is worth just under $400 and the engine rejects it)."""
    held = state.positions.get(SYMBOL)
    qty = held.qty if held is not None else 0
    q = (SLICE * 10**7 + close - 1) // close
    return min(qty, q)


def on_batch(state, batch):
    global level, entered, sold, bought, fills_seen, core_target, core_checked
    for fill in batch.get("fills", []):
        if fill.get("status") == "filled" and fill.get("symbol") == SYMBOL:
            fills_seen += 1
    bar = None
    for b in batch.get("bars", []):
        if b.get("symbol") == SYMBOL:
            bar = b
            break
    if bar is None:
        return []
    close = int(bar["c"])
    closes.append(close)
    held = state.positions.get(SYMBOL)
    qty = held.qty if held is not None else 0

    if not entered:
        if qty == 0 and fills_seen == 0:
            # No position and nothing ever filled: (re)send the core entry.
            # The first send fills at the next bar's open; if it were ever
            # rejected, this resends it instead of leaving the bot in cash.
            level = close
            core_target = state.cash * CORE_PCT // 100
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": core_target,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        entered = True
    if level is None:
        level = close
        return []

    if not core_checked:
        # One-time check that the core actually landed. If the first buy
        # only partly filled, the position is worth far less than the
        # notional sent; top it up once toward the target instead of
        # running the race underweight. On a normal full fill this never
        # fires: the position is worth about core_target at entry.
        core_checked = True
        if core_target > 0 and state.cash > 0:
            core_value = qty * close // 10**7
            if 0 < core_value < core_target * 80 // 100:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": min(core_target - core_value, state.cash),
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    order = None
    if close >= level * (10000 + GRID_BPS) // 10000 and sold < MAX_OUT and qty > 0:
        q = slice_qty(state, close)
        if q == qty or q * close // 10**7 >= SLICE:
            sold += 1
            bought = max(0, bought - 1)
            level = close
            order = {"side": "sell", "symbol": SYMBOL, "qty": q,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}
    elif close <= level * (10000 - GRID_BPS) // 10000 and bought < MAX_OUT \
            and state.cash >= SLICE:
        bought += 1
        sold = max(0, sold - 1)
        level = close
        order = {"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": min(SLICE, state.cash),
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}

    if order is not None:
        return [order]
    return []


makefun_bars.run(on_batch)
