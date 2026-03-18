"""SQLite helpers para utilizadores, sinais e preferências."""
from __future__ import annotations
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from config import DB_FILE, DEFAULT_EXCHANGES

logger = logging.getLogger(__name__)

@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys = ON')
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                joined_at TEXT,
                active INTEGER DEFAULT 1,
                language TEXT DEFAULT 'pt',
                min_confidence INTEGER DEFAULT 62,
                alerts_enabled INTEGER DEFAULT 1,
                hot_enabled INTEGER DEFAULT 1,
                risk_profile TEXT DEFAULT 'balanced',
                enabled_exchanges TEXT DEFAULT '[]',
                alert_types TEXT DEFAULT '["breakout","trend","volume","reversal","pullback"]',
                quiet_hours_start INTEGER DEFAULT -1,
                quiet_hours_end INTEGER DEFAULT -1,
                plan TEXT DEFAULT 'free',
                max_coins INTEGER DEFAULT 3,
                paper_enabled INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS portfolio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                symbol TEXT,
                exchange TEXT,
                added_at TEXT,
                UNIQUE(chat_id, symbol),
                FOREIGN KEY(chat_id) REFERENCES users(chat_id)
            );
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                symbol TEXT,
                created_at TEXT,
                UNIQUE(chat_id, symbol),
                FOREIGN KEY(chat_id) REFERENCES users(chat_id)
            );
            CREATE TABLE IF NOT EXISTS blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                symbol TEXT,
                created_at TEXT,
                UNIQUE(chat_id, symbol),
                FOREIGN KEY(chat_id) REFERENCES users(chat_id)
            );
            CREATE TABLE IF NOT EXISTS alert_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                exchange TEXT,
                symbol TEXT,
                signal TEXT,
                confidence INTEGER,
                price REAL DEFAULT 0,
                take_profit_1 REAL DEFAULT 0,
                take_profit_2 REAL DEFAULT 0,
                stop_loss REAL DEFAULT 0,
                sent_at TEXT
            );
            CREATE TABLE IF NOT EXISTS signal_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exchange TEXT,
                symbol TEXT,
                signal TEXT,
                stage TEXT,
                score REAL,
                confidence INTEGER,
                price REAL,
                reasons_json TEXT,
                risk_json TEXT,
                meta_json TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS paper_positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                exchange TEXT,
                symbol TEXT,
                side TEXT,
                entry REAL,
                stop_loss REAL,
                tp1 REAL,
                tp2 REAL,
                status TEXT DEFAULT 'open',
                opened_at TEXT,
                closed_at TEXT,
                close_price REAL DEFAULT 0,
                pnl_pct REAL DEFAULT 0,
                FOREIGN KEY(chat_id) REFERENCES users(chat_id)
            );
            CREATE INDEX IF NOT EXISTS idx_portfolio_chat_id ON portfolio(chat_id);
            CREATE INDEX IF NOT EXISTS idx_portfolio_symbol ON portfolio(symbol);
            CREATE INDEX IF NOT EXISTS idx_alert_log_lookup ON alert_log(chat_id, exchange, symbol, signal, sent_at);
            CREATE INDEX IF NOT EXISTS idx_signal_events_lookup ON signal_events(exchange, symbol, created_at);
            """
        )
        cols = {row['name'] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        # Add plan columns if not exist
        upgrades = {
            'enabled_exchanges': "ALTER TABLE users ADD COLUMN enabled_exchanges TEXT DEFAULT '[]'",
            'alert_types': "ALTER TABLE users ADD COLUMN alert_types TEXT DEFAULT '[\"breakout\",\"trend\",\"volume\",\"reversal\",\"pullback\"]'",
            'quiet_hours_start': "ALTER TABLE users ADD COLUMN quiet_hours_start INTEGER DEFAULT -1",
            'quiet_hours_end': "ALTER TABLE users ADD COLUMN quiet_hours_end INTEGER DEFAULT -1",
            'paper_enabled': "ALTER TABLE users ADD COLUMN paper_enabled INTEGER DEFAULT 0",
            'plan': "ALTER TABLE users ADD COLUMN plan TEXT DEFAULT 'free'",
            'max_coins': "ALTER TABLE users ADD COLUMN max_coins INTEGER DEFAULT 3",
        }
        for name, sql in upgrades.items():
            if name not in cols:
                conn.execute(sql)
    logger.info('✅ Base de dados inicializada')

def _json_load(value, default):
    try:
        return json.loads(value) if value else default
    except Exception:
        return default

def register_user(chat_id: int, username: str | None, first_name: str | None):
    now = datetime.utcnow().isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (chat_id, username, first_name, joined_at, active, enabled_exchanges)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                active = 1,
                username = excluded.username,
                first_name = excluded.first_name
            """,
            (chat_id, username or '', first_name or '', now, json.dumps(list(DEFAULT_EXCHANGES))),
        )

def get_all_active_users() -> list:
    with get_conn() as conn:
        rows = conn.execute('SELECT * FROM users WHERE active=1').fetchall()
    users = []
    for row in rows:
        item = dict(row)
        item['enabled_exchanges'] = _json_load(item.get('enabled_exchanges'), list(DEFAULT_EXCHANGES))
        item['alert_types'] = _json_load(item.get('alert_types'), ['breakout', 'trend', 'volume', 'reversal', 'pullback'])
        users.append(item)
    return users

def get_user_settings(chat_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM users WHERE chat_id=?', (chat_id,)).fetchone()
    if not row:
        return {
            'min_confidence': 62,
            'alerts_enabled': 1,
            'hot_enabled': 1,
            'risk_profile': 'balanced',
            'language': 'pt',
            'enabled_exchanges': list(DEFAULT_EXCHANGES),
            'alert_types': ['breakout', 'trend', 'volume', 'reversal', 'pullback'],
            'quiet_hours_start': -1,
            'quiet_hours_end': -1,
            'paper_enabled': 0,
        }
    item = dict(row)
    item['enabled_exchanges'] = _json_load(item.get('enabled_exchanges'), list(DEFAULT_EXCHANGES))
    item['alert_types'] = _json_load(item.get('alert_types'), ['breakout', 'trend', 'volume', 'reversal', 'pullback'])
    return item

def update_user_settings(chat_id: int, **kwargs):
    payload = dict(kwargs)
    if 'enabled_exchanges' in payload:
        payload['enabled_exchanges'] = json.dumps(payload['enabled_exchanges'])
    if 'alert_types' in payload:
        payload['alert_types'] = json.dumps(payload['alert_types'])
    fields, values = [], []
    for name, value in payload.items():
        if value is not None:
            fields.append(f'{name}=?')
            values.append(value)
    if not fields:
        return
    values.append(chat_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE chat_id=?", values)

def deactivate_user(chat_id: int):
    with get_conn() as conn:
        conn.execute('UPDATE users SET active=0 WHERE chat_id=?', (chat_id,))

def set_user_language(chat_id: int, language: str):
    update_user_settings(chat_id, language=language)

def get_user_language(chat_id: int) -> str:
    return get_user_settings(chat_id)['language']

def add_to_portfolio(chat_id: int, symbol: str, exchange: str | None = None) -> bool:
    try:
        with get_conn() as conn:
            conn.execute(
                'INSERT INTO portfolio (chat_id, symbol, exchange, added_at) VALUES (?, ?, ?, ?)',
                (chat_id, symbol.upper(), exchange or '', datetime.utcnow().isoformat()),
            )
        return True
    except sqlite3.IntegrityError:
        return False

def remove_from_portfolio(chat_id: int, symbol: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM portfolio WHERE chat_id=? AND symbol=?', (chat_id, symbol.upper()))
    return cur.rowcount > 0

def clear_portfolio(chat_id: int) -> int:
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM portfolio WHERE chat_id=?', (chat_id,))
    return cur.rowcount

def get_portfolio(chat_id: int) -> list:
    with get_conn() as conn:
        rows = conn.execute('SELECT symbol, exchange, added_at FROM portfolio WHERE chat_id=? ORDER BY added_at', (chat_id,)).fetchall()
    return [dict(r) for r in rows]

def get_all_watched_symbols() -> list:
    with get_conn() as conn:
        rows = conn.execute('SELECT DISTINCT symbol FROM portfolio').fetchall()
    return [r['symbol'] for r in rows]

def get_users_watching(symbol: str) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            '''
            SELECT DISTINCT p.chat_id
            FROM portfolio p JOIN users u ON u.chat_id = p.chat_id
            WHERE p.symbol=? AND u.active=1 AND u.alerts_enabled=1
            ''',
            (symbol.upper(),),
        ).fetchall()
    return [r['chat_id'] for r in rows]

def add_symbol_list_item(table: str, chat_id: int, symbol: str) -> bool:
    try:
        with get_conn() as conn:
            conn.execute(
                f'INSERT INTO {table} (chat_id, symbol, created_at) VALUES (?, ?, ?)',
                (chat_id, symbol.upper(), datetime.utcnow().isoformat()),
            )
        return True
    except sqlite3.IntegrityError:
        return False

def remove_symbol_list_item(table: str, chat_id: int, symbol: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(f'DELETE FROM {table} WHERE chat_id=? AND symbol=?', (chat_id, symbol.upper()))
    return cur.rowcount > 0

def get_symbol_list(table: str, chat_id: int) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(f'SELECT symbol FROM {table} WHERE chat_id=? ORDER BY symbol', (chat_id,)).fetchall()
    return [r['symbol'] for r in rows]

def add_favorite(chat_id: int, symbol: str) -> bool:
    return add_symbol_list_item('favorites', chat_id, symbol)

def remove_favorite(chat_id: int, symbol: str) -> bool:
    return remove_symbol_list_item('favorites', chat_id, symbol)

def get_favorites(chat_id: int) -> list[str]:
    return get_symbol_list('favorites', chat_id)

def add_blacklist(chat_id: int, symbol: str) -> bool:
    return add_symbol_list_item('blacklist', chat_id, symbol)

def remove_blacklist(chat_id: int, symbol: str) -> bool:
    return remove_symbol_list_item('blacklist', chat_id, symbol)

def get_blacklist(chat_id: int) -> list[str]:
    return get_symbol_list('blacklist', chat_id)

def log_alert(chat_id: int, symbol: str, signal: str, confidence: int, price: float = 0, tp1: float = 0, tp2: float = 0, sl: float = 0, exchange: str = ''):
    with get_conn() as conn:
        conn.execute(
            'INSERT INTO alert_log (chat_id, exchange, symbol, signal, confidence, price, take_profit_1, take_profit_2, stop_loss, sent_at) VALUES (?,?,?,?,?,?,?,?,?,?)',
            (chat_id, exchange, symbol, signal, confidence, price, tp1, tp2, sl, datetime.utcnow().isoformat()),
        )

def was_alerted_recently(chat_id: int, symbol: str, signal: str, hours: int = 4, exchange: str = '') -> bool:
    cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    with get_conn() as conn:
        row = conn.execute(
            'SELECT id FROM alert_log WHERE chat_id=? AND exchange=? AND symbol=? AND signal=? AND sent_at>?',
            (chat_id, exchange, symbol, signal, cutoff),
        ).fetchone()
    return row is not None

def get_recent_alerts(chat_id: int, limit: int = 10) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT exchange, symbol, signal, confidence, price, take_profit_1, take_profit_2, stop_loss, sent_at FROM alert_log WHERE chat_id=? ORDER BY sent_at DESC LIMIT ?',
            (chat_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]

def log_signal_event(exchange: str, symbol: str, signal: str, stage: str, score: float, confidence: int, price: float, reasons: list, risk: dict, meta: dict | None = None):
    with get_conn() as conn:
        conn.execute(
            'INSERT INTO signal_events (exchange, symbol, signal, stage, score, confidence, price, reasons_json, risk_json, meta_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
            (exchange, symbol, signal, stage, score, confidence, price, json.dumps(reasons), json.dumps(risk), json.dumps(meta or {}), datetime.utcnow().isoformat()),
        )

def get_recent_opportunities(limit: int = 10) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT exchange, symbol, signal, stage, score, confidence, price, reasons_json, risk_json, created_at FROM signal_events ORDER BY created_at DESC LIMIT ?',
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item['reasons'] = _json_load(item.pop('reasons_json', '[]'), [])
        item['risk'] = _json_load(item.pop('risk_json', '{}'), {})
        out.append(item)
    return out

def open_paper_position(chat_id: int, exchange: str, symbol: str, side: str, entry: float, stop_loss: float, tp1: float, tp2: float):
    with get_conn() as conn:
        conn.execute(
            'INSERT INTO paper_positions (chat_id, exchange, symbol, side, entry, stop_loss, tp1, tp2, opened_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (chat_id, exchange, symbol, side, entry, stop_loss, tp1, tp2, datetime.utcnow().isoformat()),
        )

def get_open_paper_positions(chat_id: int) -> list:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM paper_positions WHERE chat_id=? AND status='open' ORDER BY opened_at DESC", (chat_id,)).fetchall()
    return [dict(r) for r in rows]

# ── Planos ────────────────────────────────────────────────────────────────────

def get_user_plan(chat_id: int) -> str:
    s = get_user_settings(chat_id)
    return s.get('plan', 'free')

def set_user_plan(chat_id: int, plan: str):
    max_coins = 999 if plan == 'premium' else 3
    update_user_settings(chat_id, plan=plan, max_coins=max_coins)

def can_add_coin(chat_id: int) -> tuple[bool, int, int]:
    """Verifica se o utilizador pode adicionar mais coins. Retorna (pode, atual, max)."""
    s        = get_user_settings(chat_id)
    plan     = s.get('plan', 'free')
    max_c    = 999 if plan == 'premium' else 3
    current  = len(get_portfolio(chat_id))
    return current < max_c, current, max_c

# ── Horas silenciosas ─────────────────────────────────────────────────────────

def is_quiet_hours(chat_id: int) -> bool:
    """Verifica se o utilizador está em horas silenciosas."""
    from datetime import datetime
    s     = get_user_settings(chat_id)
    start = s.get('quiet_hours_start', -1)
    end   = s.get('quiet_hours_end', -1)
    if start < 0 or end < 0:
        return False
    hour = datetime.utcnow().hour
    if start <= end:
        return start <= hour < end
    else:  # ex: 22h-8h (atravessa meia-noite)
        return hour >= start or hour < end

def set_quiet_hours(chat_id: int, start: int, end: int):
    update_user_settings(chat_id, quiet_hours_start=start, quiet_hours_end=end)

def clear_quiet_hours(chat_id: int):
    update_user_settings(chat_id, quiet_hours_start=-1, quiet_hours_end=-1)
