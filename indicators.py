"""
indicators.py — Cálculo de indicadores técnicos com pandas puro (sem pandas-ta)
Compatível com Python 3.14+
"""

import logging
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Funções de cálculo
# ─────────────────────────────────────────────────────────────────────────────

def calc_rsi(close, length=14):
    delta    = close.diff()
    gain     = delta.clip(lower=0)
    loss     = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=length - 1, min_periods=length).mean()
    avg_loss = loss.ewm(com=length - 1, min_periods=length).mean()
    rs       = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_ema(series, length):
    return series.ewm(span=length, adjust=False).mean()

def calc_sma(series, length):
    return series.rolling(window=length).mean()

def calc_macd(close, fast=12, slow=26, signal=9):
    ema_fast    = calc_ema(close, fast)
    ema_slow    = calc_ema(close, slow)
    macd_line   = ema_fast - ema_slow
    signal_line = calc_ema(macd_line, signal)
    histogram   = macd_line - signal_line
    return macd_line, signal_line, histogram

def calc_bbands(close, length=20, std=2.0):
    mid   = calc_sma(close, length)
    sigma = close.rolling(window=length).std()
    return mid + std * sigma, mid, mid - std * sigma

def calc_stochrsi(close, length=14, smooth_k=3, smooth_d=3):
    rsi       = calc_rsi(close, length)
    rsi_min   = rsi.rolling(window=length).min()
    rsi_max   = rsi.rolling(window=length).max()
    rsi_range = (rsi_max - rsi_min).replace(0, np.nan)
    stoch_raw = (rsi - rsi_min) / rsi_range * 100
    k = stoch_raw.rolling(window=smooth_k).mean()
    d = k.rolling(window=smooth_d).mean()
    return k, d

def calc_atr(high, low, close, length=14):
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low  - close.shift()).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(com=length - 1, min_periods=length).mean()


# ─────────────────────────────────────────────────────────────────────────────
# API pública
# ─────────────────────────────────────────────────────────────────────────────

def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df = df.copy()

    df["rsi"] = calc_rsi(df["close"])

    df["macd"], df["macd_signal"], df["macd_hist"] = calc_macd(df["close"])

    df["ema_20"]  = calc_ema(df["close"], 20)
    df["ema_50"]  = calc_ema(df["close"], 50)
    df["ema_200"] = calc_ema(df["close"], 200)
    df["sma_20"]  = calc_sma(df["close"], 20)

    df["bb_upper"], df["bb_mid"], df["bb_lower"] = calc_bbands(df["close"])
    band_range = df["bb_upper"] - df["bb_lower"]
    df["bb_pct"] = (df["close"] - df["bb_lower"]) / band_range.replace(0, np.nan)

    df["stoch_k"], df["stoch_d"] = calc_stochrsi(df["close"])

    df["atr"] = calc_atr(df["high"], df["low"], df["close"])

    df["vol_sma_20"] = calc_sma(df["volume"], 20)
    df["vol_ratio"]  = df["volume"] / df["vol_sma_20"].replace(0, np.nan)

    df["price_change_1"]  = df["close"].pct_change(1)  * 100
    df["price_change_4"]  = df["close"].pct_change(4)  * 100
    df["price_change_24"] = df["close"].pct_change(24) * 100

    logger.debug("Indicadores calculados com sucesso")
    return df


def get_latest_indicators(df: pd.DataFrame) -> dict:
    if df.empty or len(df) < 2:
        return {}

    row = df.iloc[-1]

    return {
        "rsi":         round(row.get("rsi", 50), 2),
        "macd":        round(row.get("macd", 0), 4),
        "macd_signal": round(row.get("macd_signal", 0), 4),
        "macd_hist":   round(row.get("macd_hist", 0), 4),
        "price":       round(row["close"], 6),
        "ema_20":      round(row.get("ema_20", 0), 6),
        "ema_50":      round(row.get("ema_50", 0), 6),
        "ema_200":     round(row.get("ema_200", 0), 6),
        "bb_pct":      round(row.get("bb_pct", 0.5), 4),
        "bb_upper":    round(row.get("bb_upper", 0), 6),
        "bb_lower":    round(row.get("bb_lower", 0), 6),
        "stoch_k":     round(row.get("stoch_k", 50), 2),
        "stoch_d":     round(row.get("stoch_d", 50), 2),
        "vol_ratio":   round(row.get("vol_ratio", 1), 2),
        "change_1h":   round(row.get("price_change_1", 0), 2),
        "change_4h":   round(row.get("price_change_4", 0), 2),
        "change_24h":  round(row.get("price_change_24", 0), 2),
        "atr":         round(row.get("atr", 0), 6),
    }


def score_indicators(ind: dict) -> dict:
    """
    Gera pontuação de sinal com base nos indicadores.
    Score: -100 (venda forte) a +100 (compra forte).
    """
    score   = 0
    details = []

    rsi = ind.get("rsi", 50)
    if rsi < 30:
        score += 25
        details.append(f"RSI {rsi:.1f} — sobrevendido 📉→📈")
    elif rsi < 45:
        score += 10
        details.append(f"RSI {rsi:.1f} — zona de acumulação")
    elif rsi > 70:
        score -= 25
        details.append(f"RSI {rsi:.1f} — sobrecomprado 📈→📉")
    elif rsi > 60:
        score -= 10
        details.append(f"RSI {rsi:.1f} — momentum forte mas cauto")
    else:
        details.append(f"RSI {rsi:.1f} — neutro")

    macd_hist = ind.get("macd_hist", 0)
    if ind.get("macd", 0) > ind.get("macd_signal", 0) and macd_hist > 0:
        score += 20
        details.append("MACD acima do sinal ✅ (bullish)")
    elif ind.get("macd", 0) < ind.get("macd_signal", 0) and macd_hist < 0:
        score -= 20
        details.append("MACD abaixo do sinal ❌ (bearish)")
    else:
        details.append("MACD neutro")

    price, ema_20, ema_50 = ind.get("price", 0), ind.get("ema_20", 0), ind.get("ema_50", 0)
    if price > ema_20 > ema_50:
        score += 20
        details.append("Preço > EMA20 > EMA50 ✅ (tendência de alta)")
    elif price < ema_20 < ema_50:
        score -= 20
        details.append("Preço < EMA20 < EMA50 ❌ (tendência de baixa)")
    else:
        details.append("Médias móveis — sem tendência clara")

    bb_pct = ind.get("bb_pct", 0.5)
    if bb_pct < 0.1:
        score += 15
        details.append(f"Preço no lower Bollinger ({bb_pct:.0%}) — possível reversão ⬆")
    elif bb_pct > 0.9:
        score -= 15
        details.append(f"Preço no upper Bollinger ({bb_pct:.0%}) — possível correção ⬇")
    else:
        details.append(f"Bollinger neutro ({bb_pct:.0%})")

    vol_ratio = ind.get("vol_ratio", 1)
    if vol_ratio > 1.5:
        bonus = min(10, int((vol_ratio - 1) * 5))
        score = score + bonus if score > 0 else score - bonus
        details.append(f"Volume {vol_ratio:.1f}x acima da média 🔥 (sinal reforçado)")
    else:
        details.append(f"Volume {vol_ratio:.1f}x (normal)")

    return {"score": max(-100, min(100, score)), "details": details}
