# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-06T12:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[----------]` **0/17** liquid Solana tokens `<= -15%` below EMA50 (**0.0%** vs **45.0%** trigger)

---

## Paper Accounts (`$100` Starter vs `$2,000` Scaled)

| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `starter_100` | $100.00 | **$102.43** | $5.00 | **+2.43%** | 95.1% | 2/2 | 0 | 0.0% | $0.00 |
| `scaled_2000` | $2000.00 | **$2086.42** | $100.00 | **+4.32%** | 95.2% | 3/3 | 0 | 0.0% | $0.00 |

## Open Positions

| Account | Symbol | Entry ($) | Current ($) | Unrealized | Hard Stop ($) | Held (hrs / 72h) |
|---|---|---:|---:|---:|---:|---:|
| `starter_100` | **LINK** | $7.42131 | $7.629 | +2.80% | $6.08547 | 36.0h / 72h |
| `starter_100` | **RENDER** | $1.04525 | $1.075 | +2.85% | $0.857104 | 36.0h / 72h |
| `scaled_2000` | **LINK** | $7.4247 | $7.629 | +2.75% | $6.08825 | 36.0h / 72h |
| `scaled_2000` | **RENDER** | $1.04643 | $1.075 | +2.73% | $0.858074 | 36.0h / 72h |
| `scaled_2000` | **SOL** | $56.4311 | $61.73 | +9.39% | $46.2735 | 36.0h / 72h |

## Live Equity Curve

![Live Paper Equity Curve](reports/figures/paper_equity.svg)

## Most Oversold Liquid Solana Tokens Right Now

| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |
|---|---:|---:|---:|---:|:---:|
| **VIRTUAL** | $0.2713 | -14.94% | 3.21% | $1.89M | no |
| **BTC** | $46416.9 | -12.04% | 2.59% | $2421.68M | no |
| **PENGU** | $0.003551 | -10.39% | 2.96% | $5.17M | no |
| **BOME** | $0.000401 | -10.24% | 3.79% | $1.46M | no |
| **RENDER** | $1.075 | -9.49% | 2.51% | $4.98M | no |
| **LINK** | $7.629 | -8.64% | 2.40% | $23.27M | no |
| **ETH** | $1436.38 | -7.34% | 2.63% | $1218.58M | no |
| **PUMP** | $0.002339 | -7.19% | 3.38% | $12.17M | no |

## Recent Closed Trades

No closed paper trades yet. Check back after the next synchronized market washout.

---
*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*
