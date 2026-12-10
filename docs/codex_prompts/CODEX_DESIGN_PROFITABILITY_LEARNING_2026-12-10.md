# Codex: jak zlepšit učení a ziskovost (2026-12-10)

Česky, max. ~700 slov. Nic neměň. Rozhoduješ ty. Uživatel: „pokud bot negeneruje zisk, je k ničemu“. Jen PAPER; TP/SL a náklady se ladit nesmí bez důkazu (viz `RESEARCH_PIVOT_CHARTER.md` ř. 28–65, čti jen tyto řádky).

## Čerstvá data (ověřená záloha 2026-12-10 12:09 UTC, epocha od 2026-11-23)
`_workspace/2026-12-10_epoch_report/report.md` (čti jen sekce „Celkem“, „Proč se učení…“, souhrnné řádky zdrojů):
- n=5 359, WR 30,4 %, net −7,40 bps/obchod (bootstrap po dnech [−8,7; −6,0]), 18 dnů, ~300 obchodů/den, žádný den kladný (nejlepší 12-03 −1,9).
- Hrubý pohyb po vstupu +1,53 ± 0,86 bps vs náklad ~9 bps. Kalibrace: predikce gross 6,2 vs realita 1,5, Pearson 0,04. MFE≥10 bps 62 % ≈ MAE≤−10 bps 62 % (bez směrové výhody).
- Výstupy: HARD_STOP_VOLATILITY 1 437× −39,7; DYNAMIC_TARGET_EXIT 992× +37,3; HARD_STOP_STRUCTURAL 1 033× −1,3; TIMEOUT 1 003× −7,9; SL 374× −37,8; TP 251× +32,9; TREND_INVALIDATED 269× −16,8.
- Zdroje: trend_cost_aware 4 166× −7,4; sideways_mean_reversion 892× −9,3; volatility_breakout 262× −2,4 (CI [−7,0; +1,7], SELL 119× +1,3); evidence_collection 39× +0,9 (SD 67). Stop pravidlo: STOP_NO_EDGE pro první dva, BUDGET_EXHAUSTED pro breakout.
- Učení: `PAPER_LEARNING_CONTROL_FRACTION=1` (operátorem, sběr bez výběru) → všech 5 313 obchodů = CONTROL, ADAPTIVE n=0; učení tedy nic nefiltruje. Diagnostika: rozdíly kontextů prokázané (χ² p=0,011, 33 kontextů), stálost mezi polovinami ρ=0,32, ale odhad učení vs výsledek ρ=−0,01.
- Můj walk-forward (jen minulé uzavřené obchody, výběr kontextu když minulý průměr > práh): nejlepší −3,4 ± 3,4 bps (n=195; kontext src/sym/side, min 30, posledních 100), ostatní −4 až −17 bps. Výběr podle kontextu ani hodiny zisk mimo vzorek nedává.

## Historie (už NO_EDGE / NO-GO, neopakovat)
Futures flow H1–H7, event screen E1/E2, funding carry, DEV_FADE, mikrostruktura proti nákladové zdi, retune TP/SL (MFE TIMEOUT ~7,8 bps vs TP 35–47), práh −25 (KEEP_CURRENT). Stonkfly jen BUY bez edge (nevypínat). Recorder order book depth20 + likvidace běží od 2026-11-30 (výzkum až po ≥6 týdnech, tj. ~2027-01-11, s preregistrací). Žurnál rozhodnutí (fáze 3c, E2 běh 6 čeká) má umožnit offline filtr B.

## Páky k posouzení (rozhodni pořadí, co zamítnout, co hned)
1. **Zastavit krvácení:** strategie se STOP_NO_EDGE dál obchodují ~300×/den jen kvůli sběru dat. Snížit objem na minimum potřebné pro důkaz (např. CONTROL jen na zlomku, nebo vypnout trend/sideways a nechat breakout + evidence)? Co z dat ještě potřebujeme (žurnál/filtr B)?
2. **Delší horizont (charter „larger-move“):** offline feasibility na historických svíčkách Binance USDM (1h/4h/1d, desítky symbolů, time-series/cross-sectional momentum, purged walk-forward), cíl gross ≫ 18 bps round-trip. Bez nové infrastruktury, jen skript nad veřejnými daty.
3. **Exekuce maker:** z dat recorderu odhad, zda maker vstup/výstup s modelem fronty sníží náklad pod ~3 bps bez adverse selection, která sežere gross 1,5 bps (realisticky?).
4. **Nová informace:** order book/likvidace po 6 týdnech (preregistrace teď?).
5. **Učení:** má smysl zapnout ADAPTIVE (CONTROL 0,2) nyní, když walk-forward ukazuje negativní výběr? Nebo učení přepnout na čistě „ztrátové veto“ (blokovat kontext jen při robustně záporném průměru), nebo počkat na filtr B?
6. Něco lepšího, co jsem přehlédl.

## Formát
`ROZHODNUTÍ` (seřazený plán ≤5 kroků s kritériem GO/STOP pro každý), `HNED` (co udělat dnes, bez rizika pro PAPER/REAL), `ZAMÍTNUTO` (+ proč), `UPOZORNĚNÍ` (realistické očekávání ziskovosti).
