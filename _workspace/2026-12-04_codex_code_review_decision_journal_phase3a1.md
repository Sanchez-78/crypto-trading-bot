# Codex code review — decision journal phase 3a-1 (round 1)

- Date: 2026-12-04
- Commit reviewed: df83dd5
- Tokens: 49 190
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

**Blokující vady**  
Odkazy bez adresáře míří do `scripts/research/pdj_evaluate.py`.

1. `pdj_evaluate.py:645,863` — Fit přijme i pozdější archiv `final`. Regrese `tests/test_pdj_evaluate.py:195–212` přímo používá otevření z TEST s `entry_ts` přepsaným do TRAIN. Vyžadovat archiv TRAIN pořízený v předepsaném okně. Termín fitu ověřit i při dokončení a uložení parametrů.

2. `pdj_evaluate.py:653–659` — TRAIN přijme pozici s cizím `research.pid`, pokud má správné `rde_decision`, snímek a štítek. Před fitem ověřit původ podle identity příslušného běhu včetně bootu a nonce. Anomálii vyřadit a vykázat.

3. `pdj_evaluate.py:194–202,738–739` — Prázdný manifest projde a evaluátor přečte všechny soubory. Přepsaný práh projde i s původním `model_sha256`. Vyžadovat hash každého čteného vstupu a proti otisku uloženému před TEST ověřit parametry včetně `freeze`, `T0` a odvozeného okna.

4. `pdj_evaluate.py:292–295` — R1 pořízené o den později splní dolní časovou mez. Pozdě dopsané projekce pak mohou snížit `no_projection` pod 2 %. Ověřit i předepsané okno konečného exportu podle §B:1093–1095.

5. `pdj_evaluate.py:343–347` — Samotný `research_close` dodá chybějící `open_seq`, i když příslušné ID není v JSON ani v close žurnálu R1/R2. P4 projde přes ztracené otevření. Řadu dokládat pouze pozicemi z autoritativního sjednocení.

6. `pdj_evaluate.py:254–275,352–362,423–429` — R1 JSON může překrýt cizí PID v R2. Close člena bez `research_close` a bez projekce také projde jako `in_flight`, pokud R1 JSON doloží otevření. Ověřit vlastníka před deduplikací v každé kopii a potvrzení každého close člena vyžadovat i bez projekce.

7. `pdj_evaluate.py:307–314` — Samé `NULL` v identitě vlákna splní kontrolu jediného vlákna a `foreign_json_writes=NULL` se převede na nulu. Vyžadovat doloženou identitu potvrzujícího vlákna, shodu sledovaných řádků a skutečnou nulu čítače.

8. `pdj_evaluate.py:454–461` — `journal_only` spojí `open` s kotvou pokusu jiného běhu jen podle `trade_id`. Shodné ID a číselné `m0` jiného bootu mohou překlopit mez 2 %. Vyžadovat `opened` ze stejného `run_id`.

9. `pdj_evaluate.py:470–487` — Poslední `health` dvě minuty před koncem TEST a další deset minut po konci tvoří mezeru nad pět minut. Kód započte nulu. Nejprve určit celé intervaly nedostupnosti včetně ukončení běhu, potom sečíst jejich průnik s TEST.

10. `pdj_evaluate.py:511–530` — `regime=None` projde jako nulový one-hot. Číselná hodnota s `null_kind=loss` také projde. Ověřit kategorie, původ kotace `binance_ws` a konzistenci hodnot s `null_kind`. Nezpůsobilý snímek ve třídě `frozen` znamená ponechat, v TRAIN vyřadit.

11. `pdj_evaluate.py:682–693` — Při rozporu času snímku s `ref` vrátí `snapshot_for` hodnotu `None`. S `collecting=False` se ziskový obchod započte jako doloženě ponechaný. Rozlišit skutečnou absenci snímku od rozporné vazby. Rozpor patří do `disputed`.

12. `pdj_evaluate.py:798–803` — 999 doložených obchodů v 19 dnech a jeden sporný ve dvacátém dni splní obě minima, pokud jsou splněny počty ponechaných a vynechaných. Podle §B:1166–1167 počítat minima bez sporných. Ve vlastní Δ je zachovat.

13. `pdj_evaluate.py:69–72` — Znak `#` v cestě může ukončit SQLite URI před `mode=ro`. `query_only` se nastavuje až po otevření spojení. Sestavit URI pomocí `Path.resolve().as_uri()` a teprve připojit `?mode=ro`.

**NIT**

- `pdj_evaluate.py:825–836` — Doplnit denní počty tříd, dostupnost po dnech a zdrojích, `label_known`, stáří a rozdíl kotací, výsledek pro `scoreable=1`, nesoulady UTC/mono a samostatné vykázání přítomnosti v JSON a `stage`.
- Testy `NOT_RUN` podle zadání.