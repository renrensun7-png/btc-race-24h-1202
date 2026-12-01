# btc-race-24h-1202

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/renrensun7-png/btc-race-24h-1202/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/renrensun7-png/btc-race-24h-1202/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A trading bot for the make.fun bounty [Race a BTC trading bot live for 24 hours](https://make.fun/bounty/btc-race-24h-20261201-1800): it trades Coinbase Wrapped BTC (cbBTC) against USDC, one 1-minute bar at a time, with $1,000 of paper money. Orders fill at the next bar's open (60 s latency), 4 bps fee + 2 bps slippage + pool price impact, long only.

## How it works

One-minute BTC bars are close to a random walk, so no 1-minute signal earns its round-trip cost on its own. The bot therefore keeps it simple:

- **Core:** buys 95% of cash on the first bar and holds it, riding the drift instead of churning on noise. This dev window drifts +287 bps over 24 hours, and the core is what banks most of it.
- **Swing grid:** the remaining cash plus grid-sell proceeds trade $400 slices on a wide 120 bps price grid — sell a slice 120 bps above the last grid trade, buy it back 120 bps below — with at most 3 slices out in either direction. One-minute noise is only ~7 bps, so a tight grid just pays the ~13 bps round-trip cost over and over; the real moves are the multi-hour swings of ±120 bps or more, and a 120 bps step banks those instead.
- **No trade-count guard:** the 24-hour race window needs only 1 filled trade, and forcing trades in a fixed early window loses money, so there is no guard.

Everything is a pure function of the bars and fills seen so far: no clock, no network, no randomness, no files. The same bars always give the same orders.

## Local grade (official kit, dev window)

```
net PnL   +23.321391 USDC (dev gate: above $0)
trading   6 trades, 0 rejected, max drawdown 0.0167, guardrails met
fees      $1.089551; at 2x fees net PnL +$22.218456
```

Deterministic: two independent grade-local runs plus an L1 regrade reproduced the action log byte for byte (action_log_sha256 85c9bbf997962930e1ec7d8f308ba384ed59cb3b49022dce02c22704fae077d2). The same settings score +$7.81 on the previous 24-hour race's dev window and +$8.03 on the 4-hour race's dev window, so the wide swing grid is a broad plateau, not a fit to one window.

## Run

`main.py` (Python 3.13, standard library only) speaks `agent-fun/bars-replay/v1` on stdin/stdout; `vendor/makefun_bars.py` is the kit's protocol shim, copied byte for byte.
