# Paper trading analysis (2026-12-13)

Paper only. No real orders, no broker credentials. Numbers below are from your own paper log
(a read-only copy of worlds.db) and from backtests on real recorded 1-minute bars downloaded
from Yahoo (SPY and QQQ, 2026-11-16 to 2026-12-11, 19 trading days).

## 1. What your bots actually did (paper log, 129 trades, 2026-12-07 to 12-11)

Total: -$45.16 on $10,000 simulated per bot. Fees recorded: $0 (commission-free, like Alpaca);
slippage of 2 bps per fill is already in the fill prices.

| Bot | Trades | Win % | P&L |
|---|---|---|---|
| SPY RSI2 | 18 | 28 | -11.04 |
| QQQ TREND | 28 | 29 | -9.29 |
| QQQ BANDS | 9 | 22 | -5.63 |
| QQQ SUPER | 10 | 30 | -4.59 |
| QQQ (ema) | 21 | 48 | -3.49 |
| QQQ FADE | 11 | 45 | -3.33 |
| SPY MACD | 8 | 38 | -2.89 |
| QQQ OG (vwap) | 6 | 33 | -2.29 |
| SPY LAST 30 | 3 | 0 | -2.16 |
| SPY VWAP | 13 | 46 | -1.46 |
| SPY ORB | 2 | 100 | +1.01 |

No trades: QQQ SQUEEZE, SPY GAP, SPY NOISE, QQQ NOISE, QQQ ORB5.

### Why they lose
- **Every bot trades 1-minute bars.** "Stop loss" is the most common exit for 9 of the 11 bots
  that traded: the stops sit inside normal 1-minute noise, so they get hit before the idea plays out.
- **Losers are as big as winners or bigger** while fewer than half the trades win (SPY RSI2: average
  win +$0.32, average loss -$0.97). That loses money whatever the entry rule.
- **Too many trades** for the edge they have; each one pays the spread.
- **Long only in a falling market**: over the exam days simply holding SPY lost ~$378 and QQQ
  ~$349 per $10,000. Bots that can't short only sit out or get stopped.
- Costs are modelled the same way live and in the backtests: 2 bps slippage per fill, no
  commission. (An earlier draft of this note said live fills had no slippage; that was wrong.)

## 2. The honest exam (Stock World > Lab, the same test as the "Run the exam" button)

Settings are picked on the older ~65% of days only. The bot then trades the newest ~35% once
(days it never saw), with slippage. It passes only if it **made money, made at least 3 trades,
beat simply holding the stock, and beat an average of 12 coin-flip bots** run through the same costs.

Your last exam (before this work): 1 of 16 passed (QQQ SQUEEZE).

## 3. Research: every bot x bar length x change (src/worlds/research.py)

Each of 16 bots was run through the exam on 1- and 5-minute bars, three ways: as it is, allowed to
short, and with a bigger profit target (2.5R). 96 exams, 6 minutes.

Sum of exam P&L over all 16 bots, per setup:

| Bars | As is | Can short | Bigger target |
|---|---|---|---|
| 1 minute (what they run now) | -78.79 (1 pass) | -88.50 (1 pass) | -95.58 (1 pass) |
| 5 minutes | -57.26 (1 pass) | **-8.05 (3 pass)** | -62.58 (1 pass) |

What passed the exam (on days the settings never saw):

| Bot | Bars | Change | Exam P&L | Trades | Win % | Max DD | Coin flip |
|---|---|---|---|---|---|---|---|
| SPY MACD | 5m | can short | +10.01 | 6 | 67 | 5.27 | -2.70 |
| SPY ORB | 5m | can short | +7.57 | 4 | 50 | 7.97 | -2.70 |
| QQQ (ema) | 5m | as is | +5.24 | 4 | 50 | 4.04 | -4.69 |
| SPY RSI2 | 5m | can short | +2.19 | 10 | 60 | 6.13 | -2.97 |
| QQQ SQUEEZE | 1m | can short | +1.37 | 8 | 75 | 3.29 | -5.88 |

The settings that passed all use wider stops (2-3 ATR) and trails (4 ATR) than the 1.5 ATR default.

### What this means, honestly
- The clearest finding is structural: **5-minute bars + allowed to short** cut the team's exam loss
  from about -$79 to -$8. That is consistent with the diagnosis (stops in 1-minute noise; long-only
  in a falling market).
- **The evidence is thin.** The exam covers ~7 trading days and 3-10 trades per bot. A pass is "not
  disproven", not a promise. Profits are a few dollars per $10,000.
- 11 of 16 bots have **no** setup that passed. They should stay off auto-trade until one does.
- No AI/ML strategy was added: nothing showed that a model would beat these simpler rules, and with
  19 days of data a model would mostly learn noise. The research pipeline is where one would be
  tested first.

## 4. What changed in JARVIS
- **Lab > Research** runs this study on fresh history whenever you press it.
- **Apply** on a bot puts a change that passed onto that bot (bar length, shorting, stop/trail).
  A bot without a passing change is refused: nothing is applied on training-day results.
- **Nothing was changed on your real bots while you were away.** Press Research, then Apply for the
  bots you want. Everything stays paper.

## 5. Next steps
- Re-run Research weekly; promote a change only if it passes again on new days (walk-forward).
- Trade caps already exist per risk profile (low: 3 a day, medium: 6, high: 10); the 1-minute
  bots hit them by trading noise, which 5-minute bars reduce.
