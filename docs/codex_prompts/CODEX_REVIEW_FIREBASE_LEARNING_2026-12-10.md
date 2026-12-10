# Codex: revize využití Firebase v procesu učení (2026-12-10)

Odpovídej česky, max. ~600 slov. Nic neměň. Čti jen:
- `_workspace/firebase_learning_review_20261210/findings.md` (celý; fakta ze serveru, jen čtení);
- `src/services/paper_close_pipeline.py` ř. 35–50 a 200–215;
- `src/services/trade_executor.py` ř. 1640–1700;
- `src/services/firebase_learning_persistence.py` ř. 20–160;
- `src/services/emergency_health_monitor.py` ř. 45–70 a 155–180;
- `docs/remediation/DECISION_STATUS_2026-10-15.md` ř. 80–95.
(Lokální soubory se mohou lišit od serveru; kde se liší, platí citace ve findings.)

## Otázky
1. Souhlasíš se závěrem, že hlavní učící smyčka (P0.8+ / `paper_source_learning`) je lokální a Firebase je jen telemetrie, archiv a záloha starého učení? Je to správný stav, nebo by Firebase měl nést i stav P0.8+ učení (přežití ztráty disku)? Doporuč.
2. Vada 1 (`trades_paper` selhává u ~75–80 % zavření): (a) sanitizovat (`_sanitize_doc`/převod `TrendFeatures`) a psát dál (+~300 zápisů/den), (b) přestat psát `trades_paper` pro P0.8+ (duplikát `v5_trades`), (c) jiné. Přejmenovat log? Rozhodni.
3. Vada 2 (falešný `LEARNING_STALL`, readiness `learning_updates=0`): opravit monitor tak, aby uznal P0.8+ učení (jaký marker), nebo ho pro starý tok vypnout? Rozhodni minimální změnu.
4. Vada 3 (neomezená FIFO fronta zálohy): opravit teď (držet jen poslední stav), nebo nechat?
5. Starý `PaperAdaptiveLearning` je od 2026-12-07 zmrazený (žádný eligible zdroj). Je to v pořádku podle N4/F5, nebo je to nový problém (např. segment_weights/cooldowny se už nikdy neaktualizují, ale dál ovlivňují vstupy)? Co ověřit?
6. Pořadí a podmínky: vše až po skončení E2 běhu 5; samostatné commity, testy, review, nasazení jako samostatný krok. Souhlasíš, nebo jiné pořadí?

Formát: pro každou otázku `ROZHODNUTÍ:` + 1–3 věty zdůvodnění; na konci seznam úkolů s prioritou P0–P3 a rizika.
