"""
daily_summary.py — 🌅 Resumo diário automático do mercado

Enviado automaticamente todos os dias de manhã (hora configurável).
Inclui: Fear & Greed, top movers, melhores oportunidades, notícias.
"""
from __future__ import annotations
import logging
from datetime import datetime
from sentiment  import fetch_fear_greed
from news       import get_market_sentiment_summary
from database   import get_all_active_users, get_user_language

logger = logging.getLogger(__name__)


async def build_daily_summary(top_opportunities: list[dict] | None = None) -> dict[str, str]:
    """
    Constrói o resumo diário em todos os idiomas necessários.
    Retorna dict {lang: mensagem}.
    """
    now = datetime.utcnow()
    fng = fetch_fear_greed()

    fng_bar_filled = int(fng['value'] / 10)
    fng_bar        = '█' * fng_bar_filled + '░' * (10 - fng_bar_filled)

    # Mood geral
    if fng['value'] < 25:
        market_mood = '😱 Pânico no mercado — historicamente bom para comprar'
    elif fng['value'] < 45:
        market_mood = '😨 Mercado com medo — oportunidades a aparecer'
    elif fng['value'] < 55:
        market_mood = '😐 Mercado neutro — aguardar confirmação'
    elif fng['value'] < 75:
        market_mood = '😏 Ganância crescente — manter cautela'
    else:
        market_mood = '🤑 Ganância extrema — cuidado com topos'

    # Top oportunidades
    top_lines_pt = []
    top_lines_en = []
    if top_opportunities:
        for i, r in enumerate(top_opportunities[:5], 1):
            sym  = r.get('symbol', '?')
            conf = r.get('confidence', 0)
            sig  = r.get('signal', '?')
            ex   = r.get('exchange', '')
            top_lines_pt.append(f"  {i}. *{sym}* ({ex}) — {sig} {conf}%")
            top_lines_en.append(f"  {i}. *{sym}* ({ex}) — {sig} {conf}%")

    tops_pt = '\n'.join(top_lines_pt) if top_lines_pt else '  _Sem oportunidades fortes agora_'
    tops_en = '\n'.join(top_lines_en) if top_lines_en else '  _No strong opportunities right now_'

    # Notícias com GPT
    news_pt = get_market_sentiment_summary('pt') or ''
    news_en = get_market_sentiment_summary('en') or ''

    date_str = now.strftime('%d/%m/%Y')
    hour_str = now.strftime('%H:%M UTC')

    def make_msg(lang: str, tops: str, news: str) -> str:
        if lang == 'pt':
            return (
                f"🌅 *Bom dia! Resumo de Mercado*\n"
                f"_{date_str} · {hour_str}_\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"{fng['emoji']} *Fear & Greed: {fng['value']}/100*\n"
                f"`[{fng_bar}]` {fng['label']}\n"
                f"_{market_mood}_\n\n"
                f"🏆 *Top Oportunidades Hoje:*\n{tops}\n\n"
                f"{('📰 *Análise de Notícias:*\n' + news + '\n\n') if news else ''}"
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"_Use /top para ver análise completa_\n"
                f"_⚠️ Não é conselho financeiro._"
            )
        else:
            return (
                f"🌅 *Good morning! Market Summary*\n"
                f"_{date_str} · {hour_str}_\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"{fng['emoji']} *Fear & Greed: {fng['value']}/100*\n"
                f"`[{fng_bar}]` {fng['label']}\n\n"
                f"🏆 *Top Opportunities Today:*\n{tops}\n\n"
                f"{('📰 *News Analysis:*\n' + news + '\n\n') if news else ''}"
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"_Use /top for full analysis_\n"
                f"_⚠️ Not financial advice._"
            )

    return {
        'pt': make_msg('pt', tops_pt, news_pt),
        'en': make_msg('en', tops_en, news_en),
        'es': make_msg('pt', tops_pt, news_pt).replace('Bom dia', 'Buenos días').replace('Resumo de Mercado', 'Resumen del Mercado'),
    }


async def send_daily_summary(app, top_opportunities: list[dict] | None = None):
    """Envia o resumo diário para todos os utilizadores ativos."""
    users    = get_all_active_users()
    messages = await build_daily_summary(top_opportunities)

    sent = 0
    for user in users:
        lang    = get_user_language(user['chat_id'])
        msg     = messages.get(lang, messages.get('en', ''))
        if not msg:
            continue
        try:
            await app.bot.send_message(
                chat_id    = user['chat_id'],
                text       = msg,
                parse_mode = 'Markdown',
            )
            sent += 1
        except Exception as e:
            logger.debug(f"Daily summary send error {user['chat_id']}: {e}")

    logger.info(f"🌅 Resumo diário enviado para {sent}/{len(users)} utilizadores")
    return sent
