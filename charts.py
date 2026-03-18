"""
charts.py — 🖼️ Geração de gráficos para enviar nos alertas do Telegram

Gera imagem PNG com:
  - Gráfico de velas (OHLCV)
  - EMA 20, EMA 50
  - Bollinger Bands
  - Volume com cores
  - RSI
  - Marcação do sinal (BUY/SELL)
"""
from __future__ import annotations
import io
import logging
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # sem GUI
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyArrowPatch

logger = logging.getLogger(__name__)

# Tema escuro premium
STYLE = {
    'bg':        '#0d1117',
    'panel':     '#161b22',
    'grid':      '#21262d',
    'green':     '#3fb950',
    'red':       '#f85149',
    'ema20':     '#58a6ff',
    'ema50':     '#d2a8ff',
    'bb':        '#ffa657',
    'vol_green': '#1f6335',
    'vol_red':   '#6b1c1c',
    'text':      '#e6edf3',
    'subtext':   '#8b949e',
    'buy_arrow': '#3fb950',
    'sell_arrow':'#f85149',
}


def _add_indicators_for_chart(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula indicadores necessários para o gráfico."""
    df = df.copy()
    # EMA
    df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
    df['ema50'] = df['close'].ewm(span=50, adjust=False).mean()
    # Bollinger
    sma20       = df['close'].rolling(20).mean()
    std20       = df['close'].rolling(20).std()
    df['bb_up'] = sma20 + 2 * std20
    df['bb_lo'] = sma20 - 2 * std20
    # RSI
    delta       = df['close'].diff()
    gain        = delta.clip(lower=0)
    loss        = -delta.clip(upper=0)
    avg_g       = gain.ewm(com=13, min_periods=14).mean()
    avg_l       = loss.ewm(com=13, min_periods=14).mean()
    rs          = avg_g / avg_l.replace(0, np.nan)
    df['rsi']   = 100 - (100 / (1 + rs))
    return df


def generate_chart(
    df: pd.DataFrame,
    symbol: str,
    signal: str,          # 'BUY', 'SELL', 'HOLD'
    exchange: str = '',
    confidence: int = 0,
    candles: int = 80,    # últimas N velas
) -> bytes | None:
    """
    Gera gráfico e retorna bytes PNG.
    Retorna None se falhar.
    """
    try:
        df = _add_indicators_for_chart(df).tail(candles).reset_index()

        fig = plt.figure(figsize=(12, 8), facecolor=STYLE['bg'])
        gs  = GridSpec(3, 1, figure=fig, height_ratios=[3, 1, 1],
                       hspace=0.06, left=0.06, right=0.97, top=0.92, bottom=0.06)

        ax_price = fig.add_subplot(gs[0])
        ax_vol   = fig.add_subplot(gs[1], sharex=ax_price)
        ax_rsi   = fig.add_subplot(gs[2], sharex=ax_price)

        for ax in [ax_price, ax_vol, ax_rsi]:
            ax.set_facecolor(STYLE['panel'])
            ax.tick_params(colors=STYLE['subtext'], labelsize=8)
            ax.yaxis.label.set_color(STYLE['subtext'])
            for spine in ax.spines.values():
                spine.set_color(STYLE['grid'])
            ax.grid(color=STYLE['grid'], linewidth=0.4, alpha=0.7)

        x = np.arange(len(df))

        # ── Velas ──────────────────────────────────────────────────────────
        width = 0.6
        for i, row in df.iterrows():
            color = STYLE['green'] if row['close'] >= row['open'] else STYLE['red']
            # corpo
            ax_price.bar(i, abs(row['close'] - row['open']),
                         bottom=min(row['open'], row['close']),
                         width=width, color=color, zorder=3)
            # pavio
            ax_price.plot([i, i], [row['low'], row['high']],
                          color=color, linewidth=0.8, zorder=2)

        # ── Indicadores de preço ───────────────────────────────────────────
        ax_price.plot(x, df['ema20'], color=STYLE['ema20'],  linewidth=1.2, label='EMA 20', zorder=4)
        ax_price.plot(x, df['ema50'], color=STYLE['ema50'],  linewidth=1.2, label='EMA 50', zorder=4)
        ax_price.plot(x, df['bb_up'], color=STYLE['bb'],     linewidth=0.8, linestyle='--', alpha=0.7, label='BB', zorder=4)
        ax_price.plot(x, df['bb_lo'], color=STYLE['bb'],     linewidth=0.8, linestyle='--', alpha=0.7, zorder=4)
        ax_price.fill_between(x, df['bb_up'], df['bb_lo'], alpha=0.04, color=STYLE['bb'])

        # ── Seta do sinal ──────────────────────────────────────────────────
        last_i     = len(df) - 1
        last_close = df['close'].iloc[-1]
        price_range = df['high'].max() - df['low'].min()
        offset      = price_range * 0.04

        if signal == 'BUY':
            ax_price.annotate(
                f'▲ BUY\n{confidence}%',
                xy=(last_i, last_close - offset),
                xytext=(last_i - 5, last_close - offset * 4),
                fontsize=9, fontweight='bold', color=STYLE['buy_arrow'],
                arrowprops=dict(arrowstyle='->', color=STYLE['buy_arrow'], lw=1.5),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='#0d2818', edgecolor=STYLE['buy_arrow'], alpha=0.9),
            )
        elif signal == 'SELL':
            ax_price.annotate(
                f'▼ SELL\n{confidence}%',
                xy=(last_i, last_close + offset),
                xytext=(last_i - 5, last_close + offset * 4),
                fontsize=9, fontweight='bold', color=STYLE['sell_arrow'],
                arrowprops=dict(arrowstyle='->', color=STYLE['sell_arrow'], lw=1.5),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='#2d0f0f', edgecolor=STYLE['sell_arrow'], alpha=0.9),
            )

        # Legenda preço
        legend = ax_price.legend(loc='upper left', fontsize=7.5,
                                  facecolor=STYLE['panel'], edgecolor=STYLE['grid'],
                                  labelcolor=STYLE['text'])

        # ── Volume ─────────────────────────────────────────────────────────
        for i, row in df.iterrows():
            color = STYLE['vol_green'] if row['close'] >= row['open'] else STYLE['vol_red']
            ax_vol.bar(i, row['volume'], color=color, width=width, zorder=2)
        ax_vol.set_ylabel('Vol', color=STYLE['subtext'], fontsize=8)

        # ── RSI ────────────────────────────────────────────────────────────
        ax_rsi.plot(x, df['rsi'], color='#e6b450', linewidth=1.2)
        ax_rsi.axhline(70, color=STYLE['red'],   linewidth=0.6, linestyle='--', alpha=0.7)
        ax_rsi.axhline(30, color=STYLE['green'], linewidth=0.6, linestyle='--', alpha=0.7)
        ax_rsi.fill_between(x, df['rsi'], 70, where=(df['rsi'] >= 70), alpha=0.15, color=STYLE['red'])
        ax_rsi.fill_between(x, df['rsi'], 30, where=(df['rsi'] <= 30), alpha=0.15, color=STYLE['green'])
        ax_rsi.set_ylim(0, 100)
        ax_rsi.set_ylabel('RSI', color=STYLE['subtext'], fontsize=8)

        # ── Título ─────────────────────────────────────────────────────────
        signal_color = STYLE['green'] if signal == 'BUY' else (STYLE['red'] if signal == 'SELL' else STYLE['subtext'])
        signal_emoji = '🟢 BUY' if signal == 'BUY' else ('🔴 SELL' if signal == 'SELL' else '🟡 HOLD')
        title = f'{symbol}  |  {exchange.upper()}  |  {signal_emoji}  ({confidence}% conf.)'
        fig.suptitle(title, color=signal_color, fontsize=11, fontweight='bold', y=0.96)

        # Esconde xticks dos painéis superiores
        plt.setp(ax_price.get_xticklabels(), visible=False)
        plt.setp(ax_vol.get_xticklabels(),   visible=False)

        # Timestamps no eixo X
        step   = max(1, len(df) // 8)
        xticks = list(range(0, len(df), step))
        xlabels = [str(df['timestamp'].iloc[i])[:10] if 'timestamp' in df.columns else str(i) for i in xticks]
        ax_rsi.set_xticks(xticks)
        ax_rsi.set_xticklabels(xlabels, fontsize=7, color=STYLE['subtext'])

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=130, bbox_inches='tight',
                    facecolor=STYLE['bg'], edgecolor='none')
        plt.close(fig)
        buf.seek(0)
        return buf.read()

    except Exception as e:
        logger.error(f'Erro ao gerar gráfico {symbol}: {e}')
        return None
