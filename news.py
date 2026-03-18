"""
news.py — 🧠 Análise de notícias de crypto com GPT

Busca notícias recentes sobre uma coin e usa GPT-4o para:
  - Resumir o sentimento (bullish/bearish/neutro)
  - Identificar eventos importantes
  - Dar contexto ao sinal técnico
"""
from __future__ import annotations
import logging
import requests
import time
from config import OPENAI_API_KEY

logger = logging.getLogger(__name__)

# Cache para não fazer pedidos repetidos
_news_cache: dict[str, tuple[float, str]] = {}
NEWS_CACHE_TTL = 20 * 60  # 20 minutos


def fetch_crypto_news(symbol: str, max_results: int = 5) -> list[dict]:
    """
    Busca notícias recentes via CryptoCompare (gratuito, sem API key).
    """
    base = symbol.replace('/USDT', '').replace('/BTC', '').strip()
    url  = f"https://min-api.cryptocompare.com/data/v2/news/?categories={base}&sortOrder=popular&limit={max_results}"
    try:
        resp = requests.get(url, timeout=8)
        resp.raise_for_status()
        articles = resp.json().get('Data', [])
        return [
            {
                'title':    a.get('title', ''),
                'body':     a.get('body', '')[:300],
                'source':   a.get('source_info', {}).get('name', ''),
                'url':      a.get('url', ''),
                'sentiment': a.get('sentiment', 'neutral'),
            }
            for a in articles[:max_results]
        ]
    except Exception as e:
        logger.debug(f"News fetch error for {symbol}: {e}")
        return []


def analyze_news_sentiment(symbol: str, news: list[dict], lang: str = 'pt') -> str | None:
    """
    Usa GPT-4o para analisar o sentimento das notícias.
    Retorna texto formatado para Telegram ou None se sem API key.
    """
    if not OPENAI_API_KEY or OPENAI_API_KEY in ('', 'SUA_CHAVE_OPENAI_AQUI'):
        return None
    if not news:
        return None

    cache_key = f"{symbol}_{lang}"
    cached    = _news_cache.get(cache_key)
    if cached and cached[0] > time.time():
        return cached[1]

    lang_map = {
        'pt': 'European Portuguese',
        'en': 'English',
        'es': 'Spanish',
        'fr': 'French',
    }
    lang_name = lang_map.get(lang, 'English')

    headlines = '\n'.join(f"- {n['title']}" for n in news)
    prompt    = (
        f"Analyze these recent news headlines about {symbol.replace('/USDT','')}:\n\n"
        f"{headlines}\n\n"
        f"Respond in {lang_name} with:\n"
        f"1. Overall sentiment: BULLISH 🟢 / BEARISH 🔴 / NEUTRAL 🟡\n"
        f"2. Key events in 1-2 sentences\n"
        f"3. Impact on price: short sentence\n"
        f"Format for Telegram using *bold*. Be very concise (max 5 lines total)."
    )

    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Content-Type":  "application/json",
                "Authorization": f"Bearer {OPENAI_API_KEY}",
            },
            json={
                "model":      "gpt-4o",
                "max_tokens": 200,
                "messages": [
                    {"role": "system", "content": "You are a concise crypto news analyst."},
                    {"role": "user",   "content": prompt},
                ],
            },
            timeout=12,
        )
        if resp.status_code == 429:
            return None
        resp.raise_for_status()
        result = resp.json()["choices"][0]["message"]["content"]
        _news_cache[cache_key] = (time.time() + NEWS_CACHE_TTL, result)
        return result
    except Exception as e:
        logger.debug(f"GPT news analysis error: {e}")
        return None


def get_news_block(symbol: str, lang: str = 'pt') -> str:
    """
    Retorna bloco formatado de notícias para incluir no alerta.
    """
    news      = fetch_crypto_news(symbol)
    sentiment = analyze_news_sentiment(symbol, news, lang)

    if not sentiment and not news:
        return ''

    lines = ['\n📰 *Notícias Recentes*']

    if sentiment:
        lines.append(sentiment)
    else:
        # Fallback sem GPT — mostra só os títulos
        for n in news[:3]:
            lines.append(f"• {n['title'][:80]}...")

    return '\n'.join(lines)


def get_market_sentiment_summary(lang: str = 'pt') -> str | None:
    """
    Gera um resumo geral do sentimento do mercado crypto com GPT.
    Usado no resumo diário.
    """
    if not OPENAI_API_KEY or OPENAI_API_KEY in ('', 'SUA_CHAVE_OPENAI_AQUI'):
        return None

    cache_key = f"market_summary_{lang}"
    cached    = _news_cache.get(cache_key)
    if cached and cached[0] > time.time():
        return cached[1]

    # Busca notícias gerais de crypto
    try:
        resp = requests.get(
            "https://min-api.cryptocompare.com/data/v2/news/?categories=BTC,ETH,Altcoin&limit=8",
            timeout=8
        )
        news = resp.json().get('Data', [])
        headlines = '\n'.join(f"- {n.get('title','')}" for n in news[:8])
    except Exception:
        return None

    lang_name = {'pt': 'European Portuguese', 'en': 'English', 'es': 'Spanish'}.get(lang, 'English')

    prompt = (
        f"Based on these latest crypto news:\n{headlines}\n\n"
        f"Write a short market sentiment summary in {lang_name} for Telegram. "
        f"Include: overall mood (bullish/bearish), key driver today, and one actionable insight. "
        f"Max 4 lines. Use *bold* for key words."
    )

    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {OPENAI_API_KEY}"},
            json={"model": "gpt-4o", "max_tokens": 150,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=12,
        )
        if resp.status_code == 429:
            return None
        resp.raise_for_status()
        result = resp.json()["choices"][0]["message"]["content"]
        _news_cache[cache_key] = (time.time() + NEWS_CACHE_TTL, result)
        return result
    except Exception as e:
        logger.debug(f"GPT market summary error: {e}")
        return None
