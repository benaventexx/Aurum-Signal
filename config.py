"""Configuração central do AurumSignal."""
from __future__ import annotations
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent
if load_dotenv:
    load_dotenv(BASE_DIR / '.env')
    load_dotenv()

def _get_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}

def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except Exception:
        return default

def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except Exception:
        return default

def _get_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(',') if x.strip()]

# ── Telegram ──────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')

# ── OpenAI (ChatGPT) ──────────────────────────────────────────────────────────
# Obtém em: https://platform.openai.com/api-keys
OPENAI_API_KEY  = os.getenv('OPENAI_API_KEY', '')
# Alias para compatibilidade com código existente
ANTHROPIC_API_KEY = OPENAI_API_KEY

# ── Exchanges ─────────────────────────────────────────────────────────────────
EXCHANGE_IDS      = _get_list('EXCHANGE_IDS', 'binance,bybit,kucoin,mexc,gate')
DEFAULT_EXCHANGES = tuple(EXCHANGE_IDS)
DEFAULT_QUOTE     = os.getenv('DEFAULT_QUOTE', 'USDT')
SUPPORTED_QUOTES  = tuple(_get_list('SUPPORTED_QUOTES', DEFAULT_QUOTE))

# ── Coins disponíveis ─────────────────────────────────────────────────────────
AVAILABLE_SYMBOLS = _get_list('AVAILABLE_SYMBOLS',
    'BTC/USDT,ETH/USDT,BNB/USDT,SOL/USDT,XRP/USDT,ADA/USDT,DOGE/USDT,AVAX/USDT,'
    'DOT/USDT,MATIC/USDT,LINK/USDT,UNI/USDT,ATOM/USDT,LTC/USDT,TRX/USDT,NEAR/USDT,'
    'SUPRA/USDT,ONDO/USDT,INJ/USDT,ARB/USDT,SEI/USDT,APT/USDT')

HOT_SYMBOLS = _get_list('HOT_SYMBOLS',
    'BTC/USDT,ETH/USDT,SOL/USDT,BNB/USDT,XRP/USDT,ADA/USDT,AVAX/USDT,DOGE/USDT,SUPRA/USDT,ONDO/USDT')

# ── Timeframes e candles ──────────────────────────────────────────────────────
TIMEFRAME         = os.getenv('TIMEFRAME', '15m')
HTF_TIMEFRAME     = os.getenv('HTF_TIMEFRAME', '1h')
CONTEXT_TIMEFRAME = os.getenv('CONTEXT_TIMEFRAME', '4h')
CANDLES           = _get_int('CANDLES', 320)

# ── Scan e alertas ────────────────────────────────────────────────────────────
SCAN_INTERVAL_SECONDS   = _get_int('SCAN_INTERVAL_SECONDS', 180)
CHECK_INTERVAL_MINUTES  = max(1, SCAN_INTERVAL_SECONDS // 60)
MIN_CONFIDENCE          = _get_int('MIN_CONFIDENCE', 62)
SIGNAL_COOLDOWN_HOURS   = _get_int('SIGNAL_COOLDOWN_HOURS', 4)
PREALERT_THRESHOLD      = _get_int('PREALERT_THRESHOLD', 60)
STRONG_SIGNAL_THRESHOLD = _get_int('STRONG_SIGNAL_THRESHOLD', 80)

# ── Filtros de qualidade ──────────────────────────────────────────────────────
MIN_QUOTE_VOLUME          = _get_float('MIN_QUOTE_VOLUME', 150000)
MAX_SPREAD_PCT            = _get_float('MAX_SPREAD_PCT', 0.75)
MAX_SYMBOLS_PER_EXCHANGE  = _get_int('MAX_SYMBOLS_PER_EXCHANGE', 80)
DISCOVERY_REFRESH_MINUTES = _get_int('DISCOVERY_REFRESH_MINUTES', 45)
FAST_SCAN_LIMIT           = _get_int('FAST_SCAN_LIMIT', 120)

# ── Notificações ──────────────────────────────────────────────────────────────
ENABLE_TELEGRAM      = _get_bool('ENABLE_TELEGRAM', True)
TELEGRAM_CHAT_ID     = os.getenv('TELEGRAM_CHAT_ID', '')
ENABLE_WHATSAPP      = _get_bool('ENABLE_WHATSAPP', False)
TWILIO_ACCOUNT_SID   = os.getenv('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN    = os.getenv('TWILIO_AUTH_TOKEN', '')
TWILIO_FROM_WHATSAPP = os.getenv('TWILIO_FROM_WHATSAPP', 'whatsapp:+14155238886')
YOUR_WHATSAPP_NUMBER = os.getenv('YOUR_WHATSAPP_NUMBER', '')

# ── Ficheiros ─────────────────────────────────────────────────────────────────
DB_FILE = os.getenv('DB_FILE', str(BASE_DIR / 'crypto_bot.db'))
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)
