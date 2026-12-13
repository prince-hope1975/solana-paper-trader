# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-13T08:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[##--------]` **1/13** liquid Solana tokens `<= -15%` below EMA50 (**7.7%** vs **45.0%** trigger)

---

## Paper Accounts (`$100` Starter vs `$2,000` Scaled)

| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `starter_100` | $100.00 | **$100.99** | $100.99 | **+0.99%** | 0.0% | 0/2 | 2 | 50.0% | $0.99 |
| `scaled_2000` | $2000.00 | **$2036.75** | $2036.75 | **+1.84%** | 0.0% | 0/3 | 3 | 66.7% | $22.56 |

## Open Positions

No open positions. Capital is sitting safely in USDC cash waiting for the next synchronized ecosystem washout.

## Live Equity Curve

![Live Paper Equity Curve](reports/figures/paper_equity.svg)

## Most Oversold Liquid Solana Tokens Right Now

| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |
|---|---:|---:|---:|---:|:---:|
| **ACT** | $0.00884 | -19.74% | 4.57% | $1.93M | YES |
| **PENGU** | $0.003238 | -5.41% | 1.62% | $1.39M | no |
| **RAY** | $1.1104 | -5.20% | 1.39% | $1.13M | no |
| **SOL** | $57.48 | -4.34% | 1.48% | $124.83M | no |
| **LINK** | $7.217 | -3.58% | 1.45% | $6.88M | no |
| **RENDER** | $1.058 | -3.43% | 1.18% | $1.39M | no |
| **AUDIO** | $0.00834 | -2.85% | 0.99% | $1.01M | no |
| **BTC** | $47682.1 | -2.05% | 1.47% | $757.25M | no |

## Recent Closed Trades

| Exit UTC | Account | Symbol | Hold | Entry ($) | Exit ($) | Net PnL ($) | Return | Reason |
|---|---|---|---:|---:|---:|---:|---:|---|
| 2026-12-08 00:00 | `starter_100` | **RENDER** | 72.0h | $1.04525 | $1.0814 | $+1.33 | +2.92% | `hold_complete_72h` |
| 2026-12-08 00:00 | `starter_100` | **LINK** | 72.0h | $7.42131 | $7.408 | $-0.34 | -0.70% | `hold_complete_72h` |
| 2026-12-08 00:00 | `scaled_2000` | **SOL** | 72.0h | $56.4311 | $59.2241 | $+26.17 | +4.42% | `hold_complete_72h` |
| 2026-12-08 00:00 | `scaled_2000` | **RENDER** | 72.0h | $1.04643 | $1.07885 | $+16.25 | +2.58% | `hold_complete_72h` |
| 2026-12-08 00:00 | `scaled_2000` | **LINK** | 72.0h | $7.4247 | $7.39976 | $-5.67 | -0.84% | `hold_complete_72h` |

---
*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*
