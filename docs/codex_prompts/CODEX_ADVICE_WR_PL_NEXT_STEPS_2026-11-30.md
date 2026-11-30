# Rada: co dál zlepšit, když WR i P/L jsou stále špatné (Codex, 2026-11-30)

Jsi **poradce a auditor**, ne implementátor. Bez SSH, nasazení a zápisu souborů. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-11-30_codex_advice_wr_pl_next_steps.md`, posoudí ji a navržené kroky
provede sám, každý se samostatným review.

**Otázka operátora:** „poraď se s codexem co ještě zlepšit, WR a P/L jsou stále špatné“. Cíl: WR > 50 % a
kladné P/L. Pouze PAPER.

## Současný stav (dashboard 2026-11-30 ~09:40 UTC, jen čtení)

Performance epocha `17b9bb8a…`:
- n = 2 056 uzavřených, WR 23,6 % (485 W / 1 192 L / 379 flat);
- PF 0,43, net −175,99 % součtem procent (≈ −8,6 bps/obchod), −13,19 USD.
- Výstupy:

| Důvod | Počet |
|---|---|
| TIMEOUT | 582 |
| HARD_STOP_STRUCTURAL | 520 |
| HARD_STOP_VOLATILITY | 389 |
| DYNAMIC_TARGET_EXIT | 204 |
| SL | 134 |
| TREND_INVALIDATED | 132 |
| TP | 95 |

- `policy_mean_net_bps` podle zdroje:
  - trend_cost_aware −7,96;
  - sideways_mean_reversion −4,68;
  - volatility_breakout −1,30.
- Lifetime: 29 842 obchodů, PF 0,65.
- Náklad round-trip ~9 bps.

## Co už je vyloučené nebo probíhá (přečti)

- `RESEARCH_PIVOT_CHARTER.md` (rámec výzkumu).
- Mikrostruktura: zeď nákladů. 10 cenových rodin bez edge. Funding carry NO-GO. Futures-flow H1–H7 NO_EDGE
  (`_workspace/64_codex_new_signal_source_screen.md`).
- EVENT screen E1/E2: NO_EDGE (`_workspace/2026-11-26_event_screen_result.md`) a tvůj posudek
  `_workspace/2026-11-26_codex_review_event_screen_result.md`, který doporučil přeformulovat cíl nebo sbírat
  novou třídu informací.
- TIMEOUT dominance není geometrie: MFE ~7,8 bps vs. TP zóna 35–47 bps
  (`_workspace/43_timeout_dominance_no_edge_confirmation.md`).
- Měřicí okno do 2026-12-02 09:00 UTC s předregistrovaným pravidlem pro práh `PAPER_PROBE_MIN_NET_BPS` (−25 → −10
  / 0), vyhodnocení 2. 12. ≥ 09:30 UTC (`_workspace/2026-11-26_threshold_window_decision_rule.md`). **Do té doby
  se parametry bota nemění.**
- Sběrač order booku a likvidací (rev. 8) běží od 2026-11-26. Výzkum nad daty až po ≥ 6 týdnech a s vlastní
  předregistrací (`docs/OPERATING_STATE.md`, `_workspace/2026-11-26_micro_recorder_design.md`).

## Pevné hranice

- Jen PAPER, žádná REAL cesta.
- TP/SL a náklady se nemění bez důkazu a review.
- Stonkfly zůstává ve stínovém režimu.
- Měřicí okno se nenarušuje.
- Implementuje Claude, ty radíš.

## Otázky

1. **Diagnóza:** z výstupů a WR 23,6 % plyne, co je hlavní zdroj ztráty (výběr vstupů, exit geometrie, náklady)?
   Je ve vztahu WR a P/L rozpor? Vysoké WR jde koupit těsným TP za cenu horšího P/L. Co dává smysl
   optimalizovat?
2. **Seřazený seznam konkrétních kroků** (nejvýš 6), které mají realistickou šanci zlepšit P/L a WR. U každého:
   - očekávaný účinek a z jakého důkazu plyne;
   - co přesně změnit nebo změřit, s odkazy na soubory a řádky;
   - riziko a jak ho ověřit předem (offline, shadow, předregistrace);
   - zda smí proběhnout před 2. 12., nebo až po vyhodnocení okna.
3. **Rychlé výhry v rámci PAPER:** zastavit zjevně ztrátové segmenty, například `trend_cost_aware` −7,96 bps,
   nebo omezit počet obchodů s předpovědí pod nákladem? Jaký důkaz by k tomu stačil bez p-hackingu?
4. **Exity:** podíl HARD_STOP_STRUCTURAL/VOLATILITY je 909 z 2 056. Je to známka špatného umístění stopu, nebo
   jen projev chybějícího edge? Jak to rozlišit offline (MFE/MAE, counterfactual) bez přeladění na šum?
5. **Upřímné hodnocení:** je cíl WR > 50 % a P/L > 0 se současnou signální sadou realistický? Pokud ne, co je
   nejlepší další investice (maker exekuce s modelem fronty, data ze sběrače, přeformulování cíle, jiný
   horizont)?
6. **Co měřit na dashboardu**, aby bylo zlepšení prokazatelné a nešlo o šum. Minimální n, metrika, okno.

## Doplněno: rozklad ztrát v epoše

`_workspace/2026-11-30_wr_pl_loss_decomposition.md` (popisné, jen čtení):
- **Ztrátu nesou rychlé tvrdé stopy.** HARD_STOP_VOLATILITY + SL = 523 obchodů (25 %), ≈ −19 900 bps, tedy víc
  než celá ztráta epochy. Medián MFE jen 3,5 bps.
- Výhry TP/DYN +33 až +37 bps (299 obchodů).
- TIMEOUT ≈ −náklad.
- 35 % obchodů má MFE ≥ 18 bps.
- Rozdíly mezi symboly, směry a režimy jsou malé, nikde kladné.

**Otázka 7:** dá se „okamžitě špatný“ vstup (MFE < ~5 bps a rychlý MAE) rozpoznat **před vstupem** z dostupných
příznaků (`tags_json`, predikce, režim, spread, data ze sběrače až po ≥ 6 týdnech)? Nebo je lepší brzký exit
podle chování v prvních sekundách či minutách (`time_to_mae_ms`, `shadow_excursion.sqlite`, 12 GB cest)? Jak to
předregistrovat a otestovat out-of-sample, aby to nebylo přeladění?
