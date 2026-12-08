# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-08T16:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[----------]` **0/11** liquid Solana tokens `<= -15%` below EMA50 (**0.0%** vs **45.0%** trigger)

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
| **PENGU** | $0.003395 | -9.46% | 2.89% | $2.15M | no |
| **LINK** | $7.368 | -7.88% | 2.39% | $10.95M | no |
| **JUP** | $0.2004 | -6.37% | 3.45% | $1.27M | no |
| **BTC** | $47684.2 | -5.69% | 2.64% | $1337.36M | no |
| **RENDER** | $1.08 | -5.65% | 2.46% | $2.34M | no |
| **SOL** | $60.02 | -5.54% | 2.71% | $193.89M | no |
| **ETH** | $1435.09 | -4.94% | 2.67% | $557.92M | no |
| **BOME** | $0.000422 | -3.43% | 3.85% | $1.20M | no |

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
