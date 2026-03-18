"""
price_alerts.py — ⏰ Alertas de preço personalizados

Utilizador define: "avisa-me quando BTC chegar a $95000"
O bot verifica a cada scan e envia alerta quando o preço cruza o valor.
"""
from __future__ import annotations
import logging
import sqlite3
from datetime import datetime
from config import DB_FILE

logger = logging.getLogger(__name__)


def init_price_alerts_table():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS price_alerts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id     INTEGER NOT NULL,
                symbol      TEXT NOT NULL,
                target      REAL NOT NULL,
                direction   TEXT NOT NULL,   -- 'above' ou 'below'
                note        TEXT DEFAULT '',
                triggered   INTEGER DEFAULT 0,
                created_at  TEXT,
                triggered_at TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pa_active ON price_alerts(triggered, symbol)")


def add_price_alert(chat_id: int, symbol: str, target: float, direction: str, note: str = '') -> int:
    """Cria um novo alerta de preço. Retorna o ID."""
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute(
            "INSERT INTO price_alerts (chat_id, symbol, target, direction, note, triggered, created_at) VALUES (?,?,?,?,?,0,?)",
            (chat_id, symbol.upper(), target, direction, note, datetime.utcnow().isoformat())
        )
        return cur.lastrowid


def get_user_price_alerts(chat_id: int) -> list[dict]:
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM price_alerts WHERE chat_id=? AND triggered=0 ORDER BY created_at DESC",
            (chat_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def delete_price_alert(alert_id: int, chat_id: int) -> bool:
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute(
            "DELETE FROM price_alerts WHERE id=? AND chat_id=?",
            (alert_id, chat_id)
        )
    return cur.rowcount > 0


def get_active_alerts_for_symbol(symbol: str) -> list[dict]:
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM price_alerts WHERE symbol=? AND triggered=0",
            (symbol.upper(),)
        ).fetchall()
    return [dict(r) for r in rows]


def mark_triggered(alert_id: int):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "UPDATE price_alerts SET triggered=1, triggered_at=? WHERE id=?",
            (datetime.utcnow().isoformat(), alert_id)
        )


def check_price_alerts(symbol: str, current_price: float) -> list[dict]:
    """
    Verifica alertas ativos para este símbolo.
    Retorna lista de alertas que foram acionados.
    """
    triggered = []
    alerts    = get_active_alerts_for_symbol(symbol)
    for alert in alerts:
        hit = False
        if alert['direction'] == 'above' and current_price >= alert['target']:
            hit = True
        elif alert['direction'] == 'below' and current_price <= alert['target']:
            hit = True
        if hit:
            mark_triggered(alert['id'])
            triggered.append(alert)
    return triggered


def format_price_alert_message(alert: dict, current_price: float) -> str:
    """Formata a mensagem de alerta de preço."""
    sym    = alert['symbol']
    target = alert['target']
    direct = '🔼 subiu acima de' if alert['direction'] == 'above' else '🔽 caiu abaixo de'
    note   = f"\n📝 _{alert['note']}_" if alert.get('note') else ''

    if current_price >= 1:
        price_str  = f"${current_price:,.4f}"
        target_str = f"${target:,.4f}"
    else:
        price_str  = f"${current_price:.8f}"
        target_str = f"${target:.8f}"

    return (
        f"🔔 *ALERTA DE PREÇO*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💎 *{sym}* {direct} *{target_str}*\n"
        f"💰 Preço atual: *{price_str}*{note}\n\n"
        f"⚠️ _Apenas informativo. Não é conselho financeiro._"
    )


def parse_price_alert_command(text: str) -> dict | None:
    """
    Faz parse de comandos como:
      /alerta BTC 95000
      /alerta ETH acima 3500
      /alerta SOL abaixo 100 tomar lucro
    Retorna dict com symbol, target, direction, note ou None se inválido.
    """
    parts = text.strip().split()
    if len(parts) < 3:
        return None

    symbol = parts[1].upper()
    if '/' not in symbol:
        symbol = symbol + '/USDT'

    # /alerta BTC 95000  →  acima ou abaixo automaticamente
    # /alerta BTC acima 95000
    # /alerta BTC abaixo 90000 nota aqui
    try:
        if parts[2].lower() in ('acima', 'above', '>'):
            direction = 'above'
            target    = float(parts[3])
            note      = ' '.join(parts[4:]) if len(parts) > 4 else ''
        elif parts[2].lower() in ('abaixo', 'below', '<'):
            direction = 'below'
            target    = float(parts[3])
            note      = ' '.join(parts[4:]) if len(parts) > 4 else ''
        else:
            target    = float(parts[2])
            direction = 'above'   # padrão: alerta quando chegar acima
            note      = ' '.join(parts[3:]) if len(parts) > 3 else ''
        return {'symbol': symbol, 'target': target, 'direction': direction, 'note': note}
    except (ValueError, IndexError):
        return None
