# 🤖 Crypto Paper Trading Bot

> **Educational purposes only. This bot never executes real trades.**

A clean, modular Python bot that monitors crypto markets using the Binance public REST API and simulates trades based on a **Moving Average Crossover** strategy — all in a safe paper-trading environment with Telegram notifications.

---

## ✨ Features

| Feature | Details |
|---|---|
| **Exchange** | Binance public REST API (no API key needed) |
| **Strategy** | Simple Moving Average (SMA) Crossover |
| **Signals** | BUY (golden cross) / SELL (death cross) / HOLD |
| **Paper Trading** | Simulated orders — zero real funds at risk |
| **Portfolio Tracking** | Balance, open positions, trade history, PnL |
| **Notifications** | Telegram bot alerts on every signal |
| **Logging** | Rotating file log + coloured console output |
| **Scheduling** | Configurable tick interval via `schedule` |

---

## 📁 Project Structure

```
crypto_bot/
│
├── main.py           # Entry point — bot loop & orchestration
├── config.py         # Config loader (config.json + .env)
├── exchange.py       # Binance REST client with retry logic
├── strategy.py       # MA crossover signal engine (pure / stateless)
├── simulator.py      # Paper trading engine (positions, PnL, history)
├── notifier.py       # Telegram notification sender
├── logger.py         # Rotating file + coloured console logger
├── utils.py          # Shared helpers (retry, formatting, time)
│
├── config.json       # All non-secret settings (edit this freely)
├── .env.example      # Template — copy to .env and add your secrets
├── requirements.txt  # Pinned dependencies
└── README.md         # You are here
```

---

## 🚀 Quick Start

### 1. Prerequisites

- Python **3.11** or newer
- A Telegram bot token (see [Telegram Setup](#-telegram-setup) below)

### 2. Clone / navigate to the project

```bash
cd crypto_bot
```

### 3. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure secrets

```bash
# Copy the template
copy .env.example .env      # Windows
cp  .env.example .env       # macOS/Linux
```

Edit `.env` and fill in your Telegram credentials:

```env
TELEGRAM_BOT_TOKEN=123456789:AABBccDDeeFFggHH...
TELEGRAM_CHAT_ID=987654321
```

### 6. Review settings (optional)

Open `config.json` to adjust:

```json
{
  "trading_pairs":        ["BTCUSDT", "ETHUSDT", "BNBUSDT"],
  "interval":             "1h",
  "fast_ma_period":       10,
  "slow_ma_period":       30,
  "initial_balance":      10000.0,
  "trade_size_percent":   10.0,
  "loop_interval_seconds": 60
}
```

### 7. Run the bot

```bash
python main.py
```

Press **Ctrl+C** to stop gracefully (sends a final summary to Telegram).

---

## 📊 Strategy Explained

The bot uses a **Simple Moving Average (SMA) Crossover** strategy:

```
Fast SMA(10)  crosses ABOVE  Slow SMA(30)  →  🟢 BUY  (Golden Cross)
Fast SMA(10)  crosses BELOW  Slow SMA(30)  →  🔴 SELL  (Death Cross)
No crossover                               →  ⏸  HOLD
```

Each candle interval is defined by `"interval"` in `config.json` (e.g., `"1m"`, `"5m"`, `"1h"`, `"4h"`, `"1d"`).

---

## 💬 Telegram Setup

1. Open Telegram and search for **@BotFather**.
2. Send `/newbot` and follow the prompts → copy the **token**.
3. Start a chat with your new bot, then visit:
   ```
   https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates
   ```
4. Look for `"chat": {"id": 123456789}` — that is your **chat_id**.
5. Paste both values into `.env`.

Example notification you will receive:

```
🟢 BUY Signal — BTCUSDT

💰 Price    : $65,432.1234
📊 Fast MA  : $65,100.0000
📉 Slow MA  : $64,800.0000
💹 Total PnL: +123.45 USDT
🏦 Balance  : $9,876.54
🕐 Time     : 2024-01-15T10:30:00+00:00
```

---

## ⚙️ Configuration Reference

### `config.json`

| Key | Default | Description |
|---|---|---|
| `trading_pairs` | `["BTCUSDT", "ETHUSDT", "BNBUSDT"]` | Symbols to monitor |
| `interval` | `"1h"` | Kline interval (e.g. `"1m"`, `"5m"`, `"1h"`, `"1d"`) |
| `fast_ma_period` | `10` | Fast SMA window (bars) |
| `slow_ma_period` | `30` | Slow SMA window (bars) |
| `initial_balance` | `10000.0` | Starting virtual USDT |
| `trade_size_percent` | `10.0` | % of balance per trade |
| `loop_interval_seconds` | `60` | How often the bot ticks |
| `binance.klines_limit` | `100` | Candles to fetch per call |
| `binance.max_retries` | `3` | API retry attempts |
| `telegram.enabled` | `true` | Enable/disable notifications |
| `logging.level` | `"INFO"` | Log level (`DEBUG`, `INFO`, `WARNING`) |

### `.env` secrets

| Variable | Description |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | Your personal or group chat ID |

---

## 📈 Customising the Strategy

Edit `strategy.py` → `MovingAverageCrossover` class to swap in different indicators.

Change MA periods without touching code — just edit `config.json`:

```json
"fast_ma_period": 5,
"slow_ma_period": 20
```

---

## 📝 Logs

Logs are written to `logs/bot.log` with automatic rotation (5 MB max, 3 backups kept).

```
[2024-01-15 10:30:00] INFO     | strategy  | 🟢 GOLDEN CROSS detected — BUY signal
[2024-01-15 10:30:01] INFO     | simulator | 📥 BUY BTCUSDT | qty=0.001234 @ 65,432.1234 | ...
```

---

## ⚠️ Disclaimer

> This project is strictly for **educational and paper-trading purposes**.
> It does **not** execute real orders, does **not** require API keys, and
> involves **no real funds**. Past simulated performance does not guarantee
> future real-world returns. Crypto trading carries significant risk.

---

## 📄 License

MIT — use freely for learning and experimentation.
