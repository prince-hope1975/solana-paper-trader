# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-10T12:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[----------]` **0/15** liquid Solana tokens `<= -15%` below EMA50 (**0.0%** vs **45.0%** trigger)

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
| **PENGU** | $0.003314 | -8.12% | 2.73% | $3.34M | no |
| **VIRTUAL** | $0.2657 | -7.30% | 2.94% | $1.41M | no |
| **LINK** | $7.267 | -6.56% | 2.34% | $13.05M | no |
| **SOL** | $59.04 | -5.56% | 2.37% | $255.40M | no |
| **BTC** | $47240 | -5.30% | 2.41% | $1966.30M | no |
| **JUP** | $0.199 | -5.09% | 3.22% | $1.72M | no |
| **IO** | $0.0723 | -4.78% | 3.33% | $1.79M | no |
| **WIF** | $0.1183 | -4.36% | 3.39% | $1.68M | no |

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
