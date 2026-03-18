"""
ml_model.py — Modelo de Machine Learning para previsão de direção de preço.

Usa Random Forest treinado com dados históricos de OHLCV + indicadores técnicos.
Target: preço sobe >1% nas próximas 4 candles? (1=sim, 0=não)
"""

import logging
import numpy as np
import pandas as pd
import joblib
import os

from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_score
from sklearn.pipeline import Pipeline

logger = logging.getLogger(__name__)

MODEL_DIR = "models"
os.makedirs(MODEL_DIR, exist_ok=True)


# ── Features usadas pelo modelo ──────────────────────────────────────────────
FEATURE_COLS = [
    "rsi",
    "macd", "macd_signal", "macd_hist",
    "bb_pct",
    "stoch_k", "stoch_d",
    "vol_ratio",
    "price_change_1", "price_change_4",
    # distância percentual das médias
    "dist_ema20", "dist_ema50",
]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Prepara o DataFrame com as colunas de features para o modelo."""
    df = df.copy()

    # Distância % do preço às médias móveis
    df["dist_ema20"] = (df["close"] - df["ema_20"]) / df["ema_20"] * 100
    df["dist_ema50"] = (df["close"] - df["ema_50"]) / df["ema_50"] * 100

    # Target: preço sobe >1% em 4 candles?
    df["future_return"] = df["close"].shift(-4) / df["close"] - 1
    df["target"] = (df["future_return"] > 0.01).astype(int)

    return df


def train_model(df: pd.DataFrame, symbol: str) -> dict:
    """
    Treina o modelo com os dados históricos.
    Retorna métricas de avaliação.
    """
    df = build_features(df)
    df.dropna(subset=FEATURE_COLS + ["target"], inplace=True)

    if len(df) < 100:
        logger.warning(f"⚠️  Dados insuficientes para treinar {symbol}: {len(df)} linhas")
        return {"accuracy": 0, "cv_score": 0}

    X = df[FEATURE_COLS].values
    y = df["target"].values

    # Pipeline: normalização + Random Forest
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", RandomForestClassifier(
            n_estimators=200,
            max_depth=8,
            min_samples_leaf=10,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])

    # Validação cruzada (time-series aware: não embaralha)
    # Usa os últimos 20% como teste para não vazar dados futuros
    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]

    pipeline.fit(X_train, y_train)

    test_acc = pipeline.score(X_test, y_test)

    # Salva o modelo
    model_path = os.path.join(MODEL_DIR, f"{symbol.replace('/', '_')}.pkl")
    joblib.dump(pipeline, model_path)

    logger.info(f"🤖 Modelo treinado {symbol}: acurácia={test_acc:.1%} ({len(X_train)} amostras)")
    return {"accuracy": round(test_acc * 100, 1), "samples": len(X_train)}


def load_model(symbol: str):
    """Carrega o modelo salvo. Retorna None se não existir."""
    model_path = os.path.join(MODEL_DIR, f"{symbol.replace('/', '_')}.pkl")
    if os.path.exists(model_path):
        return joblib.load(model_path)
    return None


def predict(df: pd.DataFrame, symbol: str) -> dict:
    """
    Faz a previsão para o candle atual.
    Treina o modelo se ainda não existir.
    Retorna: {"direction": "UP"/"DOWN", "confidence": float, "probability_up": float}
    """
    model = load_model(symbol)

    if model is None:
        logger.info(f"🏋️  Treinando modelo para {symbol}...")
        from indicators import add_indicators
        df = add_indicators(df)
        train_model(df, symbol)
        model = load_model(symbol)

    if model is None:
        return {"direction": "NEUTRO", "confidence": 50.0, "probability_up": 0.5}

    # Prepara features do último candle
    from indicators import add_indicators
    df = add_indicators(df)
    df = build_features(df)
    df.dropna(subset=FEATURE_COLS, inplace=True)

    if df.empty:
        return {"direction": "NEUTRO", "confidence": 50.0, "probability_up": 0.5}

    X_latest = df[FEATURE_COLS].iloc[[-1]].values

    try:
        proba = model.predict_proba(X_latest)[0]  # [prob_down, prob_up]
        prob_up   = float(proba[1])
        prob_down = float(proba[0])

        if prob_up >= prob_down:
            direction  = "UP"
            confidence = prob_up * 100
        else:
            direction  = "DOWN"
            confidence = prob_down * 100

        logger.info(f"🤖 ML {symbol}: {direction} com {confidence:.1f}% de confiança")
        return {
            "direction":      direction,
            "confidence":     round(confidence, 1),
            "probability_up": round(prob_up * 100, 1),
        }

    except Exception as e:
        logger.error(f"❌ Erro na previsão ML {symbol}: {e}")
        return {"direction": "NEUTRO", "confidence": 50.0, "probability_up": 50.0}


def retrain_if_needed(df: pd.DataFrame, symbol: str, force: bool = False):
    """Re-treina o modelo periodicamente ou quando forçado."""
    model_path = os.path.join(MODEL_DIR, f"{symbol.replace('/', '_')}.pkl")
    needs_train = force or not os.path.exists(model_path)

    if needs_train:
        from indicators import add_indicators
        df = add_indicators(df)
        train_model(df, symbol)
