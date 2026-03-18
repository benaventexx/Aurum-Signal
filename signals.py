"""Motor de sinais multi-exchange."""
from __future__ import annotations
import logging
from datetime import datetime, timedelta
from typing import Optional
from config import (
    MIN_CONFIDENCE, SIGNAL_COOLDOWN_HOURS, PREALERT_THRESHOLD,
    TIMEFRAME, HTF_TIMEFRAME, CONTEXT_TIMEFRAME, MIN_QUOTE_VOLUME, MAX_SPREAD_PCT,
)
from indicators import add_indicators, get_latest_indicators, score_indicators
from market_data import fetch_ohlcv, fetch_order_book, fetch_ticker, get_best_market_for_symbol, normalize_symbol
from sentiment import fetch_fear_greed
from ml_model import predict, retrain_if_needed
logger = logging.getLogger(__name__)
_last_signal: dict[str, datetime] = {}

def build_trade_levels(signal_en: str, price: float, atr: float = 0.0, risk_profile: str = 'balanced') -> dict:
    mult = {'conservative': 1.6, 'balanced': 1.3, 'aggressive': 1.05}.get(risk_profile, 1.3)
    atr = atr or price * 0.02
    risk_distance = atr * mult
    if not price or signal_en not in ('BUY', 'SELL'):
        return {'entry': round(price or 0, 8), 'stop_loss': 0, 'tp1': 0, 'tp2': 0, 'rr': 0}
    if signal_en == 'BUY':
        stop_loss = price - risk_distance
        tp1 = price + risk_distance * 1.5
        tp2 = price + risk_distance * 2.4
    else:
        stop_loss = price + risk_distance
        tp1 = price - risk_distance * 1.5
        tp2 = price - risk_distance * 2.4
    risk = abs(price - stop_loss)
    reward = abs(tp1 - price)
    return {'entry': round(price, 8), 'stop_loss': round(stop_loss, 8), 'tp1': round(tp1, 8), 'tp2': round(tp2, 8), 'rr': round(reward / risk, 2) if risk else 0}

def _stage_from_score(score: float) -> str:
    if score >= 85:
        return 'confirmação'
    if score >= 75:
        return 'rompeu'
    if score >= 65:
        return 'quase a romper'
    if score >= PREALERT_THRESHOLD:
        return 'setup detetado'
    return 'observação'

def _signal_type(ind: dict, htf: dict, breakout: bool, reversal: bool, pullback: bool) -> str:
    if breakout:
        return 'breakout'
    if reversal:
        return 'reversal'
    if pullback:
        return 'pullback'
    if ind.get('vol_ratio', 1) > 1.8:
        return 'volume'
    if htf.get('price', 0) > htf.get('ema_20', 0):
        return 'trend'
    return 'setup'

def analyze_symbol(symbol: str, exchange_name: str | None = None, risk_profile: str = 'balanced') -> Optional[dict]:
    if exchange_name is None:
        exchange_name, symbol, _ = get_best_market_for_symbol(symbol)
        if not exchange_name:
            return None
    symbol = normalize_symbol(symbol)
    df = fetch_ohlcv(symbol, TIMEFRAME, exchange_id=exchange_name)
    htf_df = fetch_ohlcv(symbol, HTF_TIMEFRAME, exchange_id=exchange_name)
    ctx_df = fetch_ohlcv(symbol, CONTEXT_TIMEFRAME, exchange_id=exchange_name)
    ticker = fetch_ticker(symbol, exchange_name)
    ob = fetch_order_book(symbol, exchange_id=exchange_name)
    if df.empty or htf_df.empty or ctx_df.empty or not ticker:
        return None
    volume_24h = ticker.get('volume_24h', 0)
    spread_pct = ob.get('spread_pct', 999)
    if volume_24h < MIN_QUOTE_VOLUME or spread_pct > MAX_SPREAD_PCT:
        return None
    df = add_indicators(df)
    htf_df = add_indicators(htf_df)
    ctx_df = add_indicators(ctx_df)
    ind = get_latest_indicators(df)
    htf = get_latest_indicators(htf_df)
    ctx = get_latest_indicators(ctx_df)
    tech = score_indicators(ind)
    tech_score = tech['score']
    close = float(ind.get('price', ticker.get('price', 0)) or 0)
    recent_high = float(df['high'].iloc[-20:-1].max()) if len(df) > 25 else close
    recent_low = float(df['low'].iloc[-20:-1].min()) if len(df) > 25 else close
    breakout = close > recent_high * 0.998
    breakdown = close < recent_low * 1.002
    trend_bull = htf.get('price', 0) > htf.get('ema_20', 0) > htf.get('ema_50', 0)
    trend_bear = htf.get('price', 0) < htf.get('ema_20', 0) < htf.get('ema_50', 0)
    context_bull = ctx.get('price', 0) > ctx.get('ema_20', 0)
    context_bear = ctx.get('price', 0) < ctx.get('ema_20', 0)
    pullback = trend_bull and ind.get('price', 0) > ind.get('ema_20', 0) and ind.get('rsi', 50) < 58
    reversal = ind.get('rsi', 50) < 38 and ind.get('macd_hist', 0) > 0
    if trend_bull and context_bull:
        tech_score += 12
    if trend_bear and context_bear:
        tech_score -= 12
    if breakout:
        tech_score += 18
    if breakdown:
        tech_score -= 18
    if ind.get('vol_ratio', 1) > 1.8:
        tech_score += 8 if tech_score >= 0 else -8
    retrain_if_needed(df, f'{exchange_name}_{symbol}')
    ml = predict(df, f'{exchange_name}_{symbol}')
    ml_dir = ml['direction']
    ml_conf = ml['confidence']
    ml_bias = (ml_conf - 50) * 0.45 if ml_dir == 'UP' else -((ml_conf - 50) * 0.45) if ml_dir == 'DOWN' else 0
    fng = fetch_fear_greed()
    fng_bias = fng['score_contribution']

    # Confluência de timeframes
    confluence_bonus, confluence_reasons = get_timeframe_confluence(ind, htf, ctx)
    reasons.extend(confluence_reasons)
    ob_bias = max(-10, min(10, ob.get('imbalance', 0) / 1.7))
    final_score = max(-100, min(100, tech_score * 0.6 + ml_bias + fng_bias + ob_bias + confluence_bonus))
    if final_score >= 32:
        signal, signal_en, emoji = 'COMPRA', 'BUY', '🟢'
    elif final_score <= -32:
        signal, signal_en, emoji = 'VENDA', 'SELL', '🔴'
    else:
        signal, signal_en, emoji = 'NEUTRO', 'HOLD', '🟡'
    confidence = min(99, int(abs(final_score) * 0.72 + ml_conf * 0.22 + min(8, ind.get('vol_ratio', 1) * 2)))
    stage = _stage_from_score(confidence if signal_en == 'BUY' else abs(final_score))
    signal_type = _signal_type(ind, htf, breakout, reversal, pullback)
    reasons = []
    score_breakdown = []
    def note(label, value):
        score_breakdown.append({'label': label, 'value': round(value, 1)})
    if trend_bull:
        reasons.append('Tendência 1h bullish')
        note('trend', 20)
    elif trend_bear:
        reasons.append('Tendência 1h bearish')
        note('trend', -20)
    if breakout:
        reasons.append('Breakout do range recente')
        note('breakout', 25)
    if reversal:
        reasons.append('RSI a recuperar de zona fraca')
        note('reversal', 12)
    if pullback:
        reasons.append('Pullback controlado em tendência')
        note('pullback', 10)
    if ind.get('vol_ratio', 1) > 1.8:
        reasons.append(f"Volume {ind.get('vol_ratio', 1):.1f}x acima da média")
        note('volume', 15)
    if ob.get('imbalance', 0) > 8:
        reasons.append('Order book com pressão compradora')
        note('orderflow', 8)
    if ml_dir == 'UP':
        reasons.append(f'ML bullish {ml_conf:.0f}%')
        note('ml', ml_bias)
    elif ml_dir == 'DOWN':
        reasons.append(f'ML bearish {ml_conf:.0f}%')
        note('ml', ml_bias)
    if not reasons:
        reasons = tech['details'][:3]
    cooldown_key = f'{exchange_name}:{symbol}:{signal_en}'
    now = datetime.utcnow()
    in_cooldown = False
    if signal_en in ('BUY', 'SELL'):
        last_time = _last_signal.get(cooldown_key)
        if last_time and (now - last_time) < timedelta(hours=SIGNAL_COOLDOWN_HOURS):
            in_cooldown = True
        else:
            _last_signal[cooldown_key] = now
    risk = build_trade_levels(signal_en, close, ind.get('atr', 0), risk_profile)
    return {
        'symbol': symbol,
        'exchange': exchange_name,
        'timestamp': now.strftime('%Y-%m-%d %H:%M UTC'),
        'price': close,
        'change_1h': ind.get('change_1h', 0),
        'change_24h': ticker.get('change_pct', ind.get('change_24h', 0)),
        'signal': signal,
        'signal_en': signal_en,
        'emoji': emoji,
        'confidence': confidence,
        'final_score': round(final_score, 1),
        'in_cooldown': in_cooldown,
        'rsi': ind.get('rsi', 0),
        'macd_hist': ind.get('macd_hist', 0),
        'bb_pct': ind.get('bb_pct', 0.5),
        'vol_ratio': ind.get('vol_ratio', 1),
        'ema_20': ind.get('ema_20', 0),
        'ema_50': ind.get('ema_50', 0),
        'tech_score': tech_score,
        'tech_details': tech['details'],
        'ml_direction': ml_dir,
        'ml_confidence': ml_conf,
        'ml_prob_up': ml.get('probability_up', 50),
        'fng_value': fng['value'],
        'fng_label': fng['label'],
        'fng_emoji': fng['emoji'],
        'ob_imbalance': ob.get('imbalance', 0),
        'ob_spread': spread_pct,
        'volume_24h': volume_24h,
        'stage': stage,
        'signal_type': signal_type,
        'score_breakdown': score_breakdown,
        'reasons': reasons[:5],
        'risk': risk,
        'timeframes': {'entry': TIMEFRAME, 'trend': HTF_TIMEFRAME, 'context': CONTEXT_TIMEFRAME},
    }

def analyze_ticker(symbol_or_ticker: str, preferred_exchanges: list[str] | None = None, risk_profile: str = 'balanced') -> Optional[dict]:
    exchange_name, symbol, _ = get_best_market_for_symbol(symbol_or_ticker, preferred_exchanges)
    if not exchange_name:
        return None
    return analyze_symbol(symbol, exchange_name=exchange_name, risk_profile=risk_profile)

def get_timeframe_confluence(
    ind: dict, htf: dict, ctx: dict
) -> tuple[int, list[str]]:
    """
    Calcula confluência entre timeframes (15m + 1h + 4h).
    Retorna (bonus_score, reasons)
    Confluência perfeita = todos alinham → +25 pontos
    """
    bonus   = 0
    reasons = []

    # Tendência nos 3 timeframes
    bull_entry = ind.get('price', 0) > ind.get('ema_20', 0)
    bull_htf   = htf.get('price', 0) > htf.get('ema_20', 0) > htf.get('ema_50', 0)
    bull_ctx   = ctx.get('price', 0) > ctx.get('ema_20', 0)

    bear_entry = ind.get('price', 0) < ind.get('ema_20', 0)
    bear_htf   = htf.get('price', 0) < htf.get('ema_20', 0) < htf.get('ema_50', 0)
    bear_ctx   = ctx.get('price', 0) < ctx.get('ema_20', 0)

    # MACD nos 3
    macd_bull_entry = ind.get('macd_hist', 0) > 0
    macd_bull_htf   = htf.get('macd_hist', 0) > 0
    macd_bull_ctx   = ctx.get('macd_hist', 0) > 0

    # Confluência bullish total
    if bull_entry and bull_htf and bull_ctx:
        bonus += 20
        reasons.append('✅ Confluência bullish 15m+1h+4h')
    elif bull_htf and bull_ctx:
        bonus += 10
        reasons.append('Confluência bullish 1h+4h')

    # Confluência bearish total
    if bear_entry and bear_htf and bear_ctx:
        bonus -= 20
        reasons.append('❌ Confluência bearish 15m+1h+4h')
    elif bear_htf and bear_ctx:
        bonus -= 10
        reasons.append('Confluência bearish 1h+4h')

    # MACD confluence
    if macd_bull_entry and macd_bull_htf and macd_bull_ctx:
        bonus += 8
        reasons.append('MACD bullish nos 3 timeframes')
    elif not macd_bull_entry and not macd_bull_htf and not macd_bull_ctx:
        bonus -= 8
        reasons.append('MACD bearish nos 3 timeframes')

    # RSI divergência (entry sobrevendido mas HTF bullish)
    rsi_entry = ind.get('rsi', 50)
    rsi_htf   = htf.get('rsi', 50)
    if rsi_entry < 35 and bull_htf:
        bonus += 10
        reasons.append(f'RSI {rsi_entry:.0f} sobrevendido em tendência bullish')
    elif rsi_entry > 65 and bear_htf:
        bonus -= 10
        reasons.append(f'RSI {rsi_entry:.0f} sobrecomprado em tendência bearish')

    return max(-35, min(35, bonus)), reasons


def should_send_alert(result: dict) -> bool:
    if not result or result['signal_en'] not in ('BUY', 'SELL'):
        return False
    if result['confidence'] < MIN_CONFIDENCE:
        return False
    if result.get('in_cooldown'):
        return False
    return True
