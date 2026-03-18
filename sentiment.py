"""sentiment.py — Fear & Greed Index com cache."""

from __future__ import annotations

import logging
import time

import requests

logger = logging.getLogger(__name__)
FNG_URL = "https://api.alternative.me/fng/?limit=1"

FNG_LABELS = {
    (0, 25): ("Medo Extremo", "😱"),
    (25, 45): ("Medo", "😨"),
    (45, 55): ("Neutro", "😐"),
    (55, 75): ("Ganância", "😏"),
    (75, 101): ("Ganância Extrema", "🤑"),
}

_cache = {"expires_at": 0.0, "value": None}


def fetch_fear_greed() -> dict:
    if _cache["value"] is not None and _cache["expires_at"] > time.time():
        return dict(_cache["value"])

    try:
        resp = requests.get(FNG_URL, timeout=10)
        resp.raise_for_status()
        data = resp.json()["data"][0]
        value = int(data["value"])
        label, emoji = "Desconhecido", "❓"
        for (lo, hi), (lbl, emj) in FNG_LABELS.items():
            if lo <= value < hi:
                label, emoji = lbl, emj
                break
        if value < 25:
            contribution = 15
        elif value < 45:
            contribution = 5
        elif value < 55:
            contribution = 0
        elif value < 75:
            contribution = -5
        else:
            contribution = -15
        result = {"value": value, "label": label, "emoji": emoji, "score_contribution": contribution}
        _cache["value"] = dict(result)
        _cache["expires_at"] = time.time() + 15 * 60
        logger.info(f"😨 Fear & Greed: {value} — {label} {emoji}")
        return result
    except Exception as e:
        logger.warning(f"⚠️  Erro ao obter Fear & Greed: {e}")
        fallback = {"value": 50, "label": "Neutro", "emoji": "😐", "score_contribution": 0}
        _cache["value"] = dict(fallback)
        _cache["expires_at"] = time.time() + 5 * 60
        return fallback
