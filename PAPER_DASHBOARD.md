# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-06T00:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[########--]` **7/20** liquid Solana tokens `<= -15%` below EMA50 (**35.0%** vs **45.0%** trigger)

---

## Paper Accounts (`$100` Starter vs `$2,000` Scaled)

| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `starter_100` | $100.00 | **$98.64** | $5.00 | **-1.36%** | 94.9% | 2/2 | 0 | 0.0% | $0.00 |
| `scaled_2000` | $2000.00 | **$2007.72** | $100.00 | **+0.39%** | 95.0% | 3/3 | 0 | 0.0% | $0.00 |

## Open Positions

| Account | Symbol | Entry ($) | Current ($) | Unrealized | Hard Stop ($) | Held (hrs / 72h) |
|---|---|---:|---:|---:|---:|---:|
| `starter_100` | **LINK** | $7.42131 | $7.439 | +0.24% | $6.08547 | 24.0h / 72h |
| `starter_100` | **RENDER** | $1.04525 | $1.017 | -2.70% | $0.857104 | 24.0h / 72h |
| `scaled_2000` | **LINK** | $7.4247 | $7.439 | +0.19% | $6.08825 | 24.0h / 72h |
| `scaled_2000` | **RENDER** | $1.04643 | $1.017 | -2.81% | $0.858074 | 24.0h / 72h |
| `scaled_2000` | **SOL** | $56.4311 | $59.19 | +4.89% | $46.2735 | 24.0h / 72h |

## Live Equity Curve

![Live Paper Equity Curve](reports/figures/paper_equity.svg)

## Most Oversold Liquid Solana Tokens Right Now

| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |
|---|---:|---:|---:|---:|:---:|
| **JTO** | $0.1558 | -23.88% | 3.52% | $1.16M | YES |
| **IO** | $0.0677 | -21.32% | 3.08% | $1.25M | YES |
| **VIRTUAL** | $0.2612 | -19.80% | 3.19% | $2.75M | YES |
| **BTC** | $44147.3 | -17.85% | 2.51% | $4576.91M | YES |
| **PENGU** | $0.003388 | -15.84% | 2.99% | $4.69M | YES |
| **RENDER** | $1.017 | -15.63% | 2.39% | $5.76M | YES |
| **PNUT** | $0.0219 | -15.55% | 3.41% | $1.07M | YES |
| **BOME** | $0.000387 | -14.60% | 3.75% | $2.40M | no |

## Recent Closed Trades

No closed paper trades yet. Check back after the next synchronized market washout.

---
*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*
