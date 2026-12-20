# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-20T00:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[##--------]` **1/11** liquid Solana tokens `<= -15%` below EMA50 (**9.1%** vs **45.0%** trigger)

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
| **PNUT** | $0.0082 | -60.58% | 6.10% | $6.21M | YES |
| **TRUMP** | $0.76 | -1.55% | 2.46% | $4.26M | no |
| **BTC** | $46503.3 | +0.24% | 1.38% | $609.49M | no |
| **PENGU** | $0.003379 | +2.53% | 1.54% | $1.11M | no |
| **SOL** | $59.47 | +2.69% | 1.39% | $136.58M | no |
| **RENDER** | $1.082 | +2.87% | 1.53% | $1.49M | no |
| **LINK** | $7.856 | +4.76% | 1.55% | $7.73M | no |
| **ETH** | $1547.91 | +5.18% | 1.81% | $357.83M | no |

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
