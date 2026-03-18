"""
notifier.py — Envio de alertas para Telegram e WhatsApp (Twilio)
"""

import logging
import asyncio
import requests

from config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
    TWILIO_FROM_WHATSAPP, YOUR_WHATSAPP_NUMBER,
    ENABLE_TELEGRAM, ENABLE_WHATSAPP,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Formatação da mensagem
# ─────────────────────────────────────────────────────────────────────────────

def format_message(result: dict) -> str:
    """Formata o resultado da análise numa mensagem legível."""

    signal   = result["signal"]
    emoji    = result["emoji"]
    symbol   = result["symbol"]
    price    = result["price"]
    conf     = result["confidence"]
    ml_dir   = result["ml_direction"]
    ml_conf  = result["ml_confidence"]
    rsi      = result["rsi"]
    bb_pct   = result["bb_pct"]
    vol      = result["vol_ratio"]
    fng_v    = result["fng_value"]
    fng_l    = result["fng_label"]
    fng_e    = result["fng_emoji"]
    ob_imb   = result["ob_imbalance"]
    ch_1h    = result["change_1h"]
    ch_24h   = result["change_24h"]
    ts       = result["timestamp"]

    # Direção ML em PT
    ml_pt = {"UP": "SUBIDA ⬆", "DOWN": "DESCIDA ⬇", "NEUTRO": "NEUTRO ↔"}.get(ml_dir, ml_dir)

    # Emoji da variação
    def ch_emoji(v): return "📈" if v > 0 else ("📉" if v < 0 else "➖")

    # Barra de confiança visual
    filled = int(conf / 10)
    bar    = "█" * filled + "░" * (10 - filled)

    # Formata preço sem notação científica
    if price >= 1:
        price_str = f"${price:,.2f}"
    else:
        price_str = f"${price:.8f}"

    msg = (
        f"{emoji} *SINAL: {signal}* — {symbol}\n"
        f"{'─' * 32}\n"
        f"💰 Preço: *{price_str}*\n"
        f"   1h:  {ch_emoji(ch_1h)} {ch_1h:+.2f}%\n"
        f"   24h: {ch_emoji(ch_24h)} {ch_24h:+.2f}%\n\n"
        f"📊 *Indicadores Técnicos*\n"
        f"  • RSI 14: {rsi:.1f}\n"
        f"  • Bollinger: {bb_pct:.0%} da banda\n"
        f"  • Volume: {vol:.1f}x (vs média)\n\n"
        f"🤖 *Machine Learning*\n"
        f"  • Previsão: {ml_pt}\n"
        f"  • Confiança ML: {ml_conf:.1f}%\n\n"
        f"📖 *Order Book*\n"
        f"  • Pressão: {ob_imb:+.1f}% "
        f"({'compradores' if ob_imb > 0 else 'vendedores'})\n\n"
        f"{fng_e} *Mercado:* {fng_l} ({fng_v}/100)\n\n"
        f"🎯 *Confiança Total: {conf}%*\n"
        f"  [{bar}]\n\n"
        f"⏰ {ts}\n"
        f"⚠️ _Apenas informativo. Não é conselho financeiro._"
    )
    return msg


def format_message_plain(result: dict) -> str:
    """Versão sem Markdown (para WhatsApp)."""
    msg = format_message(result)
    # Remove formatação Markdown
    for char in ["*", "_", "`"]:
        msg = msg.replace(char, "")
    return msg


# ─────────────────────────────────────────────────────────────────────────────
# Telegram
# ─────────────────────────────────────────────────────────────────────────────

def send_telegram(message: str) -> bool:
    """Envia mensagem via Bot do Telegram."""
    if not ENABLE_TELEGRAM:
        return True

    if TELEGRAM_BOT_TOKEN == "SEU_TOKEN_AQUI" or TELEGRAM_CHAT_ID == "SEU_CHAT_ID_AQUI":
        logger.warning("⚠️  Telegram não configurado — verifica config.py")
        return False

    url     = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id":    TELEGRAM_CHAT_ID,
        "text":       message,
        "parse_mode": "Markdown",
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
        logger.info("✅ Mensagem enviada para Telegram")
        return True
    except Exception as e:
        logger.error(f"❌ Erro Telegram: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# WhatsApp via Twilio
# ─────────────────────────────────────────────────────────────────────────────

def send_whatsapp(message: str) -> bool:
    """Envia mensagem via WhatsApp (Twilio Sandbox)."""
    if not ENABLE_WHATSAPP:
        return True

    if "SEU_" in TWILIO_ACCOUNT_SID or "XXXXXXXXX" in YOUR_WHATSAPP_NUMBER:
        logger.warning("⚠️  WhatsApp não configurado — verifica config.py")
        return False

    url  = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    data = {
        "From": TWILIO_FROM_WHATSAPP,
        "To":   YOUR_WHATSAPP_NUMBER,
        "Body": message,
    }
    try:
        r = requests.post(url, data=data, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN), timeout=10)
        r.raise_for_status()
        logger.info("✅ Mensagem enviada para WhatsApp")
        return True
    except Exception as e:
        logger.error(f"❌ Erro WhatsApp: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Envio combinado
# ─────────────────────────────────────────────────────────────────────────────

def notify(result: dict) -> dict:
    """
    Envia alerta para Telegram e/ou WhatsApp.
    Retorna dict com status de cada canal.
    """
    msg_md    = format_message(result)
    msg_plain = format_message_plain(result)

    tg_ok  = send_telegram(msg_md)
    wpp_ok = send_whatsapp(msg_plain)

    return {"telegram": tg_ok, "whatsapp": wpp_ok}


def send_startup_message():
    """Mensagem de arranque do bot."""
    msg = (
        "🤖 *Crypto Bot iniciado!*\n"
        "─────────────────────────\n"
        "✅ Monitoramento ativo\n"
        "📊 Análise: Indicadores + ML + Sentimento\n"
        "📲 Alertas: Telegram + WhatsApp\n\n"
        "_Aguarda sinais..._"
    )
    send_telegram(msg)
    send_whatsapp(msg.replace("*", "").replace("_", ""))
