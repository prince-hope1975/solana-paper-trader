# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-06T20:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[----------]` **0/16** liquid Solana tokens `<= -15%` below EMA50 (**0.0%** vs **45.0%** trigger)

---

## Paper Accounts (`$100` Starter vs `$2,000` Scaled)

| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `starter_100` | $100.00 | **$101.19** | $5.00 | **+1.19%** | 95.1% | 2/2 | 0 | 0.0% | $0.00 |
| `scaled_2000` | $2000.00 | **$2063.88** | $100.00 | **+3.19%** | 95.2% | 3/3 | 0 | 0.0% | $0.00 |

## Open Positions

| Account | Symbol | Entry ($) | Current ($) | Unrealized | Hard Stop ($) | Held (hrs / 72h) |
|---|---|---:|---:|---:|---:|---:|
| `starter_100` | **LINK** | $7.42131 | $7.548 | +1.71% | $6.08547 | 44.0h / 72h |
| `starter_100` | **RENDER** | $1.04525 | $1.059 | +1.32% | $0.857104 | 44.0h / 72h |
| `scaled_2000` | **LINK** | $7.4247 | $7.548 | +1.66% | $6.08825 | 44.0h / 72h |
| `scaled_2000` | **RENDER** | $1.04643 | $1.059 | +1.20% | $0.858074 | 44.0h / 72h |
| `scaled_2000` | **SOL** | $56.4311 | $61.2 | +8.45% | $46.2735 | 44.0h / 72h |

## Live Equity Curve

![Live Paper Equity Curve](reports/figures/paper_equity.svg)

## Most Oversold Liquid Solana Tokens Right Now

| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |
|---|---:|---:|---:|---:|:---:|
| **VIRTUAL** | $0.2678 | -14.99% | 3.21% | $1.65M | no |
| **BTC** | $46428.7 | -11.21% | 2.59% | $2028.53M | no |
| **PENGU** | $0.003495 | -11.01% | 2.94% | $4.40M | no |
| **RENDER** | $1.059 | -10.13% | 2.51% | $3.89M | no |
| **LINK** | $7.548 | -8.94% | 2.40% | $17.75M | no |
| **ETH** | $1431.96 | -7.12% | 2.64% | $927.93M | no |
| **BOME** | $0.000413 | -6.87% | 3.81% | $1.14M | no |
| **SOL** | $61.2 | -6.40% | 2.69% | $350.16M | no |

## Recent Closed Trades

No closed paper trades yet. Check back after the next synchronized market washout.

---
*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*
