Následující implementační plán převádí top 3 směry z předchozího výzkumu (`_workspace/2026-12-11_gemini_research_crypto_bot_algorithms.md`, sekce `PORADI`) přímo do podoby offline výzkumných skriptů a modulů kompatibilních s kontrakty P0.8+ (`src/services/strategy_contracts.py`, `src/services/strategy_registry.py`, `src/services/strategy_funding_observer_v1.py`).

**Důležité upozornění k hranicím znalostí (`NEJISTE`):** Z přiložených souborů nejsou vidět vnitřnosti živé smyčky (`bot2`/`main.py`), `signal_router.py`, `cost_model.py`, `p0_segment_ev_gate.py`, `p0_risk_guard_v1.py`, `trade_executor.py` ani již rozpracovaný `momentum_test.py` a lokální schémata recorderu/SQLite. Komentář v `strategy_funding_observer_v1.py` navíc uvádí, že moduly P0.8+ jsou zatím v „non-wired posture“ (nejsou napojené do živé smyčky `signal_engine.py` → `realtime_decision_engine.py` → `trade_executor.py`). Všechna místa napojení na tyto neviděné soubory jsou proto označena `NEJISTE`, aby je Codex před implementací ověřil přímo v repu. Živé vyhledávání na internetu nebylo v tomto běhu dostupné (`NEOVĚŘENO` tam, kde jde o detail Binance API).

---

## 1. HTF Time-Series a Cross-Sectional Momentum (`htf_momentum_v1`)

Tento krok přímo navazuje na rozpracovaný `momentum_test.py` v repu a opravuje metodické mezery (dodatek 2 ze `SHARED_STATE.md`: zahrnutí období **2024–2026**, účtování nákladů pouze při změně pozice **hold-until-flip** namísto každé svíčky a započtení 8h fundingu).

### `CIL_A_HYPOTEZA`
* **Hypotéza:** Na 4h a 1d svíčkách likvidních Binance USDⓈ-M perpetual futures má volatilitou škálované time-series momentum (TSMOM) i relativní cross-sectional momentum (CSMOM) kladnou čistou očekávanou hodnotu po započtení realistic taker nákladů (`4,5 bps/strana + 1,5 bps skluz = 12 bps RT` při obratu pozice) a historických 8h plateb fundingu, protože průměrný hrubý pohyb při držení do překlopení signálu (hold-until-flip s hysterezí) přesahuje ~25–60 bps a snižuje frekvenci obratu oproti 4–15m scalpingu.
* **Předem daná mřížka (4 varianty):**
  1. `TSMOM_4H_L72`: 4h svíčky, lookback $L = 72\text{ h}$ (18 barů), vstup $|z_t| \ge 0{,}75$, výstup $|z_t| \le 0{,}25$.
  2. `TSMOM_4H_L168`: 4h svíčky, lookback $L = 168\text{ h}$ (42 barů), stejná hystereze.
  3. `TSMOM_1D_L14`: 1d svíčky, lookback $L = 14\text{ d}$, stejná hystereze.
  4. `CSMOM_4H_L72`: 4h svíčky, cross-sectional ranking napříč všemi 7 symboly (long top 2, short bottom 2 dle $z_t$, držení do změny pořadí s minimálním prahem rozdílu skóre).

### `OFFLINE_SKRIPT`
* **Soubor:** `scripts/research/htf_momentum_eval.py` (doplnění/konsolidace vedle `momentum_test.py` po schválení dodatku 2 Codexem).
* **Vstupní data:** `C:/Projects/_data/binance_um/<SYMBOL>/klines_1h/*.csv` (agregované kauzálně na 4h a 1d; seznam všech 7 symbolů a přesné názvy podadresářů v `_data/binance_um/` jsou `NEJISTE`) + `fundingRate` CSV z Binance Vision (sloupce `calc_time`, `last_funding_rate` `NEOVĚŘENO`). Pokrytí minimálně **2022-01-01 až 2026-12-01** se samostatným vyhodnocením bloků **2022–2023** a **2024–2026**.
* **Výpočet signálu:**
  * Log-výnos za $L$ barů: $r_{t,L} = \ln(C_t / C_{t-L})$.
  * Kauzální EWMA volatilita z 1barových výnosů (poločas 30 dní, min. warmup 30 dní, bez použití budoucnosti): $\sigma_t = \sqrt{\text{EWMA}(r_{t,1}^2)}$.
  * Normalizované skóre: $z_t = \text{clip}\!\left(\frac{r_{t,L}}{\sigma_t \sqrt{L_{\text{bars}}}}, -2{,}0, 2{,}0\right)$.
  * Stav pozice $s_t \in \{-1, 0, +1\}$ se počítá na uzavření svíčky $t$ a **exekuuje na `open` svíčky $t+1$** (či `close_t` + skluz): při plochém stavu vstup $+1$ pro $z_t \ge 0{,}75$ a $-1$ pro $z_t \le -0{,}75$; při držené pozici $+1$ výstup na $0$, pokud $z_t \le 0{,}25$ (analogicky pro $-1$).
* **Simulace exekuce, nákladů a fundingu:**
  * **Taker model:** Obrat $\Delta s_t = |s_t - s_{t-1}|$. Náklad na baru $= \Delta s_t \times (4{,}5 + 1{,}5)\text{ bps}$ (tj. `6,0 bps` při otevření/zavření, `12,0 bps` při otočce $-1 \to +1$).
  * **Maker model (zvlášť):** Limitní příkaz na `open_{t+1}` (nebo `close_t`) za `2,0 bps` poplatek + `1,0 bps` penalizace za adverse selection; fill je povolen **pouze** tehdy, pokud `low_{t+1} < p_limit` (pro buy) nebo `high_{t+1} > p_limit` (pro sell), jinak nedojde k vstupu (nebo fallback na taker u výstupu).
  * **Funding cashflow:** Pro každé 8h vypořádání (00:00, 08:00, 16:00 UTC), které spadá do intervalu držení pozice $s_t$, se přičte $-s_t \times \text{funding\_rate}$.
* **Výstupní metriky a prahy GO / STOP:**
  * Anualizovaný OOS Sharpe (z denních čistých výnosů), Sortino, čistá expectancy na obchod (bps), počet obchodů, turnover, Max Drawdown, podíl kladných čtvrtletí, 95% stacionární blokový bootstrap po dnech (délka bloku 7 dní, $B=2000$ replikací).
  * **GO:** Všech 4 podmínek musí být splněno současně alespoň u 1 varianty (a Deflated Sharpe pro $K=4$ musí zůstat kladné):
    1. OOS Sharpe po nákladech a fundingu $\ge 1{,}0$ celkově **a** $\ge 0{,}6$ samostatně v okně 2024–2026;
    2. Průměrný čistý zisk na round-trip obchod $\ge +15\text{ bps}$ (taker varianta);
    3. 95% dolní mez blokového bootstrapu průměrného denního čistého výnosu $> 0$ ($p < 0{,}05$);
    4. Kladný výnos alespoň v 60 % čtvrtletí.
  * **STOP:** Pokud ani jedna z 4 variant nesplní prahy, HTF momentum na tomto vesmíru zamítnout bez dalšího ladění parametrů.

```python
"""scripts/research/htf_momentum_eval.py — Preregistrovaný kauzální test TSMOM/CSMOM."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class BacktestConfig:
    lookback_bars: int
    vol_halflife_bars: int = 180  # ~30 dní na 4h barech
    entry_z: float = 0.75
    exit_z: float = 0.25
    taker_fee_bps: float = 4.5
    taker_slip_bps: float = 1.5
    maker_fee_bps: float = 2.0
    maker_adverse_bps: float = 1.0
    use_maker: bool = False


def compute_tsmom_signal(close: pd.Series, cfg: BacktestConfig) -> pd.Series:
    """Spočítá kauzální diskretizovaný signál {-1, 0, +1} na konci baru t."""
    log_ret_1 = np.log(close / close.shift(1))
    ewma_var = log_ret_1.pow(2).ewm(halflife=cfg.vol_halflife_bars, min_periods=cfg.vol_halflife_bars).mean()
    vol = np.sqrt(ewma_var).replace(0.0, np.nan)

    log_ret_L = np.log(close / close.shift(cfg.lookback_bars))
    z = (log_ret_L / (vol * math.sqrt(cfg.lookback_bars))).clip(-2.0, 2.0)

    state = np.zeros(len(close), dtype=np.int8)
    pos = 0
    z_vals = z.to_numpy()
    for i in range(len(z_vals)):
        zv = z_vals[i]
        if not np.isfinite(zv):
            pos = 0
        elif pos == 0:
            if zv >= cfg.entry_z:
                pos = 1
            elif zv <= -cfg.entry_z:
                pos = -1
        elif pos == 1 and zv <= cfg.exit_z:
            pos = -1 if zv <= -cfg.entry_z else 0
        elif pos == -1 and zv >= -cfg.exit_z:
            pos = 1 if zv >= cfg.entry_z else 0
        state[i] = pos
    return pd.Series(state, index=close.index, name="signal")


def simulate_symbol_returns(
    df: pd.DataFrame,
    signal: pd.Series,
    cfg: BacktestConfig,
) -> pd.DataFrame:
    """Simuluje barové výnosy: rozhodnutí na close_t se exekuuje na open_{t+1}.
    df musí mít sloupce: open, high, low, close, funding_rate (0 mimo settle bar).
    """
    pos_active = signal.shift(1).fillna(0).astype(np.int8)  # aktivní mezi open_{t} a close_{t}
    prev_pos = pos_active.shift(1).fillna(0).astype(np.int8)
    turnover = (pos_active - prev_pos).abs()

    if not cfg.use_maker:
        cost_bps = turnover * (cfg.taker_fee_bps + cfg.taker_slip_bps)
        gross_ret = pos_active * (df["close"] / df["open"] - 1.0)
        # Vstup na open_{t} -> držíme do close_{t}; mezi close_{t-1} a open_{t} drží prev_pos
        overnight_gap = prev_pos * (df["open"] / df["close"].shift(1) - 1.0).fillna(0.0)
    else:
        # Konzervativní maker: vstup jen při průchodu ceny skrz open_t (limit = open_t)
        can_buy = df["low"] < df["open"]
        can_sell = df["high"] > df["open"]
        filled = np.where(
            turnover == 0, True,
            np.where(pos_active > prev_pos, can_buy, can_sell),
        )
        pos_active = np.where(filled, pos_active, prev_pos)
        turnover = np.abs(pos_active - prev_pos)
        cost_bps = turnover * (cfg.maker_fee_bps + cfg.maker_adverse_bps)
        gross_ret = pos_active * (df["close"] / df["open"] - 1.0)
        overnight_gap = prev_pos * (df["open"] / df["close"].shift(1) - 1.0).fillna(0.0)

    funding_cf = -pos_active * df["funding_rate"].fillna(0.0)
    net_ret = gross_ret + overnight_gap + funding_cf - (cost_bps / 10_000.0)
    return pd.DataFrame({
        "pos": pos_active,
        "turnover": turnover,
        "net_ret": net_ret,
        "cost_bps": cost_bps,
        "funding_bps": funding_cf * 10_000.0,
    }, index=df.index)


def block_bootstrap_daily_mean(
    daily_returns: pd.Series, block_len: int = 7, n_boot: int = 2000, seed: int = 42
) -> Tuple[float, float, float]:
    """Kruhový blokový bootstrap po dnech pro 95% CI průměrného denního výnosu."""
    arr = daily_returns.dropna().to_numpy()
    n = len(arr)
    if n < block_len:
        raise ValueError("Nedostatek dnů pro blokový bootstrap")
    rng = np.random.default_rng(seed)
    n_blocks = math.ceil(n / block_len)
    means = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        starts = rng.integers(0, n, size=n_blocks)
        idx = np.concatenate([np.arange(s, s + block_len) % n for s in starts])[:n]
        means[b] = arr[idx].mean()
    return float(arr.mean()), float(np.percentile(means, 2.5)), float(np.mean(means <= 0.0))


def _selftest() -> None:
    """Ověří kauzalitu, náklady při hold-until-flip a funding na syntetických datech."""
    idx = pd.date_range("2024-01-01", periods=600, freq="4h", tz="UTC")
    rng = np.random.default_rng(7)
    drift = np.where(np.arange(600) < 300, 0.002, -0.002)
    prices = 100.0 * np.exp(np.cumsum(drift + rng.normal(0, 0.005, size=600)))
    df = pd.DataFrame({
        "open": prices, "high": prices * 1.003, "low": prices * 0.997, "close": prices,
        "funding_rate": np.where(idx.hour.isin([0, 8, 16]), 0.0001, 0.0),
    }, index=idx)
    cfg = BacktestConfig(lookback_bars=18, vol_halflife_bars=60)
    sig = compute_tsmom_signal(df["close"], cfg)
    res = simulate_symbol_returns(df, sig, cfg)
    assert res["turnover"].sum() < 20, "Hold-until-flip nesmí účtovat náklady na každém baru"
    daily = res["net_ret"].resample("1D").sum()
    mean_d, ci_low, p_val = block_bootstrap_daily_mean(daily, block_len=5, n_boot=200)
    assert math.isfinite(mean_d) and math.isfinite(ci_low) and 0.0 <= p_val <= 1.0
    print(f"SELFTEST OK: trades_turnover={int(res['turnover'].sum())}, mean_daily={mean_d:.5f}, ci_low={ci_low:.5f}")


if __name__ == "__main__":
    _selftest()
```

### `PAPER_INTEGRACE` (až po GO)
* **Nový modul:** `src/services/strategy_htf_momentum_v1.py` (zaregistrovaný přes `get_default_registry().register(...)` ze `strategy_registry.py`).
* **Kontrakt a rozhraní:**
  * Konstanty: `STRATEGY_ID = "htf_momentum"`, `STRATEGY_VERSION = "1"`, `LEARNING_SOURCE = "htf_momentum_v1"`, `FEATURE_SCHEMA_VERSION = "htf_mom_v1"`.
  * Čistá funkce `evaluate_htf_momentum(symbol: str, candles_4h: Sequence[Candle], funding_rate_bps: float, now_ms: int, current_side: Optional[str]) -> Optional[StrategySignal]` (nečte síť ani DB, fail-closed při neúplných/starých svíčkách).
  * Výstupní `StrategySignal`: `side = "BUY"` / `"SELL"`, `expected_horizon_seconds = 48 * 3600` (nebo dle průměrné doby držení z OOS), `gross_expected_move_bps` z historického OOS kondicionálu (nikoli nadhodnoceně z posledního baru), `expected_cost_bps` z `cost_model.py` (`NEJISTE` přesné API `cost_model.py`), `uncertainty_buffer_bps`, `net_expected_edge_bps`, `invalidation_price` a `initial_stop_price` (katastrofický ATR stop např. $3 \times \text{ATR}_{14}$), `target_reference_price = None`, `exit_profile = "HTF_HOLD_UNTIL_FLIP_OR_ATR_STOP"`, `evidence_only = True`.
  * **Poznámka k exekuci (`NEJISTE`):** Stávající `trade_executor.py` je navržen pro krátké TP/SL/timeout obchody; před zapnutím v PAPER je nutné ověřit, jak `trade_executor.py` / `signal_router.py` podporuje signál typu *hold-until-flip* a oddělení pozic po `strategy_id` (aby 4–15m legacy bot nezavřel HTF pozici na stejném symbolu!).
* **Konfigurační env proměnné (default vypnuto):**
  * `PAPER_STRATEGY_HTF_MOMENTUM_ENABLED=0`
  * `PAPER_HTF_MOMENTUM_VARIANT=TSMOM_4H_L72`
  * `PAPER_HTF_MOMENTUM_CONTROL_FRACTION=1.0` (zachovává pravidlo kontrolního ramene pro čisté učení).
* **Logovací tagy:** `STRAT_HTF_MOM_SIGNAL`, `STRAT_HTF_MOM_SKIP_WARMUP`, `STRAT_HTF_MOM_STALE`. Žádné per-tick zápisy do Firebase; loguje jen při uzavření 4h svíčky a emisi kandidáta.
* **Testy:** `tests/test_strategy_htf_momentum_v1.py` (ověřuje registraci v `StrategyRegistry`, konstrukci `StrategySignal`, kauzalitu – nezměněný výstup při změně budoucí svíčky, odmítnutí zastaralých dat, a bypass test bez importu exekučních vrstev).

### `RIZIKA`
* **Look-ahead bias:** Skript počítá signál výhradně z uzavřených svíček do času $t$ a výnos měří až od `open_{t+1}` (hlídat i časové značky Binance Vision `open_time` vs `close_time`!).
* **Survivorship / selection bias:** 7 dnešních likvidních symbolů jsou historičtí vítězové (zejména SOL 2021–2024). Kód musí povinně vypsat výsledky **zvlášť pro BTC+ETH** a zvlášť pro altcoiny (a odděleně pro LONG vs SHORT).
* **Funding v backtestu:** Opomenutí 8h plateb zkresluje dlouhodobé držení o desítky procent p.a.; simulátor přičítá `-pos * funding_rate` přesně v 00/08/16 UTC.
* **Skluz a kapacita:** Na 4h horizontu u top 7 párů je kapacita pro PAPER i menší účty vysoká; rizikem jsou jen prudké gapy při kaskádách, proto je v taker modelu pevný skluz `1,5 bps/strana` + stresový test při `3,0 bps/strana`.

### `PRACNOST`
* **Odhad:** **6–10 hodin** (preregistrace dodatku 2, sjednocení s `momentum_test.py`, stažení/verifikace 2022–2026 klines + fundingRate z Binance Vision, spuštění a report).
* **Závislosti na datech:** `klines` (1h/4h) a `fundingRate` z Binance Vision do `C:/Projects/_data/binance_um/` (stahování již probíhá podle `SHARED_STATE.md`).

---

## 2. Funding & Basis extrémní režimový filtr a kontrariánský signál (`funding_extreme_v1`)

Rozšiřuje již existující čistý pozorovatel `src/services/strategy_funding_observer_v1.py` (který už definuje `basis_bps` a `normalize_funding_rate`, ale dle §15 nemá povolení emitovat signály) do dvou oddělených větví: **režimový filtr** pro momentum a **samostatný kontrariánský signál** při přeplněné páce.

### `CIL_A_HYPOTEZA`
* **Hypotéza:** Extrémní kladný/záporný 8h funding rate (rolling 30denní Z-score $|Z_f| \ge 2{,}5$) signalizuje přeplněné pákové pozice; (A) jako **filtr** pro HTF momentum snižuje Max Drawdown tím, že blokuje vstupy proti hrozícímu squeeze; (B) v kombinaci se ztrátou krátkodobého momenta nebo obratem `basis_bps` jako **samostatný signál** generuje protitrendový pohyb v horizontu 8–48 h s čistou expectancy $\ge +15\text{ bps}$ po taker nákladech (12 bps RT) a inkasu/platbě fundingu.
* **Předem daná mřížka (4 varianty):**
  1. `FUND_FILTER_MOM`: Blokace LONG momentum vstupu při $Z_f > +2{,}5$ a SHORT při $Z_f < -2{,}0$.
  2. `FUND_CONTRA_Z25_H24`: Samostatný vstup proti extrému při $|Z_f| \ge 2{,}5$ + potvrzení obratu (`close_4h < EMA_12(4h)` pro SHORT, `>` pro LONG), fixní timeout 24 h.
  3. `FUND_CONTRA_Z30_H24`: Přísnější práh $|Z_f| \ge 3{,}0$ + stejné EMA potvrzení, timeout 24 h.
  4. `FUND_CONTRA_BASIS`: $|Z_f| \ge 2{,}5$ AND obrat prémia ($\Delta\text{basis}_{4\text{h}} < -5\text{ bps}$ pro SHORT, $> +5\text{ bps}$ pro LONG), exit při $|Z_f| < 0{,}5$ nebo timeout 48 h.

### `OFFLINE_SKRIPT`
* **Soubor:** `scripts/research/funding_extreme_eval.py` (navazuje na koncepty z `funding_carry_v2.py/v3.py`, jejichž obsah je `NEJISTE`, ale nesměšuje je s delta-neutrálním spot+perp carry).
* **Vstupní data:** Binance Vision 1h/4h `klines`, `fundingRate`, `markPriceKlines`, `indexPriceKlines` (nebo `premiumIndexKlines`) za 2022–2026 (`C:/Projects/_data/binance_um/`).
* **Výpočet signálu (přísně kauzálně):**
  * Z posledního *již vypořádaného* 8h fundingu $f_{\tau}$ (kde $\tau \le t$) a předchozích 90 vypořádání (30 dní) se spočítá $Z_f(t) = \frac{f_{\tau} - \mu_{90}(t)}{\max(\sigma_{90}(t), 0{,}5\text{ bps})}$. (Pozn.: pro kontinuální signál mezi vypořádáními lze navíc použít průběžný průměr `premiumIndex` od začátku aktuálního 8h okna až do času $t$, nikoli budoucí vypořádanou sazbu!).
  * `basis_bps(t)` $= \frac{\text{MarkClose}_t - \text{IndexClose}_t}{\text{IndexClose}_t} \times 10\,000$.
  * Potvrzení ztráty momenta: na 4h barech `close_t < EMA_12_t` pro SHORT (signál $-1$), `close_t > EMA_12_t` pro LONG ($+1$).
* **Simulace exekuce a nákladů:**
  * Vstup na `open_{t+1}` s taker nákladem `4,5 + 1,5 = 6,0 bps/strana` (`12,0 bps` RT); separátní běh pro pasivní maker vstup (`2,0 + 1,0 bps/strana`, fill jen při průchodu ceny skrz limitní cenu na `t+1`).
  * Během držení se přesně v časech 00/08/16 UTC účtuje $-s_t \times f_t$ (u kontrariánského obchodu např. při kladném fundingu SHORT pozice **inkasuje** kladný funding!).
* **Výstupní metriky a prahy GO / STOP:**
  * Pro filtr (`FUND_FILTER_MOM`): změna OOS Sharpe ($\Delta \text{Sharpe}$) a změna Max Drawdown ($\Delta \text{MaxDD}$) oproti základnímu HTF momentu z kroku 1.
  * Pro samostatný signál: $N_{\text{OOS}}$, Win Rate, hrubý výnos/obchod, čistý výnos/obchod (včetně fundingu), Sharpe, 95% blokový bootstrap po dnech (7d bloky).
  * **GO:**
    * Filtr: $\Delta \text{Sharpe} \ge +0{,}15$ **nebo** snížení MaxDD $\ge 15\ \%$ bez snížení čistého zisku.
    * Samostatný signál: $N_{\text{OOS}} \ge 40$ obchodů, čistá expectancy $\ge +15\text{ bps}$/obchod (taker varianta), 95% dolní mez bootstrapu $> 0$, kladný výsledek i v 2024–2026.
  * **STOP:** Pokud filtr nelepší ani Sharpe ani DD a samostatný signál nedosáhne $+15\text{ bps}$ či $N < 40$, nepouštět do PAPER.

```python
"""scripts/research/funding_extreme_eval.py — Kauzální vyhodnocení extrémů fundingu a basisu."""
from __future__ import annotations

import math
from typing import Tuple
import numpy as np
import pandas as pd


def compute_causal_funding_zscore(
    funding_events: pd.Series, window_events: int = 90, min_std_bps: float = 0.5
) -> pd.Series:
    """Spočítá rolling Z-score na 8h událostech fundingu (v desetinách či bps).
    Vstupem je řada již vypořádaných sazeb v bps s časovým indexem vypořádání.
    """
    rolling_mean = funding_events.rolling(window_events, min_periods=30).mean()
    rolling_std = funding_events.rolling(window_events, min_periods=30).std().clip(lower=min_std_bps)
    return (funding_events - rolling_mean) / rolling_std


def evaluate_contrarian_signals(
    bars_4h: pd.DataFrame,
    z_threshold: float = 2.5,
    hold_bars: int = 6,  # 6 * 4h = 24h
    rt_cost_bps: float = 12.0,
) -> pd.DataFrame:
    """Vyhodnotí ne-překrývající se kontrariánské vstupy na 4h barech.
    bars_4h musí obsahovat: open, close, mark_close, index_close, last_funding_z, settled_funding_bps.
    """
    ema12 = bars_4h["close"].ewm(span=12, adjust=False).mean()
    z = bars_4h["last_funding_z"]

    raw_side = np.zeros(len(bars_4h), dtype=np.int8)
    raw_side[(z >= z_threshold) & (bars_4h["close"] < ema12)] = -1
    raw_side[(z <= -z_threshold) & (bars_4h["close"] > ema12)] = 1

    trades: list[dict] = []
    i = 0
    n = len(bars_4h)
    opens = bars_4h["open"].to_numpy()
    closes = bars_4h["close"].to_numpy()
    fund_bps = bars_4h["settled_funding_bps"].fillna(0.0).to_numpy()

    while i < n - hold_bars - 1:
        side = int(raw_side[i])
        if side == 0:
            i += 1
            continue
        entry_idx = i + 1
        exit_idx = entry_idx + hold_bars - 1
        entry_px = opens[entry_idx]
        exit_px = closes[exit_idx]
        gross_bps = side * (exit_px / entry_px - 1.0) * 10_000.0
        # Funding započítáme za bary v držení (včetně settle na exit_idx, mimo předchozí bar)
        funding_earned_bps = -side * float(fund_bps[entry_idx : exit_idx + 1].sum())
        net_bps = gross_bps + funding_earned_bps - rt_cost_bps
        trades.append({
            "entry_time": bars_4h.index[entry_idx],
            "exit_time": bars_4h.index[exit_idx],
            "side": side,
            "gross_bps": gross_bps,
            "funding_bps": funding_earned_bps,
            "net_bps": net_bps,
        })
        i = exit_idx + 1  # bez překryvu pozic na tomtéž symbolu
    return pd.DataFrame(trades)


def _selftest() -> None:
    idx = pd.date_range("2024-01-01", periods=500, freq="4h", tz="UTC")
    rng = np.random.default_rng(11)
    close = 50000.0 + np.cumsum(rng.normal(0, 150, size=500))
    f_events = pd.Series(rng.normal(1.0, 0.5, size=500), index=idx)
    f_events.iloc[250] = 6.0  # extrémní kladný funding -> očekává se short signál
    close[250] = close[249] - 400.0  # ztráta momenta pod EMA12
    z = compute_causal_funding_zscore(f_events, window_events=90)
    df = pd.DataFrame({
        "open": close,
        "close": close,
        "mark_close": close * 1.001,
        "index_close": close,
        "last_funding_z": z,
        "settled_funding_bps": np.where(idx.hour.isin([0, 8, 16]), f_events, 0.0),
    }, index=idx)
    trades = evaluate_contrarian_signals(df, z_threshold=2.5, hold_bars=6)
    assert len(trades) >= 1 and trades.iloc[0]["side"] == -1
    assert trades.iloc[0]["entry_time"] > idx[250], "Vstup nesmí nastat na stejném baru jako signál"
    print(f"SELFTEST OK: n_trades={len(trades)}, first_net_bps={trades.iloc[0]['net_bps']:.2f}")


if __name__ == "__main__":
    _selftest()
```

### `PAPER_INTEGRACE` (až po GO)
* **Nový modul:** `src/services/strategy_funding_extreme_v1.py` (zaregistrovaný v `StrategyRegistry` jako `STRATEGY_ID = "funding_extreme"`, `STRATEGY_VERSION = "1"`, `LEARNING_SOURCE = "funding_extreme_v1"`). Znovupoužívá výpočetní pomocníky z `strategy_funding_observer_v1.py` (`basis_bps`, validace), aniž by měnil samotný `strategy_funding_observer_v1.py`.
* **Vstupy a výstup:** Přijímá `FundingObservation` + 4h historii svíček (EMA12) a historii posledních 90 vypořádaných 8h sazeb. Emituje `StrategySignal` (`side = "BUY"` / `"SELL"`, `expected_horizon_seconds = 24 * 3600`, `invalidation_price` a `initial_stop_price` na úrovni $2{,}5 \times \text{ATR}_{14}$, `target_reference_price` např. návrat na $\text{EMA}_{12}$ nebo `None`, `exit_profile = "FUNDING_24H_OR_ZSCORE_MEAN_REVERT"`, `evidence_only = True`). Režimová větev (`is_funding_squeeze_blocked(...)`) může být volána jako čistý filtr v `htf_momentum_v1` nebo `signal_router.py` (`NEJISTE`).
* **Konfigurační env proměnné (default vypnuto):**
  * `PAPER_STRATEGY_FUNDING_EXTREME_ENABLED=0`
  * `PAPER_FUNDING_FILTER_ENABLED=0`
  * `PAPER_FUNDING_ZSCORE_THRESHOLD=2.5`
* **Logovací tagy:** `STRAT_FUND_EXTREME_SIGNAL`, `STRAT_FUND_SQUEEZE_BLOCK`, `STRAT_FUND_DATA_MISSING`.
* **Testy:** `tests/test_strategy_funding_extreme_v1.py` (registrace, fail-closed při `None` v `index_price` nebo `< 30` historických periodách, kauzální Z-score, bypass test).

### `RIZIKA`
* **Look-ahead v fundingu:** Kritická chyba je použít `fundingRate` z času $t$ ještě před okamžikem vypořádání (00/08/16 UTC). Skript i live modul smí číst pouze `settled_at_ms <= now_ms` (případně pro průběžný odhad výhradně kumulativní `premiumIndex` do aktuální minuty).
* **Vzácnost událostí:** $|Z_f| \ge 3{,}0$ se vyskytuje jen několikrát ročně na symbol → vysoká variance; nutné testovat napříč všemi 7 symboly a hlídat minimální počet OOS obchodů ($N \ge 40$).
* **Trendový „short squeeze“ risk:** Při parabolickém bull runu může funding zůstat nad $+0{,}05\ \%$ celé týdny, proto je povinné potvrzení ztráty krátkodobého momenta (`close < EMA12`) a tvrdý stop-loss.

### `PRACNOST`
* **Odhad:** **5–8 hodin** (sdílí většinu datové pipeline s krokem 1).
* **Závislosti na datech:** `fundingRate` + `markPriceKlines` + `indexPriceKlines` z Binance Vision za 2022–2026.

---

## 3. Vyčerpání likvidačních kaskád + Depth20 OFI (`liq_exhaustion_v1`)

Tento krok je podle `SHARED_STATE.md` vázán na vlastní recorder `depth20 + likvidace` spuštěný od `2026-11-30` s preregistrovaným testem kolem **`2027-01-11`** (cca 6 týdnů souvislých dat). Navrhujeme jej ve dvojí roli: (a) levný **exekuční OFI filtr** pro ostatní strategie, (b) vzácný **samostatný signál vyčerpání kaskády**.

### `CIL_A_HYPOTEZA`
* **Hypotéza:** (A) Využití mikrostrukturálního `depth20` Order-Flow Imbalance (OFI přes prvních 5 cenových hladin) jako **exekučního filtru** (odložení vstupu o max 60 s při extrémně nepříznivém toku nebo širokém spreadu) snižuje realizační skluz o $\ge 1{,}5\text{ bps/strana}$. (B) Po náhlé jednosměrné likvidační kaskádě (2min objem nucených likvidací $\ge 99.\text{ percentil}$ klouzavého 14denního okna) následuje po zpomalení likvidací ($< 25\ \%$ špičky v posledních 30 s) a překlopení `depth_ofi_L5` do protisměru odraz v horizontu 15–30 min s hrubým pohybem $\ge +25\text{ bps}$ a čistým ziskem po reálném průchodu `depth20` bookem $\ge +10\text{ bps}$.
* **Předem daná mřížka (4 varianty):**
  1. `OFI_EXEC_FILTER`: Odložení taker vstupu o max 60 s při nepříznivém `ofi_L5_z` nebo spreadu $> 3\text{ bps}$.
  2. `LIQ_EXH_2M_P99_TAKER`: Okno kaskády 2 min, práh P99 (14d rolling), potvrzení `ofi_L5_z > +1.5`, taker vstup, timeout 30 min.
  3. `LIQ_EXH_5M_P995_TAKER`: Přísnější práh P99.5 v okně 5 min, timeout 45 min.
  4. `LIQ_EXH_2M_MAKER`: Stejná detekce jako (2), pasivní limitní vstup na best bid/ask po dobu max 20 s (fill pouze při průchodu ceny skrz hladinu v následných tickách/svíčkách).

### `OFFLINE_SKRIPT`
* **Soubor:** `scripts/research/liq_exhaustion_eval.py`.
* **Vstupní data:** Náš lokální recorder `depth20` + stream likvidací (`forceOrder`) od `2026-11-30` (přesné umístění, formát Parquet/SQLite/JSONL a časové rozlišení snapshotů je `NEJISTE` – skript proto odděluje `load_recorder_events()` do adaptéru). Uzavřené obchody ze stávajícího bota pro test exekučního filtru (`NEJISTE` formát exportu).
* **Výpočet signálu:**
  * **OFI L5** (Cont, Kukanov & Stoikov, 2014 `NEOVĚŘENO`) přes hladiny $k=1\dots 5$ po sobě jdoucích `depth20` snapshotů $t-1 \to t$:
    $$\text{OFI}_t = \sum_{k=1}^{5} \left( \mathbb{I}(P^b_{k,t} \ge P^b_{k,t-1}) Q^b_{k,t} - \mathbb{I}(P^b_{k,t} \le P^b_{k,t-1}) Q^b_{k,t-1} - \mathbb{I}(P^a_{k,t} \le P^a_{k,t-1}) Q^a_{k,t} + \mathbb{I}(P^a_{k,t} \ge P^a_{k,t-1}) Q^a_{k,t-1} \right)$$
    Standardizováno klouzavým 15minutovým Z-score `ofi_L5_z`.
  * **Likvidační nerovnováha:** $\text{LiqNet}_{2\text{m}}(t) = \sum_{\tau \in (t-120\text{s}, t]} (\text{SellLiq}_\tau - \text{BuyLiq}_\tau)$ (kladná hodnota = nucené prodeje longů -> kandidát na LONG odraz po vyčerpání).
  * **Vyčerpání:** $|\text{LiqNet}_{2\text{m}}(t)| \ge Q_{0{,}99}^{(14\text{d})}$ **AND** objem likvidací v posledních 30 s $< 0{,}25 \times \max_{\text{poslední 2 min}}$ **AND** `sign(LiqNet)` $\cdot$ `ofi_L5_z` $\ge +1{,}5$.
* **Simulace exekuce a nákladů:**
  * **Reálný market impact z `depth20`:** Pro taker obchod o notionalu $N_{\text{usd}}$ (např. `1 000 USD`) simulátor prochází hladiny `ask[0..19]` (pro BUY) nebo `bid[0..19]` (pro SELL) na prvním snapshotu po $t + \Delta_{\text{latence}}$ (např. `200 ms`) a počítá skutečnou VWAP exekuční cenu oproti `mid_price`! K tomu přičítá taker poplatek `4,5 bps/strana` (`9,0 bps` RT + book slippage na vstupu i výstupu).
  * **Maker varianta:** Limitní cena na `best_bid` (BUY) resp. `best_ask` (SELL); fill nastane jen tehdy, pokud v následujících 20 s best price projde *skrz* tuto úroveň (`next_ask <= limit_px` pro BUY, resp. `next_bid >= limit_px` pro SELL) – bez optimistického fillu pouhým dotykem!
* **Výstupní metriky a prahy GO / STOP:**
  * První 3 týdny dat = kalibrace prahů (jen ověření škálování), **druhé 3 týdny (~2026-12-21 až 2027-01-11) = striktně slepé OOS**.
  * **GO pro `OFI_EXEC_FILTER`:** Zlepšení exekuční ceny v OOS $\ge +1{,}5\text{ bps/strana}$ bez ztráty > 20 % příležitostí.
  * **GO pro `LIQ_EXH_*`:** $N_{\text{OOS}} \ge 15$ obchodů, průměrný hrubý zisk $\ge +25\text{ bps}$, čistý zisk po `depth20` book skluzu a poplatcích $\ge +10\text{ bps}$, kladná dolní mez denního blokového bootstrapu ($p < 0{,}05$).
  * **STOP:** Při $N_{\text{OOS}} < 15$ nebo čistém zisku $< +10\text{ bps}$ ponechat pouze `OFI_EXEC_FILTER` (pokud prošel) a sběr likvidačních kaskád prodloužit o další měsíc bez živé alokace.

```python
"""scripts/research/liq_exhaustion_eval.py — Kauzální simulátor depth20 OFI + likvidací."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, Tuple
import numpy as np


@dataclass(frozen=True)
class DepthSnapshot:
    ts_ms: int
    bids: Tuple[Tuple[float, float], ...]  # (price, qty) seřazeno sestupně
    asks: Tuple[Tuple[float, float], ...]  # (price, qty) seřazeno vzestupně


def compute_ofi_l5(prev: DepthSnapshot, curr: DepthSnapshot) -> float:
    """Order-Flow Imbalance přes prvních 5 hladin dvou po sobě jdoucích snapshotů."""
    levels = min(5, len(prev.bids), len(curr.bids), len(prev.asks), len(curr.asks))
    ofi = 0.0
    for k in range(levels):
        pb_prev, qb_prev = prev.bids[k]
        pb_curr, qb_curr = curr.bids[k]
        if pb_curr >= pb_prev:
            ofi += qb_curr
        if pb_curr <= pb_prev:
            ofi -= qb_prev

        pa_prev, qa_prev = prev.asks[k]
        pa_curr, qa_curr = curr.asks[k]
        if pa_curr <= pa_prev:
            ofi -= qa_curr
        if pa_curr >= pa_prev:
            ofi += qa_prev
    return ofi


def simulate_book_fill_bps(
    snap: DepthSnapshot, side: int, notional_usd: float, fee_bps: float = 4.5
) -> float:
    """Spočítá skluz + poplatek v bps vůči mid-price průchodem reálného depth20 booku."""
    if not snap.bids or not snap.asks:
        raise ValueError("Prázdný order book")
    mid = 0.5 * (snap.bids[0][0] + snap.asks[0][0])
    levels = snap.asks if side > 0 else snap.bids
    rem_usd = notional_usd
    spent_usd = 0.0
    filled_qty = 0.0
    for px, qty in levels:
        max_lvl_usd = px * qty
        take_usd = min(rem_usd, max_lvl_usd)
        take_qty = take_usd / px
        spent_usd += take_usd
        filled_qty += take_qty
        rem_usd -= take_usd
        if rem_usd <= 1e-9:
            break
    if rem_usd > 1e-6 or filled_qty <= 0:
        return float("inf")  # kniha nestačí pro daný notional
    vwap = spent_usd / filled_qty
    slip_bps = ((vwap - mid) / mid * 10_000.0) if side > 0 else ((mid - vwap) / mid * 10_000.0)
    return slip_bps + fee_bps


def _selftest() -> None:
    s1 = DepthSnapshot(
        ts_ms=1_000,
        bids=((100.0, 10.0), (99.9, 20.0)),
        asks=((100.1, 10.0), (100.2, 20.0)),
    )
    s2 = DepthSnapshot(
        ts_ms=1_200,
        bids=((100.0, 25.0), (99.9, 20.0)),  # nárůst bid likvidity -> kladné OFI
        asks=((100.1, 6.0), (100.2, 20.0)),   # úbytek ask likvidity -> kladné OFI
    )
    ofi = compute_ofi_l5(s1, s2)
    assert ofi > 0, f"Očekáváno kladné OFI, vyšlo {ofi}"
    cost_small = simulate_book_fill_bps(s2, side=1, notional_usd=500.0)
    cost_large = simulate_book_fill_bps(s2, side=1, notional_usd=2_000.0)
    assert cost_large > cost_small and cost_small > 4.5
    print(f"SELFTEST OK: ofi={ofi:.1f}, cost_small={cost_small:.2f}bps, cost_large={cost_large:.2f}bps")


if __name__ == "__main__":
    _selftest()
```

### `PAPER_INTEGRACE` (až po GO – až po 2027-01-11)
* **Nový modul:** `src/services/strategy_liq_exhaustion_v1.py` (registrace v `StrategyRegistry`: `STRATEGY_ID = "liq_exhaustion"`, `STRATEGY_VERSION = "1"`, `LEARNING_SOURCE = "liq_exhaustion_v1"`).
* **Vstupy a výstup:** Čte in-memory klouzavé buffery z `market_stream.py` (posledních 120 s likvidací + `depth20` snapshoty; přesné události na `event_bus.py` pro `forceOrder` a `depth20` jsou `NEJISTE`). Při splnění podmínek emituje `StrategySignal`: `side = "BUY"` / `"SELL"`, `expected_horizon_seconds = 1800`, `gross_expected_move_bps` a `expected_cost_bps` z aktuálního `depth20` průchodu bookem, `invalidation_price` = lokální extrém kaskády $\pm 0{,}5\times \text{ATR}_{1\text{m}}$, `initial_stop_price` pevný ochranný stop (např. `-40 bps`), `target_reference_price = mid_pre_cascade` (VWAP před kaskádou), `exit_profile = "LIQ_BOUNCE_30M_OR_TARGET"`, `evidence_only = True`.
* **Poznámka k OFI filtru:** Existující `src/services/ofi_guard.py` (zmíněný v `src/services/README.md`) již řeší toxicitu toku; před psaním nového exekučního filtru musí Codex ověřit, zda `ofi_guard.py` pokrývá `depth20` OFI nebo zda jej jen rozšířit/nahradit (`NEJISTE`).
* **Konfigurační env proměnné (default vypnuto):**
  * `PAPER_STRATEGY_LIQ_EXHAUSTION_ENABLED=0`
  * `PAPER_LIQ_MIN_PERCENTILE=0.99`
  * `PAPER_LIQ_OFI_FILTER_ENABLED=0`
* **Logovací tagy:** `STRAT_LIQ_EXH_SIGNAL`, `STRAT_LIQ_BOOK_THIN_SKIP`, `STRAT_LIQ_STREAM_STALE`.
* **Testy:** `tests/test_strategy_liq_exhaustion_v1.py` (OFI výpočet, market impact pro malý vs velký notional, odmítnutí tenkého booku `inf`, fail-closed při starém `market_data_event_time_ms`, registrace).

### `RIZIKA`
* **Krátká historie (6 týdnů) a nízké $N$:** Za 42 dní nastane jen omezený počet velkých kaskád; hrozí vysoká chyba odhadu. Kód proto dovoluje jen max 2 prahy a vyžaduje slepé rozdělení prvních 3 vs. druhých 3 týdnů.
* **Agregační limity Binance `forceOrder`:** Veřejný WebSocket stream likvidací může mít na Binance agregaci max 1 zpráva/s na symbol (`NEOVĚŘENO`) a při extrémních špičkách může mít latenci – proto je nutné v offline skriptu testovat i s penalizací latence `+500 ms` až `+1 000 ms`.
* **„Chytání padajícího nože“:** Ne každá kaskáda skončí v první vlně; proto je povinný požadavek zpomalení tempa likvidací ($< 25\ \%$ špičky), kladný obrat `ofi_L5` a pevný `initial_stop_price`.

### `PRACNOST`
* **Odhad:** **8–12 hodin** (včetně adaptérů pro formát lokálního recorderu a validace latence).
* **Závislosti na datech:** Vlastní recorder `depth20 + likvidace` běžící od 2026-11-30; **spuštění offline testu až po 2027-01-11**.

---

## `PLAN_PRO_CODEX`

Pořadí konkrétních úkolů pro Codex (read-only audit → implementace výzkumných skriptů → spuštění až po schválení dodatků → po případném GO implementace modulů do `src/services/`):

1. **[Hned] Posoudit dodatek 2 k `momentum_test.py` a sladit s `htf_momentum_eval.py`:** Zkontrolovat existující `_workspace/2026-12-11_momentum_prereg.md` a `momentum_test.py`; doplnit OOS okno 2024–2026, opravit účtování poplatků na hold-until-flip a přidat 8h funding. Po schválení spustit offline evaluaci a vynést verdikt (`GO`/`STOP`).
2. **[Hned poté] Připravit a spustit `scripts/research/funding_extreme_eval.py`:** Ověřit dostupnost `fundingRate`, `markPriceKlines`, `indexPriceKlines` v `C:/Projects/_data/binance_um/` a otestovat obě větve (`FUND_FILTER_MOM` jako ablaci ke kroku 1 a `FUND_CONTRA_*`) na 2022–2026 s přísnou kauzalitou vypořádání.
3. **[Před případnou PAPER integrací kroků 1–2] Audit napojení P0.8+ pipeline:** Ověřit v repu, proč jsou `signal_router.py` a `strategy_*_v1.py` v `non-wired` stavu, zda `trade_executor.py` umí izolovat paralelní pozice podle `strategy_id` (nutné, aby 4–15m legacy bot nemazal 4h–48h pozice) a jaký je přesný kontrakt `cost_model.py`.
4. **[Po GO z kroku 1 nebo 2] Implementace PAPER modulů a testů:** Napsat `src/services/strategy_htf_momentum_v1.py` a/nebo `src/services/strategy_funding_extreme_v1.py` (defaultně vypnuté přes env proměnné, se zápisem do `StrategyRegistry` a unit/bypass testy), poslat Claudeovi k nasazení s kontrolním ramenem.
5. **[K 2027-01-11] Offline test recorderu (`scripts/research/liq_exhaustion_eval.py`):** Prověřit formát uložených `depth20 + likvidace` dat a stávající `src/services/ofi_guard.py`, preregistrovat split 3+3 týdny, otestovat `OFI_EXEC_FILTER` a `LIQ_EXH_*` s průchodem `depth20` bookem a 500ms latencí.

---

## `ZÁPIS_DO_SDÍLENÉ_PAMĚTI`
Implementační plán top 3 strategií: (1) `htf_momentum_v1` (4h/1d hold-until-flip + 8h funding, OOS 2022–2026), (2) `funding_extreme_v1` (filtr k momentu + kontrariánský signál nad Z-score fundingu), (3) `liq_exhaustion_v1` (depth20 OFI filtr + vyčerpání kaskád od 2027-01-11).
Všechny 3 větve mají přeregistrované offline skripty (`scripts/research/*_eval.py`) s přísným `GO/STOP` prahem (expectancy >= +15 bps resp. +10 bps, blokový bootstrap po dnech p < 0,05) před připojením do P0.8+ `StrategyRegistry` (default vypnuto).
Codex musí před PAPER integrací ověřit `non-wired` stav `signal_router.py`, podporu multi-strategy pozic v `trade_executor.py`, kompatibilitu s `ofi_guard.py` a formát lokálního recorderu.