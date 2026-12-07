# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)

**Last 4h Candle Scanned (UTC):** `2026-12-07T08:00:00+00:00`  
**Status:** `STANDBY (100% USDC CASH)`  
**Washout Meter:** `[#---------]` **1/18** liquid Solana tokens `<= -15%` below EMA50 (**5.6%** vs **45.0%** trigger)

---

## Paper Accounts (`$100` Starter vs `$2,000` Scaled)

| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `starter_100` | $100.00 | **$102.64** | $5.00 | **+2.64%** | 95.1% | 2/2 | 0 | 0.0% | $0.00 |
| `scaled_2000` | $2000.00 | **$2094.62** | $100.00 | **+4.73%** | 95.2% | 3/3 | 0 | 0.0% | $0.00 |

## Open Positions

| Account | Symbol | Entry ($) | Current ($) | Unrealized | Hard Stop ($) | Held (hrs / 72h) |
|---|---|---:|---:|---:|---:|---:|
| `starter_100` | **LINK** | $7.42131 | $7.609 | +2.53% | $6.08547 | 56.0h / 72h |
| `starter_100` | **RENDER** | $1.04525 | $1.083 | +3.61% | $0.857104 | 56.0h / 72h |
| `scaled_2000` | **LINK** | $7.4247 | $7.609 | +2.48% | $6.08825 | 56.0h / 72h |
| `scaled_2000` | **RENDER** | $1.04643 | $1.083 | +3.49% | $0.858074 | 56.0h / 72h |
| `scaled_2000` | **SOL** | $56.4311 | $62.23 | +10.28% | $46.2735 | 56.0h / 72h |

## Live Equity Curve

![Live Paper Equity Curve](reports/figures/paper_equity.svg)

## Most Oversold Liquid Solana Tokens Right Now

| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |
|---|---:|---:|---:|---:|:---:|
| **JTO** | $0.1592 | -17.32% | 3.57% | $1.29M | YES |
| **VIRTUAL** | $0.2702 | -12.81% | 3.21% | $1.68M | no |
| **PENGU** | $0.003506 | -9.67% | 2.95% | $3.42M | no |
| **BTC** | $47599.3 | -8.03% | 2.62% | $2401.15M | no |
| **LINK** | $7.609 | -7.36% | 2.40% | $18.20M | no |
| **RENDER** | $1.083 | -7.23% | 2.53% | $3.13M | no |
| **PUMP** | $0.00237 | -5.01% | 3.36% | $8.23M | no |
| **PYTH** | $0.04196 | -4.77% | 3.58% | $1.11M | no |

## Recent Closed Trades

No closed paper trades yet. Check back after the next synchronized market washout.

---
*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*
