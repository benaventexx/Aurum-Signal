"""
main.py — Runner principal do Crypto Bot

Executa análises periódicas e envia alertas quando há sinais de qualidade.

Uso:
    python main.py                  # executa continuamente
    python main.py --once           # executa uma vez e sai
    python main.py --symbol BTC/USDT --once   # só um par
    python main.py --retrain        # força re-treino dos modelos ML
"""

import argparse
import logging
import schedule
import time
import sys
from datetime import datetime

import colorlog

from config   import SYMBOLS, CHECK_INTERVAL_MINUTES
from signals  import analyze_symbol, should_send_alert
from notifier import notify, send_startup_message


# ─────────────────────────────────────────────────────────────────────────────
# Logging colorido
# ─────────────────────────────────────────────────────────────────────────────

def setup_logging():
    handler = colorlog.StreamHandler()
    handler.setFormatter(colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s [%(levelname)s]%(reset)s %(message)s",
        datefmt="%H:%M:%S",
        log_colors={
            "DEBUG":   "cyan",
            "INFO":    "white",
            "WARNING": "yellow",
            "ERROR":   "red",
            "CRITICAL":"bold_red",
        },
    ))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


# ─────────────────────────────────────────────────────────────────────────────
# Lógica principal
# ─────────────────────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)


def run_analysis(symbols: list = None, retrain: bool = False):
    """Analisa todos os símbolos e envia alertas se necessário."""
    symbols = symbols or SYMBOLS
    now     = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    logger.info(f"\n{'═'*50}")
    logger.info(f"🔍 Início da análise — {now}")
    logger.info(f"{'═'*50}")

    signals_sent = 0
    results      = []

    for symbol in symbols:
        try:
            result = analyze_symbol(symbol)
            if result is None:
                continue

            results.append(result)

            if should_send_alert(result):
                logger.info(
                    f"🚨 ALERTA {result['signal']} {result['emoji']} "
                    f"{symbol} | confiança={result['confidence']}%"
                )
                status = notify(result)
                signals_sent += 1
                logger.info(f"   📤 Telegram: {'✅' if status['telegram'] else '❌'} | "
                             f"WhatsApp: {'✅' if status['whatsapp'] else '❌'}")
            else:
                logger.info(
                    f"💤 {symbol}: {result['signal']} {result['emoji']} "
                    f"— confiança {result['confidence']}% (abaixo do limiar)"
                )

        except Exception as e:
            logger.error(f"💥 Erro ao processar {symbol}: {e}", exc_info=True)

    # Sumário
    logger.info(f"\n{'─'*50}")
    logger.info(f"✅ Análise concluída: {len(results)}/{len(symbols)} pares | {signals_sent} alertas enviados")
    logger.info(f"{'─'*50}\n")

    return results


def print_summary(results: list):
    """Imprime sumário no terminal."""
    if not results:
        return

    print(f"\n{'═'*60}")
    print(f"  SUMÁRIO — {datetime.utcnow().strftime('%H:%M UTC')}")
    print(f"{'═'*60}")
    print(f"  {'Símbolo':<15} {'Sinal':<8} {'Confiança':>10} {'RSI':>6} {'ML':>8} {'F&G':>5}")
    print(f"  {'─'*55}")
    for r in results:
        print(
            f"  {r['symbol']:<15} "
            f"{r['emoji']} {r['signal']:<6} "
            f"{r['confidence']:>9}% "
            f"{r['rsi']:>6.1f} "
            f"{r['ml_direction']:>8} "
            f"{r['fng_value']:>5}"
        )
    print(f"{'═'*60}\n")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="Crypto Signal Bot")
    parser.add_argument("--once",    action="store_true", help="Executa uma vez e sai")
    parser.add_argument("--retrain", action="store_true", help="Força re-treino dos modelos ML")
    parser.add_argument("--symbol",  type=str, default=None, help="Analisa apenas este par (ex: BTC/USDT)")
    args = parser.parse_args()

    symbols = [args.symbol] if args.symbol else SYMBOLS

    # Re-treino forçado
    if args.retrain:
        logger.info("🏋️  Forçando re-treino de todos os modelos ML...")
        from market_data import fetch_ohlcv
        from indicators  import add_indicators
        from ml_model    import train_model
        for sym in symbols:
            df = fetch_ohlcv(sym)
            if not df.empty:
                df = add_indicators(df)
                train_model(df, sym)
        logger.info("✅ Re-treino concluído.")
        if args.once:
            sys.exit(0)

    # Execução única
    if args.once:
        results = run_analysis(symbols)
        print_summary(results)
        return

    # ── Modo contínuo ──────────────────────────────────────────────────────
    logger.info(f"🤖 Crypto Bot iniciado!")
    logger.info(f"   Pares:     {', '.join(symbols)}")
    logger.info(f"   Intervalo: {CHECK_INTERVAL_MINUTES} minutos")
    logger.info(f"   Pressiona Ctrl+C para parar.\n")

    send_startup_message()

    # Executa imediatamente e depois agenda
    results = run_analysis(symbols)
    print_summary(results)

    schedule.every(CHECK_INTERVAL_MINUTES).minutes.do(
        lambda: print_summary(run_analysis(symbols))
    )

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        logger.info("\n👋 Bot parado pelo utilizador.")


if __name__ == "__main__":
    main()
