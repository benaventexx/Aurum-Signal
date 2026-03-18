"""
performance.py — 📈 Histórico e performance dos sinais

Regista cada sinal enviado e verifica mais tarde se estava correto.
Mostra estatísticas: % de acerto, melhor coin, melhor exchange, etc.
"""
from __future__ import annotations
import logging
import sqlite3
from datetime import datetime, timedelta
from config import DB_FILE

logger = logging.getLogger(__name__)


def init_performance_table():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS signal_performance (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id      INTEGER,
                exchange     TEXT,
                symbol       TEXT,
                signal       TEXT,         -- BUY / SELL
                entry_price  REAL,
                tp1          REAL,
                tp2          REAL,
                stop_loss    REAL,
                confidence   INTEGER,
                signal_at    TEXT,
                -- Resultado (preenchido pelo verificador automático)
                result       TEXT DEFAULT 'pending',  -- pending/win/loss/partial
                exit_price   REAL DEFAULT 0,
                pnl_pct      REAL DEFAULT 0,
                checked_at   TEXT,
                check_hours  INTEGER DEFAULT 4   -- verificar após N horas
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_perf_pending ON signal_performance(result, check_hours, signal_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_perf_user ON signal_performance(chat_id, signal_at)")


def log_signal_for_tracking(
    chat_id: int, exchange: str, symbol: str, signal: str,
    entry: float, tp1: float, tp2: float, sl: float, confidence: int,
    check_hours: int = 4,
):
    """Regista um sinal para verificação futura."""
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            INSERT INTO signal_performance
            (chat_id, exchange, symbol, signal, entry_price, tp1, tp2, stop_loss,
             confidence, signal_at, result, check_hours)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            chat_id, exchange, symbol, signal, entry, tp1, tp2, sl,
            confidence, datetime.utcnow().isoformat(), 'pending', check_hours,
        ))


def get_pending_checks() -> list[dict]:
    """Retorna sinais que já passaram o tempo de verificação."""
    cutoff = datetime.utcnow()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT * FROM signal_performance
            WHERE result='pending'
            AND datetime(signal_at, '+' || check_hours || ' hours') <= ?
        """, (cutoff.isoformat(),)).fetchall()
    return [dict(r) for r in rows]


def update_signal_result(signal_id: int, current_price: float):
    """Verifica e atualiza o resultado de um sinal."""
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM signal_performance WHERE id=?", (signal_id,)
        ).fetchone()

    if not row:
        return

    entry  = row['entry_price']
    tp1    = row['tp1']
    sl     = row['stop_loss']
    signal = row['signal']

    if entry <= 0:
        result  = 'unknown'
        pnl_pct = 0.0
    elif signal == 'BUY':
        pnl_pct = (current_price - entry) / entry * 100
        if current_price >= tp1 and tp1 > 0:
            result = 'win'
        elif sl > 0 and current_price <= sl:
            result = 'loss'
        else:
            result = 'partial' if pnl_pct > 0 else 'loss'
    else:  # SELL
        pnl_pct = (entry - current_price) / entry * 100
        if current_price <= tp1 and tp1 > 0:
            result = 'win'
        elif sl > 0 and current_price >= sl:
            result = 'loss'
        else:
            result = 'partial' if pnl_pct > 0 else 'loss'

    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            UPDATE signal_performance
            SET result=?, exit_price=?, pnl_pct=?, checked_at=?
            WHERE id=?
        """, (result, current_price, round(pnl_pct, 2), datetime.utcnow().isoformat(), signal_id))


def get_user_stats(chat_id: int, days: int = 30) -> dict:
    """Estatísticas de performance do utilizador."""
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT * FROM signal_performance
            WHERE chat_id=? AND result != 'pending' AND signal_at >= ?
        """, (chat_id, since)).fetchall()

    if not rows:
        return {'total': 0, 'wins': 0, 'losses': 0, 'winrate': 0, 'avg_pnl': 0, 'best': None, 'worst': None}

    total   = len(rows)
    wins    = sum(1 for r in rows if r['result'] == 'win')
    losses  = sum(1 for r in rows if r['result'] == 'loss')
    pnls    = [r['pnl_pct'] for r in rows if r['result'] != 'pending']
    avg_pnl = round(sum(pnls) / len(pnls), 2) if pnls else 0
    winrate = round(wins / total * 100, 1) if total else 0

    sorted_pnl = sorted(rows, key=lambda r: r['pnl_pct'])
    best  = dict(sorted_pnl[-1]) if sorted_pnl else None
    worst = dict(sorted_pnl[0])  if sorted_pnl else None

    # Por coin
    coin_stats: dict[str, dict] = {}
    for r in rows:
        sym = r['symbol']
        if sym not in coin_stats:
            coin_stats[sym] = {'wins': 0, 'total': 0}
        coin_stats[sym]['total'] += 1
        if r['result'] == 'win':
            coin_stats[sym]['wins'] += 1

    best_coin = max(coin_stats, key=lambda s: coin_stats[s]['wins'] / max(coin_stats[s]['total'], 1), default=None)

    return {
        'total':    total,
        'wins':     wins,
        'losses':   losses,
        'partial':  total - wins - losses,
        'winrate':  winrate,
        'avg_pnl':  avg_pnl,
        'best':     best,
        'worst':    worst,
        'best_coin':best_coin,
        'days':     days,
    }


def format_performance_message(stats: dict) -> str:
    """Formata mensagem de estatísticas."""
    if stats['total'] == 0:
        return (
            "📈 *Histórico de Performance*\n\n"
            "Ainda sem sinais registados.\n"
            "Os resultados aparecem aqui após o bot enviar alertas!"
        )

    emoji_wr = '🟢' if stats['winrate'] >= 60 else ('🟡' if stats['winrate'] >= 45 else '🔴')
    emoji_pnl = '📈' if stats['avg_pnl'] >= 0 else '📉'

    best_str  = f"{stats['best']['symbol']}  {stats['best']['pnl_pct']:+.1f}%" if stats.get('best')  else 'N/A'
    worst_str = f"{stats['worst']['symbol']} {stats['worst']['pnl_pct']:+.1f}%" if stats.get('worst') else 'N/A'

    bar_filled = int(stats['winrate'] / 10)
    bar        = '█' * bar_filled + '░' * (10 - bar_filled)

    return (
        f"📈 *Histórico de Performance* _{stats['days']} dias_\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 Total de sinais: *{stats['total']}*\n"
        f"{emoji_wr} Win Rate: *{stats['winrate']}%*\n"
        f"`[{bar}]`\n\n"
        f"✅ Wins: *{stats['wins']}*\n"
        f"❌ Losses: *{stats['losses']}*\n"
        f"➡️ Parciais: *{stats['partial']}*\n\n"
        f"{emoji_pnl} PnL médio: *{stats['avg_pnl']:+.2f}%*\n\n"
        f"🏆 Melhor: *{best_str}*\n"
        f"💀 Pior: *{worst_str}*\n"
        f"⭐ Coin favorita: *{stats.get('best_coin', 'N/A')}*\n\n"
        f"_⚠️ Apenas informativo. Não é conselho financeiro._"
    )
