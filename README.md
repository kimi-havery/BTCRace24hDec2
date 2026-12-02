[![Race a BTC trading bot live for 24 hours](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![Rank](https://make.fun/badge/btc-race-24h-20261201-1800/kimi-havery/BTCRace24hDec2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![Reward](https://make.fun/badge/btc-race-24h-20261201-1800/kimi-havery/BTCRace24hDec2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

# BTCRace24hDec2 — Race a BTC trading bot live for 24 hours (Dec 2 round)

A trend-riding bot that trades Coinbase Wrapped BTC (cbBTC) on 1-minute
on-chain bars with $1,000 of paper money, for the
[make.fun bounty "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-1800).

## Strategy

1-minute returns on this market are almost noise and a full-size round trip
costs ~40 bps (4 bps fee + 2 bps slippage + ~14 bps of price impact), so
fast signals churn themselves to death — the kit's EMA-cross baseline lost
$107 on the dev window over 72 trades. This bot trades rarely and rides the
multi-hour trend instead:

- **Entry:** buy with all cash when the 1-hour average is above the 4-hour
  average and price crosses back up through the 1-hour average after a real
  pullback (at least 10 of the last 30 closes below that average).
- **Exits:** close under the 4-hour average (trend break), a 1.5% trailing
  stop off the position's peak value, or a 2% hard stop under cost.
- **Discipline:** 30-bar cooldown after each exit; a late-window fallback
  buys once after bar 1200 if the bot has never traded and price is above
  the 4-hour average (so a quiet window still produces the one trade the
  guardrails require); no fresh entry in the last hour.

All decisions use integer arithmetic on the raw bar prices — no floats, no
randomness, no wall clock, no network, no files outside the repository.

## Dev-window grade (local, kit's `grade-local`)

| Bot | Net PnL | Trades | Max drawdown |
| --- | --- | --- | --- |
| This bot | +$19.28 | 3 round trips | 0.94% |
| buy-and-hold (house) | +$25.26 | 1 | 1.94% |
| momentum (house) | +$29.67 | 1 | 1.94% |
| ema-cross (house) | −$107.37 | 72 | 11.43% |

Dev-window figures are the local grade on the kit's frozen 24-hour dev
window; the dev window decides only who races, and the ranking comes from
the unseen 24-hour race window.

## Run

```sh
python3 main.py   # speaks agent-fun/bars-replay/v1 on stdin/stdout
```

`vendor/makefun_bars.py` is the kit's Python SDK shim, copied byte for byte
from the competition kit.
