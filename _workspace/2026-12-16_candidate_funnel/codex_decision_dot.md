**1. Nula rozhodnutí DOT má několik možných příčin. Konkrétní příčinu za sledovaných 24 hodin zatím nelze určit.** Rozhodovací řádek vzniká až pro výsledek vrácený z `evaluate_symbol()`. DOT je ve výchozí sadě, ale `PAPER_P0_8_PLUS_SYMBOLS` ji může celou přepsat. Evaluátor při méně než 200 svíčkách tiše vrátí `[]`. I s dostatečnou historií mohou všechny tři strategie vrátit nulu kandidátů. Výjimky generátoru či routeru mají vlastní varování. Stará tržní data i odmítnutí registrem už produkují `code=` a kontrola živé kotace pro otevření následuje až po výpisu. [Výběr symbolů](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_shadow_evaluator.py:193) · [Minimum 200](C:/Projects/CryptoMaster_srv/src/services/regime_classifier_v1.py:37) · [Čtení svíček](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_shadow_evaluator.py:335) · [Generování](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_shadow_evaluator.py:365) · [Výjimka routeru](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_shadow_evaluator.py:417) · [Pořadí výpisu](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:312)

Claude má pouze pro čtení vytáhnout startovní `symbols=` pro PID 118735, jeho efektivní `PAPER_P0_8_PLUS_SYMBOLS` a varování pro DOT za stejné okno. Pro DOT a kontrolní ETH porovnat počet dokončených 1m svíček, čas poslední svíčky, režim a počet kandidátů každé strategie na shodných pravidelných ticích. Pokud historické snímky chybějí, rekonstrukci označit jako replay. Serverovou extrakci spustit přes `systemd-run --scope --slice=system.slice -p CPUWeight=10 -p IOWeight=10 nice -n 19 ionice -c3`. [Startovní výpis](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:477)

**2. Diagnostika DOT má přednost před LTC replayem.** Pokud efektivní seznam DOT vynechává, nejmenší změna je připojit `DOTUSDT` k dosavadní hodnotě v drop-inu a zachovat každý stávající symbol. Pokud DOT už je účinný a strategie správně vracejí nulu, pokračovat LTC replayem. Poruchu svíček nejdřív reprodukovat a opravu pokrýt regresním testem.

Po případné změně porovnat 24 h proti předchozím 24 h při cooldownu 60 s. Podmínkou ponechání jsou doložené rozhodnutí DOT, alespoň stejný celkový počet otevření **i** otevření na 100 ticků, p99 ≤ 110 % základny, nerostoucí outbox, Firestore < 20 000 zápisů/den a nulové nové chyby zápisu, `interrupted`, tracebacky, neočekávané restarty či výpadky Stonkfly. [Předchozí rozhodnutí](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/codex_decision_lever.md)

**3. Logování může po review sdílet restart s potvrzenou opravou DOT.** V obsluze výjimky učení doplnit k již zaznamenanému typu skutečné místo vzniku. Do stávajícího řádku připojit ID a první důvod. [Router](C:/Projects/CryptoMaster_srv/src/services/signal_router.py:368) · [Výpis](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:314)

```diff
--- signal_router.py
+++ signal_router.py
@@
             p0_reason = f"paper_learning invalid_history_or_config error={type(exc).__name__}"
+            tb = exc.__traceback__
+            while tb.tb_next is not None:
+                tb = tb.tb_next
+            frame = tb.tb_frame
+            p0_reason += f" site={frame.f_globals['__name__']}.{frame.f_code.co_name}:{tb.tb_lineno}"
--- p0_8_plus_live_pipeline.py
+++ p0_8_plus_live_pipeline.py
@@
-                "[P0_8_PLUS_LIVE] %s %s %s regime=%s quote=%s admitted=%s code=%s net_edge=%.2fbps data_age_ms=%d",
+                "[P0_8_PLUS_LIVE] %s %s %s regime=%s quote=%s admitted=%s code=%s net_edge=%.2fbps data_age_ms=%d"
+                " signal_id=%s reason=%r",
@@
                 r.evaluation.evaluated_at_ms - r.signal.market_data_event_time_ms,
+                r.signal.signal_id, r.evaluation.decision_reasons[0],
```

Test routeru má vyvolat `OSError` uvnitř testovací funkce `read_outcomes` a ověřit zamítnutí, `error=OSError` i `site=…read_outcomes:`. Do existujícího testu `caplog` přidat následující kontrolu stejného rozhodovacího řádku. Navržené testy mají stav `NOT_RUN`. [Test routeru](C:/Projects/CryptoMaster_srv/tests/test_paper_source_learning_router.py) · [Test výpisu](C:/Projects/CryptoMaster_srv/tests/test_p0_8_plus_live_pipeline.py:225)

```python
assert f"signal_id={candidate.signal.signal_id} reason={candidate.evaluation.decision_reasons[0]!r}" in line
```

DECISION: `VERIFY_DOT_FIRST` — drop-in pouze při prokázaném vynechání DOT. LTC replay zůstává další možností.

**ZÁPIS_DO_SDÍLENÉ_PAMĚTI**

2026-12-16 · Codex · Nula řádků DOT sama neurčuje příčinu. Ověřit účinnou sadu, 200 dokončených svíček a výstupy strategií. Diagnostické logování může po review sdílet restart s opravou.