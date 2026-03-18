"""
bot.py — AurumSignal 💎 v2.0
Bot Telegram completo com: gráficos, alertas de preço, resumo diário,
notícias GPT, histórico, confluência, Firebase, modo silencioso, planos Free/Premium.
"""
from __future__ import annotations
import html, io, logging, threading, time, traceback
import colorlog, schedule

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, ReplyKeyboardRemove
)
from telegram.constants import ParseMode
from telegram.error    import Forbidden
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, ConversationHandler, MessageHandler, filters
)

from ai_assistant  import LANGUAGES, ask_claude, t
from charts        import generate_chart
from config        import (
    TELEGRAM_BOT_TOKEN, AVAILABLE_SYMBOLS,
    CHECK_INTERVAL_MINUTES, DEFAULT_EXCHANGES, OPENAI_API_KEY
)
from database import (
    add_to_portfolio, clear_portfolio, deactivate_user,
    get_all_active_users, get_blacklist, get_favorites,
    get_open_paper_positions, get_portfolio, get_recent_alerts,
    get_recent_opportunities, get_user_language, get_user_settings,
    init_db, register_user, remove_from_portfolio, set_user_language,
    update_user_settings, can_add_coin, get_user_plan, set_user_plan,
    is_quiet_hours, set_quiet_hours, clear_quiet_hours,
    add_blacklist, add_favorite, remove_blacklist, remove_favorite,
)
from market_data   import get_best_market_for_symbol, resolve_symbol_across_exchanges, search_coin, fetch_ohlcv
from news          import get_news_block
from performance   import (
    init_performance_table, log_signal_for_tracking,
    get_user_stats, format_performance_message
)
from price_alerts  import (
    init_price_alerts_table, add_price_alert, get_user_price_alerts,
    delete_price_alert, parse_price_alert_command
)
from scanner       import format_alert, format_market_summary, run_full_scan, scan_market_opportunities
from signals       import analyze_ticker
from daily_summary import send_daily_summary
from firebase_db   import init_firebase

logger    = logging.getLogger(__name__)
WAITING_COIN          = 1
WAITING_PRICE_ALERT   = 2
WAITING_QUIET_HOURS   = 3
ANTHROPIC_API_KEY     = OPENAI_API_KEY  # alias


# ─────────────────────────────────────────────────────────────────────────────
# Setup
# ─────────────────────────────────────────────────────────────────────────────

def setup_logging():
    handler = colorlog.StreamHandler()
    handler.setFormatter(colorlog.ColoredFormatter(
        '%(log_color)s%(asctime)s [%(levelname)s]%(reset)s %(message)s',
        datefmt='%H:%M:%S',
        log_colors={'DEBUG':'cyan','INFO':'white','WARNING':'yellow','ERROR':'red'},
    ))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('telegram').setLevel(logging.WARNING)

def esc(text: str) -> str:
    return html.escape(str(text), quote=False)


# ─────────────────────────────────────────────────────────────────────────────
# Teclados
# ─────────────────────────────────────────────────────────────────────────────

def main_keyboard(chat_id: int):
    plan  = get_user_plan(chat_id)
    crown = '👑 ' if plan == 'premium' else ''
    return ReplyKeyboardMarkup([
        [t(chat_id,'menu_coins'),     t(chat_id,'menu_portfolio')],
        [t(chat_id,'menu_hot'),       t(chat_id,'menu_analyze')],
        ['/top', '/market', '/scan'],
        ['/signals', '/alertas', '/performance'],
        [f'{crown}/premium', '/silencio', t(chat_id,'menu_help')],
    ], resize_keyboard=True)


def language_keyboard():
    buttons, row = [], []
    for i, (code, label) in enumerate(LANGUAGES.items(), 1):
        row.append(InlineKeyboardButton(label, callback_data=f'setlang_{code}'))
        if i % 2 == 0:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def coins_keyboard(chat_id: int):
    portfolio = [p['symbol'] for p in get_portfolio(chat_id)]
    buttons, row = [], []
    for sym in AVAILABLE_SYMBOLS:
        short = sym.replace('/USDT','')
        label = ('✅ ' if sym in portfolio else '') + short
        row.append(InlineKeyboardButton(label, callback_data=f'coin_{sym}'))
        if len(row) == 4:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton('🔍 Procurar qualquer coin', callback_data='search_coin')])
    buttons.append([InlineKeyboardButton('📡 Por exchange',          callback_data='show_exchanges_coins')])
    return InlineKeyboardMarkup(buttons)


# ─────────────────────────────────────────────────────────────────────────────
# /start
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user    = update.effective_user
    chat_id = update.effective_chat.id
    register_user(chat_id, user.username, user.first_name)
    await update.message.reply_text(
        '🌍 <b>Welcome to AurumSignal!</b> 💎\n\nEscolhe o teu idioma / Choose your language:',
        parse_mode=ParseMode.HTML,
        reply_markup=language_keyboard()
    )

async def send_welcome(chat_id: int, first_name: str, app: Application):
    body = await ask_claude(chat_id, f'Write a short exciting 3-line welcome for {first_name} joining AurumSignal crypto bot.', ANTHROPIC_API_KEY)
    cmds = t(chat_id, 'commands')
    await app.bot.send_message(
        chat_id=chat_id,
        text=(
            f"💎 *AurumSignal*\n\n"
            f"{body or t(chat_id, 'welcome_body')}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{cmds}"
        ),
        parse_mode='Markdown',
        reply_markup=main_keyboard(chat_id)
    )


# ─────────────────────────────────────────────────────────────────────────────
# Comandos básicos
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text    = (
        "💎 *AurumSignal — Comandos*\n\n"
        "📊 /coins — Ver & adicionar coins\n"
        "💼 /portfolio — O teu portfolio\n"
        "🔥 /hot — Coins com sinais fortes agora\n"
        "🔍 /analise — Análise de uma coin\n"
        "📈 /scan BTC — Análise rápida com gráfico\n"
        "🏆 /top — Top oportunidades do mercado\n"
        "📰 /market — Resumo do mercado\n"
        "🔔 /alertas — Gerir alertas de preço\n"
        "  ex: `/alerta BTC 95000`\n"
        "  ex: `/alerta ETH abaixo 3000`\n"
        "📊 /performance — Histórico dos teus sinais\n"
        "🌙 /silencio — Modo silencioso\n"
        "  ex: `/silencio 22 8` (22h às 8h)\n"
        "👑 /premium — Ver planos\n"
        "🌍 /lingua — Mudar idioma\n"
        "⚙️ /settings — Preferências\n\n"
        "_⚠️ Não é conselho financeiro._"
    )
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_keyboard(chat_id))

async def cmd_coins(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    _, current, max_c = can_add_coin(chat_id)
    plan_str = f"_(plano {get_user_plan(chat_id)}: {current}/{max_c} coins)_"
    await update.message.reply_text(
        f"📊 *Coins* {plan_str}\n\n✅ = já no teu portfolio",
        parse_mode='Markdown',
        reply_markup=coins_keyboard(chat_id)
    )

async def cmd_portfolio(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id   = update.effective_chat.id
    portfolio = get_portfolio(chat_id)
    if not portfolio:
        await update.message.reply_text(t(chat_id, 'portfolio_empty'), reply_markup=main_keyboard(chat_id))
        return
    lines = [f"{t(chat_id,'portfolio_title')}\n"]
    for p in portfolio:
        lines.append(f"  • *{p['symbol']}* ({p.get('exchange') or 'auto'})")
    buttons = [[
        InlineKeyboardButton('📊 Analisar tudo',  callback_data='analyze_all_portfolio'),
        InlineKeyboardButton('🗑️ Limpar tudo',    callback_data='clear_portfolio'),
    ]]
    await update.message.reply_text('\n'.join(lines), parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(buttons))

async def cmd_language(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(t(update.effective_chat.id, 'select_language'),
        reply_markup=language_keyboard())


# ─────────────────────────────────────────────────────────────────────────────
# /scan e /analise — com GRÁFICO
# ─────────────────────────────────────────────────────────────────────────────

async def _send_analysis_with_chart(chat_id: int, result: dict, app_or_update, ctx):
    """Envia análise completa com gráfico e notícias."""
    lang = get_user_language(chat_id)
    msg  = format_alert(result, include_news=True, lang=lang)

    # Gera gráfico
    chart_bytes = None
    try:
        df = fetch_ohlcv(result['symbol'], exchange_id=result['exchange'])
        if not df.empty:
            chart_bytes = generate_chart(
                df,
                symbol     = result['symbol'],
                signal     = result['signal_en'],
                exchange   = result['exchange'],
                confidence = result['confidence'],
            )
    except Exception as e:
        logger.debug(f"Chart generation failed: {e}")

    # Regista para tracking de performance
    risk = result.get('risk', {})
    log_signal_for_tracking(
        chat_id, result['exchange'], result['symbol'], result['signal_en'],
        risk.get('entry', result['price']), risk.get('tp1', 0),
        risk.get('tp2', 0), risk.get('stop_loss', 0), result['confidence'],
    )

    buttons = InlineKeyboardMarkup([[
        InlineKeyboardButton('➕ Adicionar portfolio', callback_data=f"coin_{result['symbol']}"),
        InlineKeyboardButton('🔄 Atualizar',          callback_data=f"analyze_{result['symbol']}"),
    ]])

    send_fn = app_or_update.bot.send_photo if chart_bytes else app_or_update.bot.send_message

    if chart_bytes:
        await app_or_update.bot.send_photo(
            chat_id     = chat_id,
            photo       = io.BytesIO(chart_bytes),
            caption     = msg[:1024],
            parse_mode  = 'Markdown',
            reply_markup= buttons,
        )
    else:
        await app_or_update.bot.send_message(
            chat_id     = chat_id,
            text        = msg,
            parse_mode  = 'Markdown',
            reply_markup= buttons,
        )

async def cmd_scan(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text('Usa: `/scan BTC` ou `/scan SUPRA`', parse_mode='Markdown')
        return
    query    = ' '.join(ctx.args).upper()
    settings = get_user_settings(chat_id)
    await update.message.reply_text(f'⏳ A analisar *{query}*...', parse_mode='Markdown')
    result = analyze_ticker(query, preferred_exchanges=settings['enabled_exchanges'], risk_profile=settings['risk_profile'])
    if not result:
        await update.message.reply_text(f'❌ Sem dados para *{query}*.', parse_mode='Markdown', reply_markup=main_keyboard(chat_id))
        return
    await _send_analysis_with_chart(chat_id, result, ctx.application, ctx)

async def cmd_analyze(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('🔍 Escreve o nome da coin (ex: BTC, ETH, PEPE):', reply_markup=ReplyKeyboardRemove())
    return WAITING_COIN

async def receive_coin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id  = update.effective_chat.id
    query    = update.message.text.strip().upper()
    settings = get_user_settings(chat_id)
    await update.message.reply_text(f'⏳ A analisar *{query}*...', parse_mode='Markdown')
    result = analyze_ticker(query, preferred_exchanges=settings['enabled_exchanges'], risk_profile=settings['risk_profile'])
    if not result:
        await update.message.reply_text(f'❌ Coin *{query}* não encontrada.', parse_mode='Markdown', reply_markup=main_keyboard(chat_id))
        return ConversationHandler.END
    await _send_analysis_with_chart(chat_id, result, ctx.application, ctx)
    return ConversationHandler.END

async def cmd_search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text('Usa: `/search PEPE` ou `/search WIF`', parse_mode='Markdown')
        return
    query   = ' '.join(ctx.args).upper()
    await update.message.reply_text(f'🔍 A procurar *{query}* em todas as exchanges...', parse_mode='Markdown')
    results = search_coin(query)
    if not results:
        await update.message.reply_text(f'❌ *{query}* não encontrada.', parse_mode='Markdown', reply_markup=main_keyboard(chat_id))
        return
    buttons = []
    for item in results[:12]:
        sym = item['symbol']
        exs = ', '.join(item['exchanges'][:2])
        buttons.append([InlineKeyboardButton(f"{sym.replace('/USDT','')} ({exs})", callback_data=f"coin_{sym}")])
    buttons.append([InlineKeyboardButton('🔙 Voltar', callback_data='back_main')])
    await update.message.reply_text(f'🔍 *Resultados para "{query}":*', parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(buttons))


# ─────────────────────────────────────────────────────────────────────────────
# /top, /market, /hot
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_top(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.reply_text('⏳ A analisar mercado...', reply_markup=main_keyboard(chat_id))
    ranked = await scan_market_opportunities()
    await update.message.reply_text(format_market_summary(ranked), parse_mode='Markdown', reply_markup=main_keyboard(chat_id))

async def cmd_market(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    ranked  = await scan_market_opportunities()
    recent  = get_recent_opportunities(8)
    lines   = [format_market_summary(ranked[:5]), '', '*Últimos sinais:*']
    lines  += [f"- {r['symbol']} ({r['exchange']}) — {r['signal']} {r['confidence']}%" for r in recent[:5]]
    await update.message.reply_text('\n'.join(lines), parse_mode='Markdown', reply_markup=main_keyboard(chat_id))

async def cmd_hot(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await cmd_top(update, ctx)

async def cmd_signals(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows    = get_recent_alerts(chat_id, 10)
    if not rows:
        await update.message.reply_text('Sem alertas recentes.', reply_markup=main_keyboard(chat_id))
        return
    lines = ['*Últimos alertas*']
    lines += [f"- {r['symbol']} {r['signal']} {r['confidence']}%" for r in rows]
    await update.message.reply_text('\n'.join(lines), parse_mode='Markdown', reply_markup=main_keyboard(chat_id))


# ─────────────────────────────────────────────────────────────────────────────
# ⏰ Alertas de preço
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_alertas(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    alerts  = get_user_price_alerts(chat_id)

    if ctx.args:
        # /alertas com argumentos = criar novo alerta
        parsed = parse_price_alert_command('/alerta ' + ' '.join(ctx.args))
        if not parsed:
            await update.message.reply_text(
                '❌ Formato inválido.\n\n'
                'Usa: `/alertas BTC 95000`\n'
                'Ou: `/alertas ETH abaixo 3000 take profit`',
                parse_mode='Markdown'
            )
            return
        alert_id = add_price_alert(chat_id, parsed['symbol'], parsed['target'], parsed['direction'], parsed['note'])
        direct   = '🔼 acima de' if parsed['direction'] == 'above' else '🔽 abaixo de'
        await update.message.reply_text(
            f"✅ *Alerta criado!*\n\n"
            f"🔔 *{parsed['symbol']}* {direct} *${parsed['target']:,.4f}*\n"
            f"{'📝 ' + parsed['note'] if parsed['note'] else ''}\n\n"
            f"Vais receber notificação quando o preço chegar lá!",
            parse_mode='Markdown',
            reply_markup=main_keyboard(chat_id)
        )
        return

    if not alerts:
        await update.message.reply_text(
            "🔔 *Alertas de Preço*\n\n"
            "Sem alertas ativos.\n\n"
            "Cria um alerta:\n"
            "`/alertas BTC 95000`\n"
            "`/alertas ETH abaixo 3000`",
            parse_mode='Markdown',
            reply_markup=main_keyboard(chat_id)
        )
        return

    lines   = ['🔔 *Alertas de Preço Ativos*\n']
    buttons = []
    for a in alerts:
        sym    = a['symbol']
        direct = '🔼' if a['direction'] == 'above' else '🔽'
        lines.append(f"  {direct} *{sym}* → ${a['target']:,.4f}" + (f"  _{a['note']}_" if a['note'] else ''))
        buttons.append([InlineKeyboardButton(f"🗑️ Remover {sym} {direct}${a['target']}", callback_data=f"del_alert_{a['id']}")])

    buttons.append([InlineKeyboardButton('🔙 Voltar', callback_data='back_main')])
    await update.message.reply_text('\n'.join(lines), parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(buttons))


# ─────────────────────────────────────────────────────────────────────────────
# 📈 Performance
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_performance(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    days    = 30
    if ctx.args:
        try:
            days = int(ctx.args[0])
        except Exception:
            pass
    stats = get_user_stats(chat_id, days)
    await update.message.reply_text(
        format_performance_message(stats),
        parse_mode='Markdown',
        reply_markup=main_keyboard(chat_id)
    )


# ─────────────────────────────────────────────────────────────────────────────
# 🌙 Modo silencioso
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_silencio(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if ctx.args and len(ctx.args) >= 2:
        try:
            start = int(ctx.args[0])
            end   = int(ctx.args[1])
            if not (0 <= start <= 23 and 0 <= end <= 23):
                raise ValueError
            set_quiet_hours(chat_id, start, end)
            await update.message.reply_text(
                f"🌙 *Modo silencioso ativo!*\n\n"
                f"Sem alertas entre *{start:02d}:00* e *{end:02d}:00* UTC.",
                parse_mode='Markdown', reply_markup=main_keyboard(chat_id)
            )
        except ValueError:
            await update.message.reply_text(
                '❌ Horas inválidas.\nUsa: `/silencio 22 8` (22h às 8h UTC)',
                parse_mode='Markdown'
            )
    elif ctx.args and ctx.args[0].lower() in ('off', 'desligar', 'desactivar'):
        clear_quiet_hours(chat_id)
        await update.message.reply_text('✅ Modo silencioso desativado.', reply_markup=main_keyboard(chat_id))
    else:
        s = get_user_settings(chat_id)
        start, end = s.get('quiet_hours_start', -1), s.get('quiet_hours_end', -1)
        status = f"Ativo: *{start:02d}:00 – {end:02d}:00 UTC*" if start >= 0 else "Desativado"
        await update.message.reply_text(
            f"🌙 *Modo Silencioso*\n\n"
            f"Estado: {status}\n\n"
            f"Para ativar: `/silencio 22 8`\n"
            f"Para desativar: `/silencio off`",
            parse_mode='Markdown', reply_markup=main_keyboard(chat_id)
        )


# ─────────────────────────────────────────────────────────────────────────────
# 👑 Planos Free/Premium
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_premium(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    plan    = get_user_plan(chat_id)

    if plan == 'premium':
        await update.message.reply_text(
            "👑 *Já és utilizador Premium!*\n\n"
            "✅ Coins ilimitadas\n"
            "✅ Gráficos em todos os alertas\n"
            "✅ Análise de notícias GPT\n"
            "✅ Alertas de preço ilimitados\n"
            "✅ Acesso prioritário a novidades\n\n"
            "_Obrigado pelo apoio!_ 💎",
            parse_mode='Markdown', reply_markup=main_keyboard(chat_id)
        )
        return

    await update.message.reply_text(
        "👑 *Planos AurumSignal*\n\n"
        "🆓 *Free* (atual)\n"
        "  • Até 3 coins no portfolio\n"
        "  • Alertas automáticos básicos\n"
        "  • 5 alertas de preço\n\n"
        "💎 *Premium*\n"
        "  • Coins ilimitadas\n"
        "  • Gráficos em todos os alertas\n"
        "  • Análise de notícias com GPT\n"
        "  • Alertas de preço ilimitados\n"
        "  • Resumo diário personalizado\n"
        "  • Suporte prioritário\n\n"
        "💬 Para ativar Premium, contacta o admin.",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton('💬 Contactar Admin', url='https://t.me/username'),
        ]])
    )


# ─────────────────────────────────────────────────────────────────────────────
# Comandos misc
# ─────────────────────────────────────────────────────────────────────────────

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    s       = get_user_settings(chat_id)
    quiet   = f"{s.get('quiet_hours_start',0):02d}h–{s.get('quiet_hours_end',0):02d}h" if s.get('quiet_hours_start',-1) >= 0 else 'Off'
    await update.message.reply_text(
        f"*Estado*\n\n"
        f"• Plano: *{get_user_plan(chat_id).upper()}*\n"
        f"• Scan: {CHECK_INTERVAL_MINUTES} min\n"
        f"• Exchanges: {', '.join(s['enabled_exchanges'])}\n"
        f"• Risco: {s['risk_profile']}\n"
        f"• Silencioso: {quiet}\n"
        f"• Confiança mín.: {s['min_confidence']}%",
        parse_mode='Markdown', reply_markup=main_keyboard(chat_id)
    )

async def cmd_settings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    s       = get_user_settings(chat_id)
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton('🔔 Alertas On/Off',   callback_data='toggle_alerts'),
         InlineKeyboardButton('🔥 Hot On/Off',       callback_data='toggle_hot')],
        [InlineKeyboardButton('🟢 Balanced',         callback_data='risk_balanced'),
         InlineKeyboardButton('🔴 Aggressive',       callback_data='risk_aggressive'),
         InlineKeyboardButton('🔵 Conservative',     callback_data='risk_conservative')],
        [InlineKeyboardButton('📡 Exchanges',        callback_data='show_exchanges')],
        [InlineKeyboardButton('📊 Paper Trading',    callback_data='toggle_paper')],
    ])
    msg = (
        f"⚙️ *Settings*\n\n"
        f"• Alertas: {'✅' if s['alerts_enabled'] else '❌'}\n"
        f"• Hot: {'✅' if s['hot_enabled'] else '❌'}\n"
        f"• Risco: {s['risk_profile']}\n"
        f"• Paper: {'✅' if s['paper_enabled'] else '❌'}\n"
        f"• Confiança: {s['min_confidence']}%\n"
        f"• Exchanges: {', '.join(s['enabled_exchanges'])}"
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(msg, parse_mode='Markdown', reply_markup=buttons)
    else:
        await update.message.reply_text(msg, parse_mode='Markdown', reply_markup=buttons)

async def cmd_why(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id  = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text('Usa /why BTC', reply_markup=main_keyboard(chat_id))
        return
    settings = get_user_settings(chat_id)
    result   = analyze_ticker(' '.join(ctx.args), preferred_exchanges=settings['enabled_exchanges'])
    if not result:
        await update.message.reply_text('Sem explicação disponível.', reply_markup=main_keyboard(chat_id))
        return
    lines = [f"*Análise {result['symbol']}*",
             f"• Exchange: {result['exchange']}", f"• Fase: {result['stage']}"]
    lines += [f"• {r}" for r in result.get('reasons', [])]
    await update.message.reply_text('\n'.join(lines), parse_mode='Markdown', reply_markup=main_keyboard(chat_id))

async def cmd_paper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows    = get_open_paper_positions(chat_id)
    text    = '*Paper positions*\n' + ('\n'.join(f"- {r['symbol']} {r['side']} @ {r['entry']}" for r in rows) if rows else 'Sem posições abertas.')
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_keyboard(chat_id))

async def cmd_favorites(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    favs = get_favorites(update.effective_chat.id)
    await update.message.reply_text('*Favoritas*\n' + ('\n'.join(f'• {x}' for x in favs) if favs else 'Sem favoritas.'),
        parse_mode='Markdown', reply_markup=main_keyboard(update.effective_chat.id))

async def cmd_blacklist(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    items = get_blacklist(update.effective_chat.id)
    await update.message.reply_text('*Blacklist*\n' + ('\n'.join(f'• {x}' for x in items) if items else 'Vazia.'),
        parse_mode='Markdown', reply_markup=main_keyboard(update.effective_chat.id))

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('❌', reply_markup=main_keyboard(update.effective_chat.id))
    return ConversationHandler.END


# ─────────────────────────────────────────────────────────────────────────────
# Callbacks inline
# ─────────────────────────────────────────────────────────────────────────────

async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q, data, chat_id = update.callback_query, update.callback_query.data, update.callback_query.message.chat_id
    await q.answer()

    if data.startswith('setlang_'):
        lang = data[8:]
        set_user_language(chat_id, lang)
        await q.edit_message_text(f"{LANGUAGES.get(lang,lang)} ✅")
        await send_welcome(chat_id, q.from_user.first_name, ctx.application)

    elif data.startswith('coin_'):
        symbol = data[5:]
        can, current, max_c = can_add_coin(chat_id)
        if not can:
            await q.edit_message_text(
                f"⚠️ Plano Free limitado a *{max_c} coins*.\n\nUpgrade para Premium para coins ilimitadas! /premium",
                parse_mode='Markdown'
            )
            return
        ex, resolved, _ = get_best_market_for_symbol(symbol, get_user_settings(chat_id)['enabled_exchanges'])
        added = add_to_portfolio(chat_id, resolved or symbol, ex or '')
        await q.edit_message_text(
            ('✅ *' + (resolved or symbol) + '* adicionado ao portfolio! 🔔' if added else 'ℹ️ Já estava no portfolio.'),
            parse_mode='Markdown'
        )

    elif data.startswith('analyze_'):
        symbol   = data[8:]
        settings = get_user_settings(chat_id)
        await q.edit_message_text(f'⏳ A analisar *{symbol}*...', parse_mode='Markdown')
        result = analyze_ticker(symbol, preferred_exchanges=settings['enabled_exchanges'])
        if not result:
            await q.edit_message_text('❌ Erro ao obter dados.')
            return
        msg = format_alert(result, include_news=(get_user_plan(chat_id)=='premium'), lang=get_user_language(chat_id))
        await ctx.application.bot.send_message(chat_id=chat_id, text=msg, parse_mode='Markdown')

    elif data == 'analyze_all_portfolio':
        portfolio = get_portfolio(chat_id)
        await q.edit_message_text(f'⏳ A analisar {len(portfolio)} coins...')
        for p in portfolio[:5]:
            settings = get_user_settings(chat_id)
            result   = analyze_ticker(p['symbol'], preferred_exchanges=settings['enabled_exchanges'])
            if result:
                msg = format_alert(result)
                await ctx.application.bot.send_message(chat_id=chat_id, text=msg, parse_mode='Markdown')

    elif data == 'clear_portfolio':
        n = clear_portfolio(chat_id)
        await q.edit_message_text(f'🗑️ Portfolio limpo ({n} moedas removidas).')

    elif data.startswith('del_alert_'):
        alert_id = int(data[10:])
        deleted  = delete_price_alert(alert_id, chat_id)
        await q.edit_message_text('✅ Alerta removido.' if deleted else '❌ Alerta não encontrado.')

    elif data == 'search_coin':
        await q.edit_message_text('🔍 Usa: `/search PEPE` ou `/search WIF`\n\nProcura em todas as exchanges!', parse_mode='Markdown')

    elif data == 'show_exchanges_coins':
        from market_data import ALL_SUPPORTED_EXCHANGES
        buttons = [[InlineKeyboardButton(f'📡 {ex.upper()}', callback_data=f'browse_ex_{ex}')] for ex in ALL_SUPPORTED_EXCHANGES]
        buttons.append([InlineKeyboardButton('🔙 Voltar', callback_data='back_main')])
        await q.edit_message_text('📡 Escolhe uma exchange:', reply_markup=InlineKeyboardMarkup(buttons))

    elif data.startswith('browse_ex_'):
        from market_data import discover_all_symbols
        ex_id     = data[10:]
        portfolio = [p['symbol'] for p in get_portfolio(chat_id)]
        await q.edit_message_text(f'⏳ A carregar *{ex_id.upper()}*...', parse_mode='Markdown')
        universe = discover_all_symbols([ex_id], min_volume=0)
        symbols  = universe.get(ex_id, [])[:60]
        if not symbols:
            await q.edit_message_text('❌ Sem dados.', reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('🔙', callback_data='show_exchanges_coins')]]))
            return
        buttons, row = [], []
        for sym in symbols:
            label = ('✅ ' if sym in portfolio else '') + sym.replace('/USDT','')
            row.append(InlineKeyboardButton(label, callback_data=f'coin_{sym}'))
            if len(row) == 4:
                buttons.append(row)
                row = []
        if row:
            buttons.append(row)
        buttons.append([InlineKeyboardButton('🔙 Exchanges', callback_data='show_exchanges_coins')])
        await q.edit_message_text(f'📡 *{ex_id.upper()}* — {len(symbols)} coins', parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(buttons))

    elif data.startswith('risk_'):
        update_user_settings(chat_id, risk_profile=data[5:])
        await cmd_settings(update, ctx)

    elif data == 'toggle_alerts':
        s = get_user_settings(chat_id)
        update_user_settings(chat_id, alerts_enabled=0 if s['alerts_enabled'] else 1)
        await cmd_settings(update, ctx)

    elif data == 'toggle_hot':
        s = get_user_settings(chat_id)
        update_user_settings(chat_id, hot_enabled=0 if s['hot_enabled'] else 1)
        await cmd_settings(update, ctx)

    elif data == 'toggle_paper':
        s = get_user_settings(chat_id)
        update_user_settings(chat_id, paper_enabled=0 if s['paper_enabled'] else 1)
        await cmd_settings(update, ctx)

    elif data == 'show_exchanges':
        s       = get_user_settings(chat_id)
        buttons = [[InlineKeyboardButton(('✅ ' if ex in s['enabled_exchanges'] else '') + ex, callback_data=f'toggleex_{ex}')] for ex in DEFAULT_EXCHANGES]
        await q.edit_message_text('📡 Exchanges ativas:', reply_markup=InlineKeyboardMarkup(buttons))

    elif data.startswith('toggleex_'):
        ex      = data[9:]
        s       = get_user_settings(chat_id)
        enabled = list(s['enabled_exchanges'])
        if ex in enabled and len(enabled) > 1:
            enabled.remove(ex)
        elif ex not in enabled:
            enabled.append(ex)
        update_user_settings(chat_id, enabled_exchanges=enabled)
        await cmd_settings(update, ctx)

    elif data == 'back_main':
        await q.edit_message_text('🏠 Menu principal')


# ─────────────────────────────────────────────────────────────────────────────
# Texto livre
# ─────────────────────────────────────────────────────────────────────────────

async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text    = update.message.text.strip()
    low     = text.lower()

    # Atalhos de texto para comandos do menu
    menu_map = {
        t(chat_id,'menu_coins'):     cmd_coins,
        t(chat_id,'menu_portfolio'): cmd_portfolio,
        t(chat_id,'menu_hot'):       cmd_hot,
        t(chat_id,'menu_help'):      cmd_help,
    }
    for key, fn in menu_map.items():
        if text == key:
            await fn(update, ctx)
            return

    if text == t(chat_id, 'menu_analyze'):
        return await cmd_analyze(update, ctx)

    # Comandos de texto shortcuts
    if low.startswith('/fav '):
        sym = text.split(' ', 1)[1].upper()
        add_favorite(chat_id, sym)
        await update.message.reply_text(f'⭐ Favorita: {sym}', reply_markup=main_keyboard(chat_id))
        return
    if low.startswith('/unfav '):
        sym = text.split(' ', 1)[1].upper()
        remove_favorite(chat_id, sym)
        await update.message.reply_text(f'Removida: {sym}', reply_markup=main_keyboard(chat_id))
        return

    # Tenta analisar como coin
    settings = get_user_settings(chat_id)
    result   = analyze_ticker(text, preferred_exchanges=settings['enabled_exchanges'])
    if result:
        await _send_analysis_with_chart(chat_id, result, ctx.application, ctx)
        return

    # Fallback GPT
    reply = await ask_claude(chat_id, f'User wrote: "{text}". Reply briefly as AurumSignal crypto assistant.', ANTHROPIC_API_KEY)
    await update.message.reply_text(reply or '👇', parse_mode='Markdown', reply_markup=main_keyboard(chat_id))


# ─────────────────────────────────────────────────────────────────────────────
# Envio seguro
# ─────────────────────────────────────────────────────────────────────────────

async def safe_send(app: Application, chat_id: int, message: str):
    if is_quiet_hours(chat_id):
        logger.debug(f'Silencioso: {chat_id} — alerta ignorado')
        return
    try:
        await app.bot.send_message(chat_id=chat_id, text=message, parse_mode='Markdown')
    except Forbidden:
        deactivate_user(chat_id)
    except Exception as e:
        logger.error(f'Erro ao enviar para {chat_id}: {e}')


# ─────────────────────────────────────────────────────────────────────────────
# Scheduler
# ─────────────────────────────────────────────────────────────────────────────

async def scheduled_scan(ctx: ContextTypes.DEFAULT_TYPE):
    await run_full_scan(lambda cid, msg: safe_send(ctx.application, cid, msg))

async def scheduled_daily_summary(ctx: ContextTypes.DEFAULT_TYPE):
    ranked = await scan_market_opportunities()
    await send_daily_summary(ctx.application, ranked)

def start_scheduler(job_queue):
    logger.info(f'⏰ Scheduler: scan a cada {CHECK_INTERVAL_MINUTES} min')
    job_queue.run_repeating(scheduled_scan, interval=CHECK_INTERVAL_MINUTES * 60, first=10)
    # Resumo diário às 8:00 UTC
    from datetime import time as dtime
    job_queue.run_daily(scheduled_daily_summary, time=dtime(hour=8, minute=0))

async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error('Unhandled exception: %s', context.error)


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main():
    setup_logging()
    init_db()
    init_price_alerts_table()
    init_performance_table()
    init_firebase()

    if not TELEGRAM_BOT_TOKEN:
        logger.error('❌ Configura TELEGRAM_BOT_TOKEN em .env!')
        return

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler('analise', cmd_analyze)],
        states={WAITING_COIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_coin)]},
        fallbacks=[CommandHandler('cancelar', cancel)],
    )

    cmds = [
        ('start',       cmd_start),
        ('help',        cmd_help),
        ('ajuda',       cmd_help),
        ('coins',       cmd_coins),
        ('portfolio',   cmd_portfolio),
        ('hot',         cmd_hot),
        ('scan',        cmd_scan),
        ('top',         cmd_top),
        ('market',      cmd_market),
        ('signals',     cmd_signals),
        ('alertas',     cmd_alertas),
        ('alerta',      cmd_alertas),
        ('performance', cmd_performance),
        ('silencio',    cmd_silencio),
        ('premium',     cmd_premium),
        ('status',      cmd_status),
        ('settings',    cmd_settings),
        ('why',         cmd_why),
        ('paper',       cmd_paper),
        ('favorites',   cmd_favorites),
        ('blacklist',   cmd_blacklist),
        ('lingua',      cmd_language),
        ('language',    cmd_language),
        ('search',      cmd_search),
    ]
    for cmd, fn in cmds:
        app.add_handler(CommandHandler(cmd, fn))
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(on_error)
    start_scheduler(app.job_queue)

    logger.info('💎 AurumSignal v2.0 online!')
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
