"""
firebase_db.py — 🔥 Integração opcional com Firebase Firestore

Como ativar:
  1. Vai a https://console.firebase.google.com → New project
  2. Project settings → Service accounts → Generate new private key
  3. Guarda o JSON como 'firebase_key.json' na pasta do bot
  4. No .env: USE_FIREBASE=true
  5. pip install firebase-admin

Quando ativo, substitui o SQLite para dados de utilizadores e portfolio.
Os dados ficam na cloud e podes ver tudo na consola Firebase em tempo real.
"""
from __future__ import annotations
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

USE_FIREBASE = os.getenv('USE_FIREBASE', 'false').lower() in ('1', 'true', 'yes')
_db = None   # Firestore client


def init_firebase():
    """Inicializa Firebase se estiver configurado."""
    global _db
    if not USE_FIREBASE:
        return False

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        key_path = os.getenv('FIREBASE_KEY_PATH', 'firebase_key.json')
        if not os.path.exists(key_path):
            logger.warning(f'Firebase: ficheiro de chave não encontrado em {key_path}')
            return False

        if not firebase_admin._apps:
            cred = credentials.Certificate(key_path)
            firebase_admin.initialize_app(cred)

        _db = firestore.client()
        logger.info('🔥 Firebase Firestore conectado!')
        return True

    except ImportError:
        logger.warning('Firebase não instalado. Usa: pip install firebase-admin')
        return False
    except Exception as e:
        logger.error(f'Erro ao inicializar Firebase: {e}')
        return False


def is_active() -> bool:
    return _db is not None


# ── Utilizadores ──────────────────────────────────────────────────────────────

def fb_register_user(chat_id: int, username: str, first_name: str):
    if not _db:
        return
    doc = _db.collection('users').document(str(chat_id))
    if not doc.get().exists:
        doc.set({
            'chat_id':    chat_id,
            'username':   username or '',
            'first_name': first_name or '',
            'joined_at':  datetime.utcnow().isoformat(),
            'active':     True,
            'language':   'pt',
            'plan':       'free',
        })
    else:
        doc.update({'active': True, 'username': username or ''})


def fb_get_user(chat_id: int) -> dict | None:
    if not _db:
        return None
    doc = _db.collection('users').document(str(chat_id)).get()
    return doc.to_dict() if doc.exists else None


def fb_set_language(chat_id: int, language: str):
    if not _db:
        return
    _db.collection('users').document(str(chat_id)).update({'language': language})


def fb_get_all_active_users() -> list[dict]:
    if not _db:
        return []
    docs = _db.collection('users').where('active', '==', True).stream()
    return [doc.to_dict() for doc in docs]


# ── Portfolio ─────────────────────────────────────────────────────────────────

def fb_add_to_portfolio(chat_id: int, symbol: str, exchange: str = '') -> bool:
    if not _db:
        return False
    doc_id = f"{chat_id}_{symbol.replace('/', '_')}"
    doc    = _db.collection('portfolio').document(doc_id)
    if doc.get().exists:
        return False
    doc.set({
        'chat_id':  chat_id,
        'symbol':   symbol.upper(),
        'exchange': exchange,
        'added_at': datetime.utcnow().isoformat(),
    })
    return True


def fb_get_portfolio(chat_id: int) -> list[dict]:
    if not _db:
        return []
    docs = _db.collection('portfolio').where('chat_id', '==', chat_id).stream()
    return [doc.to_dict() for doc in docs]


def fb_remove_from_portfolio(chat_id: int, symbol: str) -> bool:
    if not _db:
        return False
    doc_id = f"{chat_id}_{symbol.replace('/', '_')}"
    _db.collection('portfolio').document(doc_id).delete()
    return True


# ── Log de alertas ────────────────────────────────────────────────────────────

def fb_log_alert(chat_id: int, symbol: str, signal: str, confidence: int, exchange: str = ''):
    if not _db:
        return
    _db.collection('alerts').add({
        'chat_id':    chat_id,
        'symbol':     symbol,
        'signal':     signal,
        'confidence': confidence,
        'exchange':   exchange,
        'sent_at':    datetime.utcnow().isoformat(),
    })
