# Quant Crypto: Solana Winner Strategy & Live Paper-Trading System

End-to-end quantitative crypto research pipeline, zero-lookahead backtester, stress-testing suite, and multi-week live SQLite paper-trading simulator built on Solana (`SOL_SYNC_LIQ_SNIPER_V1`).

## Quick Start

All research and simulation commands run on standard Python 3.11+ (`numpy`, `requests`, `rich` — no bloated dependencies).

### 1. Run 24/7 Free on GitHub Actions (PC Off, $0/month, Phone Alerts)

The workflow `.github/workflows/paper_trader.yml` runs every 4 hours on GitHub's servers, updates `data/paper_trading.db` + `PAPER_DASHBOARD.md` + `reports/figures/paper_equity.svg`, and sends alerts to your phone.

1. Push this folder to a **private** GitHub repository:
   ```bash
   gh auth login
   gh repo create solana-paper-trader --private --source=. --remote=origin --push
   ```
2. Add optional alert secrets in **GitHub Repo -> Settings -> Secrets and variables -> Actions**:
   - **ntfy.sh (easiest, free, no account):** Install the **ntfy** app on your phone, subscribe to a hard-to-guess private topic (e.g. `sol-sniper-9x7k2m`), and add secret `NTFY_TOPIC=sol-sniper-9x7k2m`.
   - **Telegram Bot (free):** Message `@BotFather` -> `/newbot` to get `TELEGRAM_BOT_TOKEN`, message your bot once, then get your chat ID from `https://api.telegram.org/bot<TOKEN>/getUpdates` -> add secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
3. Trigger a test run anytime via **GitHub Actions -> Live Solana Paper Trader (4h) -> Run workflow** (`notify_always=true`), and bookmark `PAPER_DASHBOARD.md` in the GitHub mobile app or browser.

### 2. Run Locally (Optional)

```bash
# Run one live 4h market scan & update both $100 and $2,000 paper accounts
PYTHONPATH=src python3 scripts/run_paper_trader.py --once

# Same with immediate test phone alert (set NTFY_TOPIC or TELEGRAM_* env vars first)
NTFY_TOPIC=your-secret-topic PYTHONPATH=src python3 scripts/run_paper_trader.py --once --notify-always

# Run continuously every 4 hours (240 min) locally
PYTHONPATH=src python3 scripts/run_paper_trader.py --watch --interval-minutes 240 --notify

# Check current SQLite paper balances, open positions & trade history offline
PYTHONPATH=src python3 scripts/run_paper_trader.py --status
```

### 2. Optional Cron Schedule (Run Automatically Every 4h UTC)

```cron
2 0,4,8,12,16,20 * * * cd /home/prince/Documents/personal/trading && PYTHONPATH=src python3 scripts/run_paper_trader.py --once >> data/paper_cron.log 2>&1
```

### 3. Reproduce Full Quant Pipeline & Tests

```bash
# Run unit tests (zero-lookahead, gap-down stops, cost conservation, paper engine)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Step 1: Re-rank blockchains via live DefiLlama TVL & DEX volume
PYTHONPATH=src python3 scripts/01_select_chain.py

# Step 2: Refresh historical OHLCV datasets
PYTHONPATH=src python3 scripts/02_fetch_data.py

# Step 3: Compare candidate strategies & IS/OOS splits
PYTHONPATH=src python3 -W ignore scripts/03_run_research.py

# Step 4: Run $100-$10,000 capital stress tests, 1h cross-check & regenerate SVG charts
PYTHONPATH=src python3 -W ignore scripts/04_stress_test.py
```

## Key Outputs

- Full quant report: `reports/quant_report.md`
- Strategy lock config: `config/strategy.json`
- Equity & stress charts: `reports/figures/equity_comparison.svg`, `reports/figures/drawdown_comparison.svg`, `reports/figures/capital_stress_chart.svg`
- Live paper ledger: `data/paper_trading.db` & `reports/paper_status.json`
