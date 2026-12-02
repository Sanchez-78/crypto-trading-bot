# Výsledek předregistrovaného měřicího okna (2026-11-25 09:00 → 2026-12-02 09:00 UTC)

**Verdikt skriptu: `KEEP_CURRENT`** (štítek `NO_CHANGE`, doporučený řez −25). Konfigurace se nemění.

## Provenience

- **Pravidlo:** `_workspace/2026-11-26_threshold_window_decision_rule.md` rev. 3
  (SHA-256 `cf487fbb…b3c8`), Codex **APPROVE_RULE** R3 (`_workspace/2026-11-26_codex_rereview_threshold_window_rule_r3.md`).
- **Skript:** `scripts/research/threshold_window_eval.py`, SHA-256 `1f999cc1c0a5e8d9eaefbaa2cbcdc5dbe623ac1efcc4e4c78816a5a36f26d4d0`.
  Shoduje se se schválenou revizí, testy `0533d5ae…0755` také.
- **Spuštění:** jednou, 2026-12-02 09:43:15 UTC (`evaluated_at` 1796204595). Tedy ≥ END + 30 min.
  - Příkaz: `ssh … 'python3 -I - --db /opt/cryptomaster/local_learning_storage/cache.sqlite' < scripts/research/threshold_window_eval.py`.
  - rc 0. DB byla otevřena jen pro čtení (`mode=ro`, `query_only`).
- **Výstup:** `_workspace/threshold_window_20261202/result.json`, SHA-256
  `d9923250107c43b7afd738d99bba88b86da2c0184248f02d3ca0340f5a868533` (4 840 B).

## Populace

| | Hodnota |
|---|---:|
| Obchody okna | 2 007 |
| Populace brány G (predikce ≥ −25) | 2 007 (≥ 1 000 → hodnotí se) |
| Bez predikce | 0 |
| Pod −25 | 0 |
| Chybějící `pnl_usd` | 0 |

## G (současný práh −25)

- n 2 007: 445 výher, 1 155 ztrát, 407 flat.
- **Kanonický WR 22,2 %** (jen popis).
- **Průměr −8,51 bps/obchod**, 95% CI přes dny [−10,05; −7,12] (8 bloků). Kumulativně −17 080 bps.
- PF 0,40. USD jen popisně: −12,81 USD.

## Řezy (ponechané K_c vs nově vyřazené D_c)

| Řez | K: n, průměr bps, WR, PF | D: n, průměr bps | K−D 95% CI | p (1str.) | Testovatelný | Holm |
|---|---|---|---|---:|---|---|
| −10 | 652, −7,11, 27,8 %, 0,50 | 1 355, −9,19 | [−0,53; +4,45] | 0,061 | ano | nezamítnuto (> 0,0125) |
| 0 | 98, −0,60, 44,9 %, 0,96 | 1 909, −8,92 | [+1,97; +13,70] | 0,0087 | **ne** (\|K\| = 98 < 100) | v rodině jako `None` |

- **Řez −10.** Ponechané obchody jsou o ~2 bps lepší než vyřazené, ale rozdíl není průkazný. Průměr zůstává zřetelně záporný: CI [−10,16; −4,43].
- **Řez 0.** Podle předregistrace je netestovatelný: chybí 2 obchody do minima 100. Jeho p-hodnota se do rozhodnutí nepočítá.
  - Popisně je to nejsilnější rozdíl. Ponechané obchody mají −0,60 bps, CI [−7,38; +4,85] na 7 blocích, vyřazené −8,92.
  - Stejný směr ukázal smoke test na 7 dnech **před** T0: −4,02 vs −8,93, p 0,0147.
  - I tak je průměr ponechaných záporný a CI obsahuje nulu. Kladný P/L to neprokazuje.
  - Řezu 0 odpovídalo 98 z 2 007 obchodů tohoto okna (4,88 %). Zbývajících 95,12 % leželo pod tímto prahem.
- **Holm:** u −10 nic nezamítá. Řez 0 nelze schválit, takže žádný řez není způsobilý → `KEEP_CURRENT`.

## Kalibrace `predicted_net_edge_bps` (G)

- Pearson 0,085, Spearman 0,056.
- Realizovaný průměr podle kvintilů predikce: −11,50 / −8,24 / −8,39 / −7,22 / −7,20 bps.
- Nejnižší kvintil je nejhorší. Horní dva kvintily se ale prakticky neliší a predikce v horním kvintilu (průměr −1,56) nadhodnocuje realitu (−7,20).
- Třídění je tedy slabé a monotónní jen hrubě.

## Co z toho plyne (hypotézy, ne závěry)

- **V tomto okně měly G i obě ponechané skupiny záporný průměrný čistý výsledek** (G −8,51 bps při WR 22,2 %).
  Pravidlo nedoporučilo zpřísnění a kladná očekávaná hodnota se neprokázala.
- **Vyšší WR u přísnějších řezů je jen popis výběru**: 27,8 % u −10 a 44,9 % u 0. Kauzálním účinkem změny prahu to není.
  WR > 50 % ani kladný P/L žádný řez nedosáhl.
- **Řez 0 je kandidát na hypotézu pro nové, samostatně předregistrované okno.** Zatím ho nelze použít:
  - vzorek je malý;
  - P/L je i tak záporný;
  - v tomto okně ležely pod nulovým prahem 95,12 % obchodů; budoucí objem sběru je jen odhad.
  - Případný návrh by šel ke Codexu jako nový protokol, ne jako výklad tohoto výsledku.
- Data pro rozpoznání ztrátového vstupu má dodat žurnál rozhodnutí a cesty pozic (návrh rev. 8, re-review
  Codexu R8 čeká).

## Akce

- Konfigurace, TP/SL, náklady, REAL, Stonkfly ani sběrač **beze změny** (pravidlo: `KEEP_CURRENT` → nic).
- Audit výsledku u Codexu: `docs/codex_prompts/CODEX_AUDIT_THRESHOLD_WINDOW_RESULT_2026-12-02.md` →
  `_workspace/2026-12-02_codex_audit_threshold_window_result.md`.
  - Verdikt **`ACCEPT_RESULT`**. Tři formulace jsou opravené podle auditu: zobecnění za okno, přesný podíl vzorků
    a revize žurnálu.
  - Doporučení: ponechat −25 bps. Samostatné okno pro řez 0 teď nedoporučuje, protože průměr ponechaných byl
    v obou obdobích záporný (−4,02 a −0,60 bps). Přednost má žurnál rozhodnutí a cesty pozic.
