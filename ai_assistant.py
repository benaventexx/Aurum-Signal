"""
ai_assistant.py — ChatGPT (OpenAI GPT-4o) para respostas inteligentes multi-idioma
"""
from __future__ import annotations
import logging
import time
import requests
from database import get_user_language

logger = logging.getLogger(__name__)

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

LANGUAGES = {
    "pt": "🇵🇹 Português",
    "en": "🇬🇧 English",
    "es": "🇪🇸 Español",
    "fr": "🇫🇷 Français",
    "de": "🇩🇪 Deutsch",
    "it": "🇮🇹 Italiano",
    "ru": "🇷🇺 Русский",
    "zh": "🇨🇳 中文",
    "ja": "🇯🇵 日本語",
    "ar": "🇸🇦 العربية",
}

LANGUAGE_NAMES = {
    "pt": "European Portuguese",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "ru": "Russian",
    "zh": "Chinese (Simplified)",
    "ja": "Japanese",
    "ar": "Arabic",
}

STATIC_TEXTS = {
    "pt": {
        "welcome_title":  "Bem-vindo ao AurumSignal! 💎",
        "welcome_body": (
            "Sou o teu assistente de sinais de criptomoedas com IA.\n\n"
            "📊 Analiso o mercado 24/7 com:\n"
            "  • Indicadores técnicos (RSI, MACD, Bollinger)\n"
            "  • Machine Learning\n"
            "  • Sentimento de mercado\n"
            "  • Análise de Order Book\n\n"
            "💼 Gere o teu portfolio e recebe alertas automáticos!\n\n"
            "Usa o menu abaixo para começar 👇"
        ),
        "commands": (
            "📋 *Comandos disponíveis:*\n\n"
            "📊 /coins — Ver todas as coins\n"
            "💼 /portfolio — Gerir o teu portfolio\n"
            "🔥 /hot — Coins em destaque agora\n"
            "🔍 /analise — Analisar qualquer coin\n"
            "📈 /scan BTC — Análise rápida\n"
            "🏆 /top — Melhores oportunidades\n"
            "📰 /market — Resumo do mercado\n"
            "⚙️ /settings — Preferências\n"
            "🌍 /lingua — Mudar idioma\n"
            "❓ /ajuda — Ajuda"
        ),
        "menu_coins":     "📊 Ver Coins",
        "menu_portfolio": "💼 Meu Portfolio",
        "menu_hot":       "🔥 Em Destaque",
        "menu_analyze":   "🔍 Analisar Coin",
        "menu_language":  "🌍 Idioma",
        "menu_help":      "❓ Ajuda",
        "analyzing":      "⏳ A analisar *{symbol}*... aguarda um momento.",
        "no_signal":      "😴 Nenhuma coin com sinal forte agora. Mercado neutro.",
        "portfolio_empty":"💼 O teu portfolio está vazio! Adiciona coins para receberes alertas.",
        "added_coin":     "✅ *{symbol}* adicionado! Vais receber alertas automáticos. 🔔",
        "removed_coin":   "🗑️ *{symbol}* removido do portfolio.",
        "already_added":  "ℹ️ *{symbol}* já está no teu portfolio.",
        "add_to_port":    "➕ Adicionar ao Portfolio",
        "remove_port":    "🗑️ Remover do Portfolio",
        "refresh":        "🔄 Atualizar",
        "back":           "🔙 Voltar",
        "add_coin":       "➕ Adicionar Coin",
        "write_coin":     "🔍 Escreve o nome da coin (ex: BTC, ETH, PEPE):",
        "coin_not_found": "❌ Coin *{symbol}* não encontrada em nenhuma exchange.",
        "select_language":"🌍 Escolhe o teu idioma:",
        "language_set":   "✅ Idioma alterado!",
        "portfolio_title":"💼 *O teu Portfolio*",
        "hot_title":      "🔥 *Em Destaque*",
        "portfolio_alert":"📌 *Alerta do teu Portfolio*",
        "broadcast_alert":"📡 *Sinal para todos*",
        "disclaimer":     "⚠️ _Apenas informativo. Não é conselho financeiro._",
        "confirm_add":    "Queres adicionar *{symbol}* ao teu portfolio?",
        "yes_add":        "✅ Sim, adicionar",
        "no":             "❌ Não",
    },
    "en": {
        "welcome_title":  "Welcome to AurumSignal! 💎",
        "welcome_body": (
            "I'm your AI-powered crypto signal assistant.\n\n"
            "📊 I analyze the market 24/7 with:\n"
            "  • Technical indicators (RSI, MACD, Bollinger)\n"
            "  • Machine Learning\n"
            "  • Market sentiment\n"
            "  • Order Book analysis\n\n"
            "💼 Manage your portfolio and get automatic alerts!\n\n"
            "Use the menu below to get started 👇"
        ),
        "commands": (
            "📋 *Available commands:*\n\n"
            "📊 /coins — Browse all coins\n"
            "💼 /portfolio — Manage your portfolio\n"
            "🔥 /hot — Hot coins right now\n"
            "🔍 /analise — Analyze any coin\n"
            "📈 /scan BTC — Quick analysis\n"
            "🏆 /top — Best opportunities\n"
            "📰 /market — Market summary\n"
            "⚙️ /settings — Preferences\n"
            "🌍 /lingua — Change language\n"
            "❓ /ajuda — Help"
        ),
        "menu_coins":     "📊 Coins",
        "menu_portfolio": "💼 My Portfolio",
        "menu_hot":       "🔥 Hot Coins",
        "menu_analyze":   "🔍 Analyze",
        "menu_language":  "🌍 Language",
        "menu_help":      "❓ Help",
        "analyzing":      "⏳ Analyzing *{symbol}*... please wait.",
        "no_signal":      "😴 No strong signals right now. Market is neutral.",
        "portfolio_empty":"💼 Your portfolio is empty! Add coins to receive alerts.",
        "added_coin":     "✅ *{symbol}* added! You'll receive automatic alerts. 🔔",
        "removed_coin":   "🗑️ *{symbol}* removed from portfolio.",
        "already_added":  "ℹ️ *{symbol}* is already in your portfolio.",
        "add_to_port":    "➕ Add to Portfolio",
        "remove_port":    "🗑️ Remove from Portfolio",
        "refresh":        "🔄 Refresh",
        "back":           "🔙 Back",
        "add_coin":       "➕ Add Coin",
        "write_coin":     "🔍 Type the coin name (e.g. BTC, ETH, PEPE):",
        "coin_not_found": "❌ Coin *{symbol}* not found on any exchange.",
        "select_language":"🌍 Choose your language:",
        "language_set":   "✅ Language changed!",
        "portfolio_title":"💼 *Your Portfolio*",
        "hot_title":      "🔥 *Hot Coins*",
        "portfolio_alert":"📌 *Portfolio Alert*",
        "broadcast_alert":"📡 *Signal for all users*",
        "disclaimer":     "⚠️ _For information only. Not financial advice._",
        "confirm_add":    "Add *{symbol}* to your portfolio?",
        "yes_add":        "✅ Yes, add it",
        "no":             "❌ No",
    },
    "es": {
        "welcome_title":  "¡Bienvenido a AurumSignal! 💎",
        "welcome_body": (
            "Soy tu asistente de señales crypto con IA.\n\n"
            "📊 Analizo el mercado 24/7 con indicadores técnicos,\n"
            "Machine Learning y sentimiento de mercado.\n\n"
            "💼 ¡Gestiona tu portfolio y recibe alertas!\n\n"
            "Usa el menú de abajo para empezar 👇"
        ),
        "commands": (
            "📋 *Comandos disponibles:*\n\n"
            "📊 /coins — Ver monedas\n"
            "💼 /portfolio — Gestionar portfolio\n"
            "🔥 /hot — Monedas destacadas\n"
            "🔍 /analise — Analizar moneda\n"
            "📈 /scan BTC — Análisis rápido\n"
            "🏆 /top — Mejores oportunidades\n"
            "⚙️ /settings — Preferencias\n"
            "🌍 /lingua — Cambiar idioma\n"
            "❓ /ajuda — Ayuda"
        ),
        "menu_coins":     "📊 Ver Monedas",
        "menu_portfolio": "💼 Mi Portfolio",
        "menu_hot":       "🔥 Destacadas",
        "menu_analyze":   "🔍 Analizar",
        "menu_language":  "🌍 Idioma",
        "menu_help":      "❓ Ayuda",
        "analyzing":      "⏳ Analizando *{symbol}*...",
        "no_signal":      "😴 Sin señales fuertes ahora. Mercado neutro.",
        "portfolio_empty":"💼 Tu portfolio está vacío. ¡Añade monedas!",
        "added_coin":     "✅ *{symbol}* añadido al portfolio. 🔔",
        "removed_coin":   "🗑️ *{symbol}* eliminado.",
        "already_added":  "ℹ️ *{symbol}* ya está en tu portfolio.",
        "add_to_port":    "➕ Añadir al Portfolio",
        "remove_port":    "🗑️ Eliminar",
        "refresh":        "🔄 Actualizar",
        "back":           "🔙 Volver",
        "add_coin":       "➕ Añadir",
        "write_coin":     "🔍 Escribe el nombre (ej: BTC, ETH):",
        "coin_not_found": "❌ Moneda *{symbol}* no encontrada.",
        "select_language":"🌍 Elige tu idioma:",
        "language_set":   "✅ ¡Idioma cambiado!",
        "portfolio_title":"💼 *Tu Portfolio*",
        "hot_title":      "🔥 *Destacadas*",
        "portfolio_alert":"📌 *Alerta Portfolio*",
        "broadcast_alert":"📡 *Señal para todos*",
        "disclaimer":     "⚠️ _Solo informativo. No es asesoramiento financiero._",
        "confirm_add":    "¿Añadir *{symbol}* al portfolio?",
        "yes_add":        "✅ Sí",
        "no":             "❌ No",
    },
}

for lang in LANGUAGES:
    if lang not in STATIC_TEXTS:
        STATIC_TEXTS[lang] = STATIC_TEXTS["en"]


def t(chat_id: int, key: str, **kwargs) -> str:
    """Obtém texto traduzido para o idioma do utilizador."""
    lang  = get_user_language(chat_id)
    texts = STATIC_TEXTS.get(lang, STATIC_TEXTS["en"])
    text  = texts.get(key, STATIC_TEXTS["en"].get(key, key))
    if kwargs:
        try:
            text = text.format(**kwargs)
        except Exception:
            pass
    return text


async def ask_gpt(chat_id: int, prompt: str, openai_key: str) -> str | None:
    """
    Usa o ChatGPT (GPT-4o) para gerar respostas inteligentes.
    Tenta até 2 vezes com espera em caso de rate limit (429).
    """
    if not openai_key or openai_key in ("SUA_CHAVE_OPENAI_AQUI", ""):
        return None

    lang      = get_user_language(chat_id)
    lang_name = LANGUAGE_NAMES.get(lang, "English")

    system_prompt = (
        f"You are AurumSignal 💎, a premium AI crypto signal assistant on Telegram. "
        f"Always respond in {lang_name}. "
        f"Be concise, warm, and professional. Use emojis sparingly. "
        f"Format for Telegram: use *bold* and _italic_ markdown. "
        f"Never give specific financial advice — always add a short disclaimer."
    )

    for attempt in range(2):
        try:
            resp = requests.post(
                OPENAI_API_URL,
                headers={
                    "Content-Type":  "application/json",
                    "Authorization": f"Bearer {openai_key}",
                },
                json={
                    "model":      "gpt-4o",
                    "max_tokens": 500,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user",   "content": prompt},
                    ],
                },
                timeout=15,
            )

            if resp.status_code == 429:
                # Rate limit — espera e tenta novamente
                wait = 20 * (attempt + 1)
                logger.warning(f"OpenAI rate limit (429). A aguardar {wait}s...")
                time.sleep(wait)
                continue

            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

        except requests.exceptions.HTTPError as e:
            if "429" in str(e) and attempt == 0:
                time.sleep(20)
                continue
            logger.warning(f"OpenAI HTTP error: {e}")
            return None
        except Exception as e:
            logger.warning(f"OpenAI error: {e}")
            return None

    logger.warning("OpenAI: máximo de tentativas atingido. A usar texto estático.")
    return None


# Alias para compatibilidade — bot.py chama ask_claude
ask_claude = ask_gpt
