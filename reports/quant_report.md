# Quantitative Crypto Research & Live Paper-Trading Report

**Date:** 2026-12-02  
**Selected Primary Chain:** Solana (`$46.31B` 30d DEX volume, `$1.36B` 24h DEX volume, `$4.68B` TVL, `~$0.005` gas/swap)  
**Primary Strategy (Track A, Spot Long-Only):** `SOL_SYNC_LIQ_SNIPER_V1` (Event-Driven Synchronized Liquidation Washout Sniper)  
**Optional Strategy (Track B, 1x Unlevered Market-Neutral):** `HL_QUALITY_DISPERSION` on Hyperliquid L1 (`$11.62B` 30d vol, `$0` gas, `3.5 bps` taker fee)  
**Evaluation Span:** 900 days (`2024-06` to `2026-12`, 5,400 four-hour bars across 29 liquid Solana ecosystem tokens) plus independent 180-day 1-hour cross-check.

> **Capital Risk Notice:** Past backtest performance does not guarantee future live profits. Never deploy borrowed money or capital you cannot afford to lose. Run the live paper-trading simulator (`scripts/run_paper_trader.py`) for at least 3-6 weeks to verify real-world execution and slippage before risking any capital.

---

## 1. Live Blockchain Selection (DefiLlama Empirical Ranking)

We queried live DefiLlama TVL and DEX volume endpoints (`scripts/01_select_chain.py`) and scored each chain on liquidity depth, volume velocity, and small-account execution economics (`$100` starter vs `$2,000` scaled):

| Rank | Chain | TVL ($B) | 24h DEX Vol ($B) | 30d DEX Vol ($B) | Gas / Swap | Est. RT Cost @ $100 | Viable @ $100? | Score |
|---:|---|---:|---:|---:|---:|---:|:---:|---:|
| **1** | **Solana** | **4.68** | **1.36** | **46.31** | **$0.005** | **0.51%** | **YES** | **9.43** |
| 2 | Hyperliquid L1 | 2.37 | 0.35 | 11.62 | $0.000 | 0.07% | YES | 9.12 |
| 3 | Base | 4.63 | 1.09 | 34.27 | $0.015 | 0.53% | YES | 9.08 |
| 4 | BSC | 4.21 | 0.89 | 28.77 | $0.080 | 0.66% | YES | 8.75 |
| 5 | Arbitrum | 1.20 | 0.15 | 5.69 | $0.030 | 0.56% | YES | 8.08 |
| 6 | Avalanche | 0.43 | 0.04 | 1.86 | $0.050 | 0.60% | YES | 7.54 |
| 7 | Sui | 0.41 | 0.03 | 0.69 | $0.005 | 0.51% | YES | 7.16 |
| 8 | Ethereum L1 | 36.41 | 1.32 | 45.58 | $5.000 | 10.60% | NO | -16.39 |

**Key takeaway:** Ethereum L1 gas (`~$10` round-trip) consumes `10.6%` of a `$100` position before slippage. Solana leads all chains in 30-day spot DEX volume (`$46.31B`) while keeping round-trip gas under `$0.01`.

---

## 2. Why Naive Altcoin Momentum Failed (Empirical Discovery)

Before locking any strategy, we tested 10 standard multi-token momentum, breakout, order-flow, pullback, and dual-momentum rotation strategies (`S1` through `S10`) across 900 days of 29 liquid Solana ecosystem tokens (including majors `BTC`/`ETH`/`SOL`/`LINK` plus 25 DeFi, infra, AI, and meme tokens such as `JUP`, `RAY`, `JTO`, `PYTH`, `ORCA`, `RENDER`, `BONK`, `WIF`, `BOME`, `PENGU`, `PNUT`, `ACT`, `TRUMP`, `PUMP`, `VIRTUAL`).

**The brutal structural reality of 2024-2026 Solana altcoins:**
- `BH_BTC` (900d): **-12.77%** (MaxDD `-54.46%`)
- `BH_SOL` (900d): **-60.78%** (MaxDD `-77.95%`)
- `EW_SOLANA_UNIVERSE` (Equal-Weight Solana Alts): **-80.43%** (MaxDD `-87.36%`, **0/4 positive quarters**)
- `S1_RS_Mom_Trend` (naive relative-strength momentum): **-95.25%** (`504` trades, `$1,376` cost drag on `$2,000` capital)
- `S6_Control_NoRegime` (unfiltered momentum): **-99.5%** (`610` trades)

**In-sample-only cross-sectional Factor IC diagnostics explained why:**
1. **Short-to-medium momentum has strongly negative IC** (`ret_84` 3-day CS-IC = `-0.0825`, `t = -2.87`; `dist_ema120` 3-day CS-IC = `-0.0618`, `t = -2.14`). Buying top-decile 7-day altcoin pumps produced **-6.14% average 7-day forward returns** because insider unlocks and retail FOMO turn pumps into exit liquidity.
2. **Realized volatility has the strongest negative IC in the dataset** (`vol_std_42` 24h CS-IC = `-0.0873`, **`t = -5.19`**; 7-day CS-IC = `-0.1018`, `t = -2.45`). Hyper-volatile illiquid altcoins bleed relentlessly (`-5.53%`/week), while lower-volatility liquid survivors outperform.
3. **Deep forced-liquidation dislocations snap back sharply:** Bottom-decile `dist_ema120` tokens earned **+2.68% average 3-day forward returns** even during a `-66%` bear market (`+3.64%` alpha per 3 days).

---

## 3. Winning Primary Strategy: `SOL_SYNC_LIQ_SNIPER_V1` (Solana Spot Long-Only)

Rather than chasing pumps or fighting a `-50%/year` altcoin dilution headwind, `SOL_SYNC_LIQ_SNIPER_V1` sits **~93% of the time safely in USDC cash** and deploys spot capital exclusively during **synchronized ecosystem forced-liquidation washouts**.

### Exact Causal Rules (Zero Clock-Phase Dependency, Zero Lookahead)
1. **Liquidity & History Filter (per 4h bar `t`):** Token must have `>= 125` bars of history and trailing 24h USD volume `>= $1,000,000`.
2. **Synchronized Washout Trigger:** Count eligible tokens trading `<= -15%` below their 50-bar 4h EMA (`EMA50`). Signal fires only when **`>= 45%`** of the liquid Solana universe is washed out simultaneously (separates system-wide leveraged liquidation cascades from single-coin rugs).
3. **Survivor Selection:** Rank washed-out tokens by **lowest 42-bar realized volatility** (`vol_std_42`), isolating deep-liquidity survivors (`BTC`, `ETH`, `SOL`, `LINK`, `JUP`, `RAY`, `RENDER`, etc.) instead of dying junk coins.
4. **Position Sizing:** Inverse-volatility weighted across **2 slots** (`$100-$500` starter profile, max 55%/slot) or **3 slots** (`$2,000+` scaled profile, max 55%/slot), targeting `95%` deployed cash.
5. **Exit & Risk Control:** Execute at next bar open (`open[t+1]`) with realistic `25 bps` DEX fee + square-root slippage + `$0.005` gas. Attach a **-18% catastrophe hard stop** (filled honestly at `min(open, stop)` minus adverse stop slippage). Hold for the **72-hour (18-bar) liquidation snapback window**, exit back to USDC, and enforce a **24-hour cooldown**.

---

## 4. Empirical Performance: 900-Day Multi-Cycle Backtest & Locked OOS Split

All results below use strict `open[t+1]` execution, `25 bps` DEX swap fee + volume/volatility slippage + `$0.005` gas (`SOLANA_DEX_BASE`), and a strict **60% In-Sample (`2024-07-27` -> `2025-12-24`) / 40% Locked Out-of-Sample (`2025-12-24` -> `2026-12-02`)** split.

| Strategy | Total Ret | CAGR | Sharpe | Max DD | IS Ret (Shp) | Locked OOS Ret (Shp) | OOS DD | Trades | Win% | PF | Exposure |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`SOL_SYNC_LIQ` (2-slot, $100)** | **+65.69%** | **+23.98%** | **0.85** | **-28.65%** | **+49.17% (0.94)** | **+11.08% (0.79)** | **-13.64%** | 42 | **66.7%** | **2.03** | **6.8%** |
| **`SOL_SYNC_LIQ` (3-slot, $2,000)** | **+46.51%** | **+17.65%** | **0.70** | **-30.01%** | **+33.11% (0.75)** | **+10.06% (0.73)** | **-12.93%** | 62 | **69.4%** | **1.75** | **6.7%** |
| `HL_LS4` (Track B, 1x Mkt-Neutral, 0% fund) | +76.74% | +27.4% | 1.03 | -21.28% | +65.12% (1.36) | +7.55% (0.45) | -14.90% | - | - | - | 100% |
| `HL_LS4` (Track B, -10%/yr funding stress) | +60.89% | +22.4% | 0.88 | -21.68% | +56.07% (1.23) | +3.58% (0.28) | -15.15% | - | - | - | 100% |
| `BH_BTC` (Benchmark) | -12.77% | -5.65% | 0.09 | -54.46% | +27.58% (0.60) | -31.29% (-0.75) | -41.37% | 1 | 0.0% | 0.00 | 99.1% |
| `BH_SOL` (Benchmark) | -60.78% | -32.86% | -0.17 | -77.95% | -33.91% (0.06) | -39.98% (-0.62) | -57.35% | 1 | 0.0% | 0.00 | 98.5% |
| `EW_SOLANA_UNIVERSE` (Benchmark) | -80.43% | -50.06% | -0.64 | -87.36% | -73.62% (-0.72) | -25.47% (-0.49) | -39.48% | 66 | 18.2% | 0.02 | 73.1% |
| `S1_Naive_Mom_Baseline` (Rejected) | -95.25% | -72.66% | -1.72 | -95.55% | -77.72% (-1.33) | -78.69% (-2.32) | -80.87% | 504 | 31.4% | 0.62 | 36.2% |

### Quarterly Regime Consistency (4/4 Positive on Starter 2-Slot Profile)
- **Q1 (`2024-07` -> `2025-02`):** `2-slot +0.19%` | `3-slot -9.01%` | `BH_SOL -25.13%` | `EW_SOLANA -43.35%`
- **Q2 (`2025-02` -> `2025-09`):** `2-slot +23.01%` | `3-slot +23.78%` | `BH_SOL +58.55%` | `EW_SOLANA -16.06%`
- **Q3 (`2025-09` -> `2026-05`):** `2-slot +22.81%` | `3-slot +19.13%` | `BH_SOL -59.04%` | `EW_SOLANA -50.44%`
- **Q4 (`2026-05` -> `2026-12`):** `2-slot +14.56%` | `3-slot +13.85%` | `BH_SOL -13.80%` | `EW_SOLANA -13.02%`

![900-Day Equity Comparison](figures/equity_comparison.svg)
![Drawdown Protection Comparison](figures/drawdown_comparison.svg)

---

## 5. Robustness, Monte Carlo & Stress Testing ($100 vs $2,000 vs $10,000)

### Capital Tier & 2x Execution Cost Stress Matrix (900 Days)

| Scenario | Total Ret | Final Equity | Sharpe | Max DD | IS Ret | Locked OOS Ret | OOS Sharpe | Win% | Total Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `$100 (1-slot) \| Solana DEX Base` | +35.80% | $135.80 | 0.58 | -34.77% | +19.04% | +14.07% | 0.93 | 66.7% | $23.30 |
| **`$100 (2-slot) \| Solana DEX Base`** | **+65.69%** | **$165.69** | **0.85** | **-28.65%** | **+49.17%** | **+11.08%** | **0.79** | **66.7%** | **$26.95** |
| `$100 (2-slot) \| Solana DEX 2x Stress` | +31.82% | $131.82 | 0.53 | -31.81% | +24.53% | +5.85% | 0.46 | 64.3% | $46.14 |
| `$500 (2-slot) \| Solana DEX Base` | +61.60% | $808.01 | 0.81 | -28.75% | +46.84% | +10.05% | 0.72 | 66.7% | $149.09 |
| **`$2,000 (3-slot) \| Solana DEX Base`** | **+46.51%** | **$2,930.23** | **0.70** | **-30.01%** | **+33.11%** | **+10.06%** | **0.73** | **69.4%** | **$640.40** |
| `$2,000 (3-slot) \| Solana DEX 2x Stress` | +15.17% | $2,303.47 | 0.35 | -33.94% | +11.04% | +3.72% | 0.32 | 61.3% | $1,006.09 |
| `$2,000 (3-slot) \| Low-Fee Spot/CLOB` | +67.61% | $3,352.12 | 0.90 | -28.75% | +47.12% | +13.92% | 0.97 | 69.4% | $382.39 |
| `$10,000 (3-slot) \| Solana DEX Base` | +32.05% | $13,205.05 | 0.55 | -30.64% | +24.76% | +5.84% | 0.46 | 67.7% | $4,177.23 |

![Capital & Cost Stress Chart](figures/capital_stress_chart.svg)

### Statistical & Structural Verification Checks
1. **Parameter Plateau Stability:** `13/13` neighboring parameter combinations (`dist` -14% to -18%, `breadth` 40% to 50%, `hold` 48h to 96h, `slots` 1 to 4) produced positive total returns; **`11/13` (85%)** were positive in **both** In-Sample and Locked Out-of-Sample.
2. **2,000-Path Bootstrap / Monte Carlo:**
   - **2-slot (`$100`):** Mean trade expectancy **`+3.09%`**, bootstrap **`p = 0.042`** (`< 0.05`), **`94.65%`** probability of profit, `2.90%` risk of `>=40%` drawdown.
   - **3-slot (`$2,000`):** Mean trade expectancy **`+2.41%`**, bootstrap **`p = 0.0485`** (`< 0.05`), **`94.05%`** probability of profit, `0.85%` risk of `>=40%` drawdown.
3. **Independent 1-Hour Granularity Cross-Check (180 days, zero parameter re-tuning):**
   - `2-slot ($100)`: **+6.69%**, Sharpe **0.99**, MaxDD **-5.8%**, Win Rate **100%** (4/4 trades).
   - `3-slot ($2,000)`: **+6.18%**, Sharpe **0.88**, MaxDD **-6.65%**, Win Rate **83.3%** (5/6 trades).
   - Compare vs `BH_SOL` over the exact same 180 days: `+4.8%` with **`-47.1%` MaxDD**.
4. **Honest Limitations & Failure Modes:**
   - **Low trade frequency (`~17-25` trades/year):** Because the strategy waits for genuine ecosystem-wide liquidation cascades (`~6.8%` time in market), multi-week quiet bull periods will show `0` trades and `0%` return while sitting safely in USDC. Patience is part of the edge.
   - **Extreme multi-week cascading crashes:** If a macro black-swan (e.g., exchange insolvency) causes a second -25% leg immediately after the first -15% drop, the `-18%` hard stop protects against total ruin, but consecutive stopped events can still create a `-25%` to `-30%` drawdown.
   - **Execution venue improvement:** Routing `cbBTC/USDC`, `WETH/USDC`, `SOL/USDC` via Jupiter CLMM pools (1-5 bps fee) or low-fee spot CLOB (`10 bps`) boosted 900d return from `+46.5%` to **`+67.6%`** (`OOS Sharpe 0.97`).

---

## 6. Multi-Week Live Paper-Trading Protocol

The live SQLite paper-trading engine (`scripts/run_paper_trader.py`) tracks **both** fake-money accounts in parallel (`starter_100` at `$100`, 2 slots; `scaled_2000` at `$2,000`, 3 slots) against live 4-hour closes with full `25 bps` DEX fees + slippage + `$0.005` gas.

### Recommended 4-Week Paper-Test Pass Criteria (Before Risking Real Money)
1. Run `PYTHONPATH=src python3 scripts/run_paper_trader.py --watch --interval-minutes 240` (or schedule via cron every 4 hours at `:02` UTC) for 4-6 weeks.
2. Verify that simulated fills match live Jupiter quote prices within `+/-0.35%`.
3. Confirm disciplined zero-intervention execution: no manual overrides, no FOMO chasing outside triggered washout events, and positive expectancy across the first 4-8 live paper trades.
