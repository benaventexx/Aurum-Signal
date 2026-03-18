"""
market_data.py — Dados de mercado multi-exchange com descoberta completa de coins.

Suporta: Binance, Bybit, KuCoin, MEXC, Gate.io, OKX, Bitget, Huobi/HTX, Kraken, Coinbase
Descobre automaticamente TODAS as coins disponíveis em cada exchange.
"""
from __future__ import annotations
import logging
import threading
import time
from typing import Any
import ccxt
import pandas as pd
from config import (
    DEFAULT_EXCHANGES, TIMEFRAME, CANDLES, DEFAULT_QUOTE,
    MIN_QUOTE_VOLUME, MAX_SPREAD_PCT,
    MAX_SYMBOLS_PER_EXCHANGE, DISCOVERY_REFRESH_MINUTES,
)

logger = logging.getLogger(__name__)

_exchange_cache: dict[str, Any] = {}
_markets_cache:  dict[str, tuple[float, dict]] = {}
_data_cache:     dict[tuple, tuple[float, Any]] = {}
_universe_cache: dict[str, tuple[float, list]] = {}   # cache por exchange
_lock = threading.Lock()

TTL = {
    'ohlcv':     45,
    'ticker':    10,
    'order_book':10,
    'markets':   1800,   # 30 min
    'universe':  DISCOVERY_REFRESH_MINUTES * 60,
}

# Todas as exchanges suportadas pelo ccxt que têm bom suporte spot
ALL_SUPPORTED_EXCHANGES = [
    'binance', 'bybit', 'kucoin', 'mexc', 'gate',
    'okx', 'bitget', 'htx', 'kraken', 'coinbase',
]

# Tokens alavancados e derivados a filtrar
BAD_TOKENS = (
    '/UP', '/DOWN', '/BULL', '/BEAR',
    '/3L', '/3S', '/5L', '/5S', '/2L', '/2S',
    'UPUSDT', 'DOWNUSDT', 'BULLUSDT', 'BEARUSDT',
)


# ─────────────────────────────────────────────────────────────────────────────
# Gestão de exchanges
# ─────────────────────────────────────────────────────────────────────────────

def get_exchange(exchange_id: str):
    with _lock:
        ex = _exchange_cache.get(exchange_id)
        if ex is None:
            try:
                cls = getattr(ccxt, exchange_id)
                ex  = cls({'enableRateLimit': True, 'options': {'defaultType': 'spot'}})
                _exchange_cache[exchange_id] = ex
            except AttributeError:
                logger.warning(f"Exchange {exchange_id} não suportada pelo ccxt")
                return None
        return ex


def load_markets(exchange_id: str) -> dict:
    cached = _markets_cache.get(exchange_id)
    if cached and cached[0] > time.time():
        return cached[1]
    ex = get_exchange(exchange_id)
    if ex is None:
        return {}
    try:
        markets = ex.load_markets()
        _markets_cache[exchange_id] = (time.time() + TTL['markets'], markets)
        return markets
    except Exception as e:
        logger.debug(f"load_markets {exchange_id}: {e}")
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Normalização de símbolos
# ─────────────────────────────────────────────────────────────────────────────

def normalize_symbol(symbol_or_ticker: str, quote: str = DEFAULT_QUOTE) -> str:
    raw = symbol_or_ticker.strip().upper()
    if '/' in raw:
        return raw
    if '-' in raw:
        raw = raw.replace('-', '/')
        if '/' in raw:
            return raw
    return f'{raw}/{quote}'


def symbol_exists(exchange_id: str, symbol: str) -> bool:
    try:
        return normalize_symbol(symbol) in load_markets(exchange_id)
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Descoberta completa de coins — TODAS as exchanges, TODOS os pares USDT
# ─────────────────────────────────────────────────────────────────────────────

def discover_all_symbols(
    exchanges: list[str] | None = None,
    quote: str = DEFAULT_QUOTE,
    min_volume: float = 0,        # 0 = sem filtro de volume
    limit_per_exchange: int = 0,  # 0 = sem limite
) -> dict[str, list[str]]:
    """
    Descobre TODAS as coins disponíveis em cada exchange.
    Retorna dict: {exchange_id: [lista de símbolos]}
    """
    target_exchanges = exchanges or ALL_SUPPORTED_EXCHANGES
    result: dict[str, list[str]] = {}

    for exchange_id in target_exchanges:
        # Verifica cache
        cached = _universe_cache.get(exchange_id)
        if cached and cached[0] > time.time():
            result[exchange_id] = cached[1]
            continue

        symbols = _fetch_exchange_symbols(exchange_id, quote, min_volume, limit_per_exchange)
        if symbols:
            _universe_cache[exchange_id] = (time.time() + TTL['universe'], symbols)
            result[exchange_id] = symbols
            logger.info(f"📡 {exchange_id}: {len(symbols)} coins descobertas")

    return result


def _fetch_exchange_symbols(
    exchange_id: str,
    quote: str,
    min_volume: float,
    limit: int,
) -> list[str]:
    """Carrega e filtra os símbolos de uma exchange."""
    try:
        markets = load_markets(exchange_id)
        if not markets:
            return []

        symbols = []
        for symbol, market in markets.items():
            # Só spot ativo
            if not market.get('active', True):
                continue
            if market.get('spot') is False:
                continue
            # Só pares com a quote certa (USDT por defeito)
            if not symbol.endswith('/' + quote):
                continue
            # Filtra tokens alavancados
            if any(tok in symbol.upper() for tok in BAD_TOKENS):
                continue
            symbols.append(symbol)

        if not symbols:
            return []

        # Se não houver filtro de volume, devolve tudo ordenado
        if min_volume <= 0:
            symbols.sort()
            return symbols[:limit] if limit > 0 else symbols

        # Filtra por volume (mais lento — faz requests de ticker)
        ranked = []
        for symbol in symbols:
            ticker = fetch_ticker(symbol, exchange_id)
            vol = ticker.get('volume_24h', 0)
            if vol >= min_volume:
                ranked.append((vol, symbol))

        ranked.sort(reverse=True)
        filtered = [s for _, s in ranked]
        return filtered[:limit] if limit > 0 else filtered

    except Exception as e:
        logger.warning(f"⚠️  Erro a descobrir {exchange_id}: {e}")
        return []


def get_all_coins_across_exchanges(
    exchanges: list[str] | None = None,
    quote: str = DEFAULT_QUOTE,
    min_volume: float = MIN_QUOTE_VOLUME,
) -> list[dict]:
    """
    Retorna lista única de todas as coins disponíveis em todas as exchanges.
    Cada item: {symbol, exchanges: [...], best_exchange, volume_24h}
    Ordenado por volume total decrescente.
    """
    target_exchanges = exchanges or list(DEFAULT_EXCHANGES)
    coin_map: dict[str, dict] = {}

    for exchange_id in target_exchanges:
        symbols = _fetch_exchange_symbols(exchange_id, quote, min_volume=0, limit=0)
        for symbol in symbols:
            if symbol not in coin_map:
                coin_map[symbol] = {
                    'symbol':        symbol,
                    'exchanges':     [],
                    'best_exchange': exchange_id,
                    'volume_24h':    0,
                }
            coin_map[symbol]['exchanges'].append(exchange_id)

    # Enriquece com volume do melhor mercado
    for symbol, data in coin_map.items():
        best_vol = 0
        for ex in data['exchanges']:
            ticker = fetch_ticker(symbol, ex)
            vol    = ticker.get('volume_24h', 0)
            if vol > best_vol:
                best_vol            = vol
                data['volume_24h']  = vol
                data['best_exchange'] = ex

    # Filtra por volume mínimo e ordena
    coins = [c for c in coin_map.values() if c['volume_24h'] >= min_volume]
    coins.sort(key=lambda x: x['volume_24h'], reverse=True)
    return coins


def search_coin(query: str, exchanges: list[str] | None = None) -> list[dict]:
    """
    Procura coins por nome/ticker em todas as exchanges.
    Retorna lista de {symbol, exchanges, best_exchange, volume_24h}
    """
    query   = query.strip().upper()
    target  = exchanges or ALL_SUPPORTED_EXCHANGES
    results: dict[str, dict] = {}

    for exchange_id in target:
        try:
            markets = load_markets(exchange_id)
            for symbol in markets:
                base = symbol.split('/')[0] if '/' in symbol else symbol
                if query in base and symbol.endswith('/USDT'):
                    if any(tok in symbol.upper() for tok in BAD_TOKENS):
                        continue
                    if symbol not in results:
                        results[symbol] = {
                            'symbol':        symbol,
                            'exchanges':     [],
                            'best_exchange': exchange_id,
                            'volume_24h':    0,
                        }
                    results[symbol]['exchanges'].append(exchange_id)
        except Exception:
            pass

    # Ordena: exact match primeiro, depois por nome
    exact  = {k: v for k, v in results.items() if k == f"{query}/USDT"}
    others = {k: v for k, v in results.items() if k != f"{query}/USDT"}
    out    = list(exact.values()) + sorted(others.values(), key=lambda x: x['symbol'])
    return out[:20]


# ─────────────────────────────────────────────────────────────────────────────
# Cache de dados de mercado (OHLCV, Ticker, Order Book)
# ─────────────────────────────────────────────────────────────────────────────

def _get_cached(key):
    item = _data_cache.get(key)
    if item and item[0] > time.time():
        return item[1]
    return None

def _set_cached(key, value, ttl):
    _data_cache[key] = (time.time() + ttl, value)


def fetch_ohlcv(symbol: str, timeframe: str = TIMEFRAME, limit: int = CANDLES, exchange_id: str = 'binance') -> pd.DataFrame:
    symbol = normalize_symbol(symbol)
    key    = ('ohlcv', exchange_id, symbol, timeframe, limit)
    cached = _get_cached(key)
    if cached is not None:
        return cached.copy()
    try:
        raw = get_exchange(exchange_id).fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
        df  = pd.DataFrame(raw, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        df  = df.astype(float)
        _set_cached(key, df.copy(), TTL['ohlcv'])
        return df
    except Exception as e:
        logger.debug(f"OHLCV {exchange_id} {symbol}: {e}")
        return pd.DataFrame()


def fetch_ticker(symbol: str, exchange_id: str = 'binance') -> dict:
    symbol = normalize_symbol(symbol)
    key    = ('ticker', exchange_id, symbol)
    cached = _get_cached(key)
    if cached is not None:
        return dict(cached)
    try:
        t = get_exchange(exchange_id).fetch_ticker(symbol)
        result = {
            'price':            t.get('last', 0)          or 0,
            'change_pct':       round(t.get('percentage', 0) or 0, 2),
            'volume_24h':       float(t.get('quoteVolume', 0) or 0),
            'base_volume_24h':  float(t.get('baseVolume',  0) or 0),
            'high_24h':         t.get('high', 0) or 0,
            'low_24h':          t.get('low',  0) or 0,
            'bid':              t.get('bid',  0) or 0,
            'ask':              t.get('ask',  0) or 0,
        }
        _set_cached(key, dict(result), TTL['ticker'])
        return result
    except Exception as e:
        logger.debug(f"Ticker {exchange_id} {symbol}: {e}")
        return {}


def fetch_order_book(symbol: str, depth: int = 20, exchange_id: str = 'binance') -> dict:
    symbol = normalize_symbol(symbol)
    key    = ('ob', exchange_id, symbol, depth)
    cached = _get_cached(key)
    if cached is not None:
        return dict(cached)
    try:
        ob      = get_exchange(exchange_id).fetch_order_book(symbol, limit=depth)
        bid_vol = sum(qty for _, qty in ob.get('bids', []))
        ask_vol = sum(qty for _, qty in ob.get('asks', []))
        total   = bid_vol + ask_vol
        best_bid = ob['bids'][0][0] if ob.get('bids') else 0
        best_ask = ob['asks'][0][0] if ob.get('asks') else 0
        spread   = ((best_ask - best_bid) / best_bid * 100) if best_bid else 0
        result  = {
            'bid_volume': round(bid_vol, 4),
            'ask_volume': round(ask_vol, 4),
            'imbalance':  round((bid_vol - ask_vol) / total * 100, 2) if total else 0,
            'spread_pct': round(spread, 4),
        }
        _set_cached(key, dict(result), TTL['order_book'])
        return result
    except Exception as e:
        logger.debug(f"Order book {exchange_id} {symbol}: {e}")
        return {'bid_volume': 0, 'ask_volume': 0, 'imbalance': 0, 'spread_pct': 0}


def get_best_market_for_symbol(
    symbol_or_ticker: str,
    exchanges: list[str] | tuple[str, ...] | None = None,
) -> tuple[str | None, str | None, dict]:
    """Encontra a melhor exchange para um símbolo (maior volume, menor spread)."""
    symbol = normalize_symbol(symbol_or_ticker)
    best   = None

    for exchange_id in (exchanges or DEFAULT_EXCHANGES):
        if not symbol_exists(exchange_id, symbol):
            continue
        ticker = fetch_ticker(symbol, exchange_id)
        ob     = fetch_order_book(symbol, exchange_id=exchange_id)
        volume = ticker.get('volume_24h', 0)
        spread = ob.get('spread_pct', 999)
        if volume <= 0:
            continue
        score   = volume - max(0, spread - MAX_SPREAD_PCT) * 100_000
        payload = {'volume_24h': volume, 'spread_pct': spread}
        if best is None or score > best[0]:
            best = (score, exchange_id, symbol, payload)

    if best is None:
        return None, None, {}
    return best[1], best[2], best[3]


def resolve_symbol_across_exchanges(
    symbol_or_ticker: str,
    exchanges: list[str] | tuple[str, ...] | None = None,
) -> list[tuple[str, str]]:
    symbol = normalize_symbol(symbol_or_ticker)
    return [
        (exchange_id, symbol)
        for exchange_id in (exchanges or DEFAULT_EXCHANGES)
        if symbol_exists(exchange_id, symbol)
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Descoberta rápida para o scanner (com filtro de volume)
# ─────────────────────────────────────────────────────────────────────────────

def discover_symbols(
    exchange_id: str,
    quote: str = DEFAULT_QUOTE,
    limit: int = MAX_SYMBOLS_PER_EXCHANGE,
) -> list[str]:
    """Versão rápida para o scanner — filtra por volume mínimo e limita."""
    cached = _universe_cache.get(f"{exchange_id}_fast")
    if cached and cached[0] > time.time():
        return cached[1]

    symbols = _fetch_exchange_symbols(exchange_id, quote, MIN_QUOTE_VOLUME, limit)
    _universe_cache[f"{exchange_id}_fast"] = (time.time() + TTL['universe'], symbols)
    return symbols
