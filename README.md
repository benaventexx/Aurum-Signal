<div align="center">

<img src="https://img.shields.io/badge/AurumSignal-v2.0-FFD700?style=for-the-badge&logo=bitcoin&logoColor=black" alt="AurumSignal"/>

# 💎 AurumSignal

### Premium AI Crypto Signal Bot for Telegram

*Análise técnica avançada · Machine Learning · Multi-exchange · 24/7*

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://telegram.org)
[![Railway](https://img.shields.io/badge/Deploy-Railway-0B0D0E?style=flat-square&logo=railway&logoColor=white)](https://railway.app)
[![OpenAI](https://img.shields.io/badge/AI-GPT--4o-412991?style=flat-square&logo=openai&logoColor=white)](https://openai.com)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

---

</div>

## 📖 O que é o AurumSignal?

O **AurumSignal** é um bot de Telegram completo para análise de mercado de criptomoedas com Inteligência Artificial. Monitoriza múltiplas exchanges em simultâneo, analisa indicadores técnicos, usa Machine Learning para prever direção de preço e envia alertas automáticos com gráficos profissionais.

---

## ✨ Funcionalidades

### 📊 Análise de Mercado
| Feature | Descrição |
|---|---|
| 🔍 **Indicadores técnicos** | RSI, MACD, Bollinger Bands, EMA 20/50/200, Stochastic RSI, ATR, Volume |
| 🤖 **Machine Learning** | Random Forest treinado com dados históricos — prevê subida/descida |
| 📈 **Confluência de timeframes** | Alinha 15m + 1h + 4h para maior precisão |
| 📖 **Order Book** | Análise de pressão compradora/vendedora em tempo real |
| 😨 **Fear & Greed Index** | Sentimento geral do mercado |
| 📰 **Notícias com GPT-4o** | Análise de notícias recentes para cada coin |

### 🌐 Multi-Exchange
O bot procura automaticamente a melhor exchange para cada coin:

| Exchange | Coins |
|---|---|
| 🟡 Binance | +400 pares USDT |
| 🔵 Bybit | +350 pares USDT |
| 🟢 KuCoin | +700 pares USDT |
| 🟠 MEXC | +1500 pares USDT |
| ⚪ Gate.io | +1400 pares USDT |
| 🔴 OKX | +350 pares USDT |
| + mais | Bitget, HTX, Kraken, Coinbase |

### 📲 Alertas & Notificações
- 🔔 **Alertas automáticos** de COMPRA/VENDA com gráficos
- ⏰ **Alertas de preço personalizados** — `"/alertas BTC 95000"`
- 🌅 **Resumo diário automático** às 8:00 UTC
- 🌙 **Modo silencioso** configurável por horas
- 📊 **Histórico de performance** dos sinais

### 👥 Multi-utilizador
- 🌍 **10 idiomas** — PT, EN, ES, FR, DE, IT, RU, ZH, JA, AR
- 💼 **Portfolio pessoal** por utilizador
- 💳 **Planos Free/Premium** (3 coins vs ilimitado)
- ⚙️ **Preferências individuais** — exchanges, risco, confiança mínima
- 🔥 **Firebase** opcional para base de dados na cloud

---

## 🚀 Deploy Rápido no Railway

### Pré-requisitos
- Conta [Railway](https://railway.app)
- Conta [GitHub](https://github.com)
- Token do bot Telegram (via [@BotFather](https://t.me/BotFather))
- API Key da [OpenAI](https://platform.openai.com/api-keys) (opcional)

### Passo a passo

**1.** Faz fork/upload deste repositório para o teu GitHub

**2.** No Railway → **New Project** → **Deploy from GitHub repo**

**3.** Em **Variables**, adiciona:
```env
TELEGRAM_BOT_TOKEN=o_teu_token_aqui
OPENAI_API_KEY=sk-proj-...
```

**4.** O Railway faz o deploy automaticamente — o bot fica online em 2-3 minutos! ✅

---

## ⚙️ Configuração Completa

Todas as variáveis de ambiente disponíveis:

```env
# ── OBRIGATÓRIO ───────────────────────────────────────
TELEGRAM_BOT_TOKEN=          # Token do @BotFather

# ── IA (recomendado) ──────────────────────────────────
OPENAI_API_KEY=              # GPT-4o para análise de notícias

# ── EXCHANGES ─────────────────────────────────────────
EXCHANGE_IDS=binance,bybit,kucoin,mexc,gate

# ── ANÁLISE ───────────────────────────────────────────
TIMEFRAME=15m                # Timeframe principal
CANDLES=320                  # Candles históricos para ML
MIN_CONFIDENCE=62            # % mínima para enviar alerta
SIGNAL_COOLDOWN_HOURS=4      # Cooldown entre alertas iguais
STRONG_SIGNAL_THRESHOLD=80   # % para broadcast a todos

# ── FIREBASE (opcional) ───────────────────────────────
USE_FIREBASE=false
FIREBASE_KEY_PATH=firebase_key.json
```

---

## 📱 Comandos do Bot

```
/start        — Bem-vindo + escolha de idioma
/scan BTC     — Análise rápida com gráfico
/analise      — Análise interativa de qualquer coin
/top          — Top oportunidades do mercado agora
/market       — Resumo geral do mercado
/hot          — Coins com sinais fortes
/coins        — Explorar todas as coins disponíveis
/portfolio    — Gerir o teu portfolio
/alertas BTC 95000    — Criar alerta de preço
/performance  — Histórico e taxa de acerto dos sinais
/silencio 22 8        — Modo silencioso das 22h às 8h
/premium      — Ver planos disponíveis
/settings     — Preferências pessoais
/lingua       — Mudar idioma
/why BTC      — Explicação detalhada do sinal
/paper        — Ver posições de paper trading
/favorites    — Coins favoritas
/blacklist    — Coins ignoradas
/ajuda        — Ajuda completa
```

---

## 🏗️ Arquitetura

```
aurumsignal/
│
├── bot.py              # 🤖 Bot Telegram principal
├── config.py           # ⚙️  Configurações e variáveis
├── database.py         # 🗄️  SQLite — utilizadores e portfolios
│
├── market_data.py      # 📡 Dados de mercado multi-exchange
├── indicators.py       # 📊 RSI, MACD, Bollinger, EMA...
├── signals.py          # 🎯 Motor de sinais e score final
├── ml_model.py         # 🤖 Random Forest — previsão de preço
│
├── scanner.py          # 🔄 Scanner automático periódico
├── charts.py           # 🖼️  Geração de gráficos PNG
├── news.py             # 📰 Análise de notícias com GPT-4o
├── sentiment.py        # 😨 Fear & Greed Index
│
├── price_alerts.py     # ⏰ Alertas de preço personalizados
├── performance.py      # 📈 Histórico e tracking de sinais
├── daily_summary.py    # 🌅 Resumo diário automático
├── ai_assistant.py     # 🧠 ChatGPT multi-idioma
│
├── firebase_db.py      # 🔥 Firebase Firestore (opcional)
│
├── Procfile            # Railway — comando de início
├── railway.json        # Railway — configuração de deploy
├── nixpacks.toml       # Railway — ambiente de build
└── requirements.txt    # Dependências Python
```

---

## 📊 Como funciona o Score

O sinal final é calculado com pesos de múltiplas fontes:

```
Score Final =
  Indicadores técnicos  × 60%   (RSI, MACD, Bollinger, EMA)
  Machine Learning      × 22%   (Random Forest — prob. subida)
  Confluência TF        × 10%   (15m + 1h + 4h alinhados)
  Fear & Greed          × 5%    (sentimento de mercado)
  Order Book            × 3%    (pressão compradores/vendedores)

Score ≥ +32  →  🟢 COMPRA
Score ≤ -32  →  🔴 VENDA
             →  🟡 NEUTRO

Confiança ≥ 62%  →  Alerta enviado
Confiança ≥ 80%  →  Broadcast para todos os utilizadores
```

---

## 🖼️ Exemplo de Alerta

```
🟢 BUY — SOL/USDT
• Exchange: binance
• Fase: rompeu | Tipo: breakout
• Preço: 185.4200
• Confiança: 78% | Score: 52.3
• Entrada: 185.42 | SL: 179.31
• TP1: 194.45 | TP2: 200.12 | R/R: 1.5

Porque é que saiu:
- ✅ Confluência bullish 15m+1h+4h
- Breakout do range recente
- Volume 2.3x acima da média 🔥
- ML bullish 71%
- Order book com pressão compradora

📰 Notícias Recentes
• Sentimento: BULLISH 🟢
• Solana ecosystem sees record TVL...

🎯 [████████░░] 78%
2026-03-18 14:30 UTC
⚠️ Apenas informativo.
```

---

## 🔧 Instalação Local

```bash
# Clonar
git clone https://github.com/teu-user/aurumsignal
cd aurumsignal

# Ambiente virtual
python -m venv venv
source venv/bin/activate       # Linux/Mac
venv\Scripts\activate          # Windows

# Dependências
pip install -r requirements.txt

# Configurar
cp .env.example .env
nano .env    # Preenche TELEGRAM_BOT_TOKEN e OPENAI_API_KEY

# Correr
python bot.py
```

---

## 🔥 Firebase (Opcional)

Para base de dados na cloud em vez de SQLite local:

1. Cria projeto em [firebase.google.com](https://firebase.google.com)
2. **Project Settings** → **Service accounts** → **Generate new private key**
3. Guarda o JSON como `firebase_key.json` na pasta do bot
4. Adiciona ao `.env`: `USE_FIREBASE=true`
5. Instala: `pip install firebase-admin`

---

## ⚠️ Aviso Legal

> Este bot é uma **ferramenta informativa** de análise técnica.
> Os sinais gerados **não constituem aconselhamento financeiro**.
> Criptomoedas são ativos de alto risco. Nunca invistas mais do que podes perder.
> O autor não se responsabiliza por decisões de investimento baseadas neste software.

---

<div align="center">

**Feito com ❤️ e muito ☕**

[![Telegram](https://img.shields.io/badge/Telegram-@AurumSignal-26A5E4?style=for-the-badge&logo=telegram)](https://telegram.org)

*💎 AurumSignal — Trade smarter, not harder*

</div>
