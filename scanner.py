"""Scanner contínuo e ranking de oportunidades."""
from __future__ import annotations
import logging
from datetime import datetime
from config import DEFAULT_EXCHANGES, HOT_SYMBOLS, STRONG_SIGNAL_THRESHOLD, FAST_SCAN_LIMIT
from database import (
    get_all_active_users, get_all_watched_symbols, get_blacklist, get_users_watching, get_user_settings,
    log_alert, log_signal_event, open_paper_position, was_alerted_recently,
)
from market_data import discover_symbols, get_best_market_for_symbol
from signals  import analyze_symbol, analyze_ticker, should_send_alert
from price_alerts import init_price_alerts_table, check_price_alerts, format_price_alert_message
from performance  import init_performance_table, log_signal_for_tracking, get_pending_checks, update_signal_result
logger = logging.getLogger(__name__)

def format_alert(result: dict, include_news: bool = False, lang: str = 'pt') -> str:
    msg = _format_alert_inner(result)
    if include_news:
        try:
            from news import get_news_block
            news_block = get_news_block(result.get('symbol',''), lang)
            if news_block:
                msg = msg + '\n' + news_block
        except Exception:
            pass
    return msg

def _format_alert_inner(result: dict) -> str:
    risk = result.get('risk', {})
    lines = [
        f"{result['emoji']} *{result['signal_en']}* — {result['symbol']}",
        f"• Exchange: *{result['exchange']}*",
        f"• Fase: *{result['stage']}* | Tipo: *{result.get('signal_type', 'setup')}*",
        f"• Preço: *{result['price']:.8f}*" if result['price'] < 1 else f"• Preço: *{result['price']:.4f}*",
        f"• Confiança: *{result['confidence']}%* | Score: *{result['final_score']}*",
        f"• 24h Vol: *{result.get('volume_24h', 0):,.0f}* | Spread: *{result.get('ob_spread', 0):.3f}%*",
        f"• Entrada: *{risk.get('entry', 0)}* | SL: *{risk.get('stop_loss', 0)}*",
        f"• TP1: *{risk.get('tp1', 0)}* | TP2: *{risk.get('tp2', 0)}* | R/R: *{risk.get('rr', 0)}*",
        '',
        '*Porque é que saiu:*',
    ]
    lines.extend([f"- {reason}" for reason in result.get('reasons', [])[:4]])
    if result.get('score_breakdown'):
        lines.append('')
        lines.append('*Score:*')
        lines.extend([f"- {item['label']}: {item['value']:+}" for item in result['score_breakdown'][:5]])
    lines.append(f"\n_{result['timestamp']}_")
    return '\n'.join(lines)

def format_market_summary(items: list[dict]) -> str:
    if not items:
        return 'Sem oportunidades fortes neste momento.'
    lines = ['🔥 *Top oportunidades agora*']
    for idx, item in enumerate(items[:10], start=1):
        lines.append(f"{idx}. *{item['symbol']}* ({item['exchange']}) — {item['confidence']}% | {item['stage']}")
    return '\n'.join(lines)

def build_watch_universe() -> dict[str, list[str]]:
    universe = {ex: set() for ex in DEFAULT_EXCHANGES}
    for ex in DEFAULT_EXCHANGES:
        for symbol in discover_symbols(ex, limit=FAST_SCAN_LIMIT):
            universe[ex].add(symbol)
    for symbol in HOT_SYMBOLS + get_all_watched_symbols():
        ex, resolved, _ = get_best_market_for_symbol(symbol)
        if ex and resolved:
            universe.setdefault(ex, set()).add(resolved)
    return {ex: sorted(symbols)[:FAST_SCAN_LIMIT] for ex, symbols in universe.items() if symbols}

async def scan_market_opportunities() -> list[dict]:
    alerts = []
    for exchange, symbols in build_watch_universe().items():
        for symbol in symbols:
            try:
                result = analyze_symbol(symbol, exchange_name=exchange)
                if not result or result['confidence'] < 60:
                    continue
                alerts.append(result)
            except Exception:
                logger.exception('Erro a analisar %s:%s', exchange, symbol)
    alerts.sort(key=lambda x: (x['confidence'], x['final_score']), reverse=True)
    seen = set()
    dedup = []
    for item in alerts:
        if item['symbol'] in seen:
            continue
        seen.add(item['symbol'])
        dedup.append(item)
    return dedup

async def scan_portfolio(send_fn):
    watched = get_all_watched_symbols()
    if not watched:
        logger.info('📂 Nenhum portfolio ativo para analisar')
        return
    for symbol in watched:
        users = get_users_watching(symbol)
        for chat_id in users:
            settings = get_user_settings(chat_id)
            if symbol in get_blacklist(chat_id):
                continue
            result = analyze_ticker(symbol, preferred_exchanges=settings['enabled_exchanges'], risk_profile=settings['risk_profile'])
            if not result or not should_send_alert(result):
                continue
            if result['confidence'] < int(settings.get('min_confidence', 62)):
                continue
            if result.get('signal_type') not in settings.get('alert_types', []):
                continue
            if was_alerted_recently(chat_id, result['symbol'], result['signal_en'], 2, exchange=result['exchange']):
                continue
            await send_fn(chat_id, format_alert(result))
            risk = result.get('risk', {})
            log_alert(chat_id, result['symbol'], result['signal_en'], result['confidence'], result.get('price', 0), risk.get('tp1', 0), risk.get('tp2', 0), risk.get('stop_loss', 0), exchange=result['exchange'])
            log_signal_event(result['exchange'], result['symbol'], result['signal_en'], result['stage'], result['final_score'], result['confidence'], result['price'], result.get('reasons', []), risk, {'scope': 'portfolio'})
            if settings.get('paper_enabled') and result['signal_en'] == 'BUY':
                open_paper_position(chat_id, result['exchange'], result['symbol'], 'LONG', risk.get('entry', result['price']), risk.get('stop_loss', 0), risk.get('tp1', 0), risk.get('tp2', 0))

async def scan_global_opportunities(send_fn):
    all_users = get_all_active_users()
    if not all_users:
        return []
    ranked = await scan_market_opportunities()
    for result in ranked[:8]:
        if result['confidence'] < STRONG_SIGNAL_THRESHOLD or result['signal_en'] != 'BUY':
            continue
        for user in all_users:
            if not user.get('hot_enabled', 1):
                continue
            if result['exchange'] not in user.get('enabled_exchanges', []):
                continue
            if result['symbol'] in get_blacklist(user['chat_id']):
                continue
            if result.get('signal_type') not in user.get('alert_types', []):
                continue
            if result['confidence'] < int(user.get('min_confidence', 62)):
                continue
            if was_alerted_recently(user['chat_id'], result['symbol'], result['signal_en'] + '_HOT', 6, exchange=result['exchange']):
                continue
            await send_fn(user['chat_id'], format_alert(result))
            risk = result.get('risk', {})
            log_alert(user['chat_id'], result['symbol'], result['signal_en'] + '_HOT', result['confidence'], result.get('price', 0), risk.get('tp1', 0), risk.get('tp2', 0), risk.get('stop_loss', 0), exchange=result['exchange'])
            if user.get('paper_enabled'):
                open_paper_position(user['chat_id'], result['exchange'], result['symbol'], 'LONG', risk.get('entry', result['price']), risk.get('stop_loss', 0), risk.get('tp1', 0), risk.get('tp2', 0))
        log_signal_event(result['exchange'], result['symbol'], result['signal_en'], result['stage'], result['final_score'], result['confidence'], result['price'], result.get('reasons', []), result.get('risk', {}), {'scope': 'global'})
    return ranked

async def check_price_alerts_all(send_fn):
    """Verifica todos os alertas de preço ativos."""
    from price_alerts import get_active_alerts_for_symbol, check_price_alerts, format_price_alert_message
    from market_data  import fetch_ticker
    try:
        with __import__('sqlite3').connect(__import__('config').DB_FILE) as conn:
            conn.row_factory = __import__('sqlite3').Row
            symbols = [r['symbol'] for r in conn.execute(
                "SELECT DISTINCT symbol FROM price_alerts WHERE triggered=0"
            ).fetchall()]
    except Exception:
        return
    for symbol in symbols:
        try:
            ex, resolved, _ = get_best_market_for_symbol(symbol)
            if not ex:
                continue
            ticker  = fetch_ticker(symbol, ex)
            price   = ticker.get('price', 0)
            if not price:
                continue
            triggered = check_price_alerts(symbol, price)
            for alert in triggered:
                msg = format_price_alert_message(alert, price)
                await send_fn(alert['chat_id'], msg)
                logger.info(f"🔔 Alerta de preço: {symbol} @ {price} → {alert['chat_id']}")
        except Exception as e:
            logger.debug(f"Price alert check error {symbol}: {e}")


async def check_performance_updates():
    """Verifica sinais pendentes e atualiza resultados."""
    from performance  import get_pending_checks, update_signal_result
    from market_data  import fetch_ticker, get_best_market_for_symbol
    pending = get_pending_checks()
    for signal in pending:
        try:
            ex, sym, _ = get_best_market_for_symbol(signal['symbol'])
            if not ex:
                continue
            ticker = fetch_ticker(signal['symbol'], ex)
            price  = ticker.get('price', 0)
            if price:
                update_signal_result(signal['id'], price)
        except Exception as e:
            logger.debug(f"Performance check error: {e}")
    if pending:
        logger.info(f"📊 Performance: {len(pending)} sinais verificados")


async def run_full_scan(send_fn):
    logger.info(f"\n{'═' * 50}\n🔄 Scan completo — {datetime.utcnow().strftime('%H:%M UTC')}\n{'═' * 50}")
    await scan_portfolio(send_fn)
    ranked = await scan_global_opportunities(send_fn)
    await check_price_alerts_all(send_fn)
    await check_performance_updates()
    logger.info('✅ Scan concluído')
    return ranked
