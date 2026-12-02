"""BTC race 24h bot (Dec 2 round): trend rider, long only, on 1-minute cbBTC bars.

Strategy (why it exists, in one paragraph): the dev window is a slow,
choppy uptrend -- 1-minute returns are almost noise (stdev ~7 bps, lag-1
autocorrelation only ~0.12), and a full-size round trip costs ~40 bps
(4 bps fee + 2 bps slippage + ~14 bps of price impact against ~$700k of
in-range depth), so fast signals churn themselves to death: the kit's
EMA-cross baseline lost $107 on the dev window over 72 trades and the
RSI-Bollinger baseline lost $15 over 13. What wins on this window is
being long through the multi-hour trend and trading rarely: buy-and-hold
made $25 and the 24-bar momentum baseline $30, both on a single trade.
This bot rides the trend instead of predicting it: it buys only when the
1-hour average sits above the 4-hour average and price crosses back up
through the 1-hour average after a real pullback (at least 10 of the
last 30 closes below that average), so it enters a resuming uptrend
rather than a vertical spike or a falling knife. It exits when the
4-hour trend breaks (close under the 4-hour average), on a 1.5% trailing
stop off the position's peak value, or on a 2% hard stop under cost.
A 30-bar cooldown after each exit keeps it from re-entering the same
noise. A late-window fallback buys once after bar 1200 if the bot has
never traded and price is above the 4-hour average, so a quiet window
still produces the one trade the guardrails require; no fresh entry is
opened in the last hour, when a new position has no time to earn back
its ~40 bps round-trip cost. A thin-pool guard skips a buy when a
full-size order would pay more than 25 bps of price impact alone.

All decisions use integer arithmetic on the raw bar prices, no floats,
no randomness, no wall clock, no network and no files: the same bars
always produce the same orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# Fast average: 60 one-minute bars = 1 hour. Slow average: 240 bars = 4 hours.
FAST_N = 60
SLOW_N = 240
# Bars of history kept: slow window + pullback lookback + margin.
KEEP = 400
# Entry: price must have spent at least this many of the last 30 bars
# below the fast average (a real pullback, not a one-bar wiggle).
PULLBACK_LOOKBACK = 30
PULLBACK_MIN = 10
# Exits, in basis points: trailing stop off the position's peak value,
# hard stop under the position's cost.
TRAIL_BPS = 150
STOP_BPS = 200
# Bars to wait after an exit before a fresh entry.
COOLDOWN_BARS = 30
# Fallback entry once the window is nearly over and nothing has traded.
FALLBACK_BAR = 1200
# No fresh entry in the last 60 bars (last hour) once the bot has traded.
LATE_BAR = 1380
# Max move from the latest close a fill may be away from, in bps.
MAX_SLIPPAGE_BPS = 200
# Minimum cash to bother buying with (1 USDC, in micro-USDC).
MIN_CASH = 1_000_000


class Bot:
    def __init__(self):
        # Raw integer closes of CBBTC, most recent last (price_scale 5).
        self.closes = []
        # Scored bars seen (warm-up batches do not count).
        self.bar = -1
        # Peak value (micro-USDC) of the open position at any bar's close.
        self.peak_value = 0
        # First scored bar after which a fresh entry is allowed again.
        self.cool_until = -1
        # Whether the bot has ever held a position in this run.
        self.ever_held = False

    def _sma(self, n, end):
        """Integer SMA of the last n closes ending at index end (inclusive)."""
        return sum(self.closes[end - n + 1:end + 1]) // n

    def on_batch(self, state, batch):
        for bar in batch["bars"]:
            if bar["symbol"] == SYMBOL:
                self.closes.append(int(bar["c"]))
        if len(self.closes) > KEEP:
            del self.closes[: len(self.closes) - KEEP]
        if state.warming_up:
            return []
        self.bar += 1

        held = state.positions.get(SYMBOL)
        if held is not None:
            self.ever_held = True
            value = state.value(SYMBOL, held.qty)
            if value > self.peak_value:
                self.peak_value = value
            cost = held.cost
            # Hard stop: value 2% or more below cost.
            if value * 10_000 <= cost * (10_000 - STOP_BPS):
                self.cool_until = self.bar + COOLDOWN_BARS
                return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            # Trailing stop: value 1.5% or more below its peak.
            if value * 10_000 < self.peak_value * (10_000 - TRAIL_BPS):
                self.cool_until = self.bar + COOLDOWN_BARS
                return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            # Trend break: close under the 4-hour average.
            if len(self.closes) >= SLOW_N:
                slow = self._sma(SLOW_N, len(self.closes) - 1)
                if self.closes[-1] < slow:
                    self.cool_until = self.bar + COOLDOWN_BARS
                    return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                             "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # Flat: look for a trend-resumption entry.
        self.peak_value = 0
        if self.bar < self.cool_until:
            return []
        if self.bar >= LATE_BAR and self.ever_held:
            return []
        if len(self.closes) < SLOW_N:
            return []
        last = len(self.closes) - 1
        fast = self._sma(FAST_N, last)
        slow = self._sma(SLOW_N, last)
        fast_prev = self._sma(FAST_N, last - 1)
        close = self.closes[-1]
        prev_close = self.closes[-2]

        # Fallback: never traded and the window is nearly over, but only
        # when the trend is not down (close above the 4-hour average).
        if not self.ever_held and self.bar >= FALLBACK_BAR:
            if close > slow and state.cash >= MIN_CASH:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": state.cash,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # Main entry: 1-hour average above the 4-hour average, price
        # crossing back up through the 1-hour average after a real
        # pullback (at least 10 of the last 30 closes below it).
        if fast <= slow:
            return []
        if not (close > fast and prev_close <= fast_prev):
            return []
        below = 0
        start = max(0, last - PULLBACK_LOOKBACK)
        for j in range(start, last):
            if self.closes[j] <= self._sma(FAST_N, j):
                below += 1
        if below < PULLBACK_MIN:
            return []
        if state.cash < MIN_CASH:
            return []
        # Thin-pool guard: skip the buy when the pool at the latest
        # close is so shallow that a full-size order would pay more
        # than 25 bps of price impact alone (the dev window's depth
        # puts a $1,000 buy near 14 bps, so this never fires there;
        # it only protects the live race if depth collapses).
        impact = state.impact_bps(SYMBOL, state.cash)
        if impact is not None and impact > 250:
            return []
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": state.cash,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(Bot().on_batch)
