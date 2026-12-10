# Codex: code review oprav Firebase/učení (2026-12-10) před nasazením

Odpovídej česky, max. ~600 slov. Nic neměň. Tvoje rozhodnutí: `_workspace/firebase_learning_review_20261210/codex_review.md` (body 3, 4) a `_workspace/firebase_fixes_20261210/codex_decision_trades_paper_backup.md` (1 = c, 2 = záloha).

Čti jen:
- `_workspace/firebase_fixes_20261210/artifact.diff` (celý, ~330 řádků; artefakt = bajty ze serveru + diff, `MANIFEST.sha256` pre/post);
- `scripts/ops/learning_backup.py` (celý, ~190 řádků);
- `tests/test_firebase_learning_fixes_20261210.py` a `tests/test_learning_backup.py` jen podle potřeby.

## Co se změnilo
1. `trade_executor._save_paper_trade_closed` (tvé ROZHODNUTÍ_1 = c): zápis do `trades_paper` beze změny; `[PAPER_EXIT]` právě jednou po úspěšném lokálním uložení, ve vlastním try (chybné pole nepřeskočí `.add`); chyba zápisu = `[TRADES_PAPER_WRITE_FAILED] trade_id symbol error` (zkráceno na 200 znaků, dřív celý záznam v `LEARNING_WRITE_FAILED`). Test porovnává volání `.add` staré vs. nové funkce (úspěch i selhání: stejný počet a obsah).
2. `emergency_health_monitor.detect_learning_stall` (bod 3): stall jen pro uzavření starého toku čekající na aktualizaci – `[PAPER_EXIT]` z `paper_trade_executor` (nese `training_bucket=`), bucket mimo `P0_8_PLUS*`/`D_NEG*`, reason ≠ `TIMEOUT_NO_PRICE`; vyřízeno markerem se stejným `trade_id` (`V5_BRIDGE_LEARNING_UPDATE`, `PAPER_CANONICAL_LEARNING_UPDATE`, `PAPER_LEARNING_SHADOW_SKIP`, `LEARNING_SKIPPED`, `PAPER_POSITION_QUARANTINED`) v libovolném pořadí/dávce; prodleva od prvního spatření uzavření, > 600 s = stall; slovníky omezené na 500. Při startu žádný alarm. Řetězec „Learning active“ zachován (starý test).
3. `metrics_publisher`: pole `learning_metrics_scope="legacy_paper_adaptive"` v dashboard i readiness payloadu (Android kontroluje jen povinná pole) a `scope=` v obou logech.
4. `firebase_learning_persistence` (bod 4) – **nový nález během implementace**: stará „záloha“ volala `firebase_client.save_batch()` = zapisovač dávky OBCHODŮ; `_slim_trade()` zahodil všechna pole učení, takže se stav učení nikdy nezálohoval, a každá synchronizace (12-06: 36×) uložila prázdný fantomový „obchod“ do `trades_paper`, do `_HISTORY_CACHE` (čte `load_history`) a do `system/stats` (+1 trade). Nově: čeká jen nejnovější snímek; zápis mimo zámek jedním dokumentem `learning_state/regime_tp_strategy` = `{state_json, schema_version, state_timestamp, saved_at}` (Firestore neumí vnořená pole `rolling100`), kontrola `_can_write(1)` a `_record_write(1)`; při chybě se vrátí jen pokud nepřišel novější. Dnes 0 uložení/den (starý tok zmrazen) → za běhu žádný rozdíl; fantomy přestanou až při obnovení starého toku.
5. `scripts/ops/learning_backup.py` (ROZHODNUTÍ_2): `snapshot` na serveru (zdroje jen `mode=ro`+`query_only`, `BEGIN` → počty + otisk projekce `read_outcomes` + `backup()` v jednom snímku, kontrola kopie, opakování sady při změně mtime/size zdrojů či journalu, prázdná projekce = chyba) a `verify` lokálně (sha256 vs manifest, obnova do prázdného temp adresáře, `integrity_check`, počty, otisk). Místo volání `read_outcomes` pro konkrétní kontexty porovnávám otisk všech řádků, které `read_outcomes` čte (`paper_source='p0_8_plus_evidence_collection'`, všechny jeho sloupce + `learning_source`): `read_outcomes` je čistá funkce těchto řádků a kontextu, takže shoda platí pro každý kontext (kontext nelze z řádku sestavit – chybí `strategy_version`, `profile_signature`). Obě DB jsou v rollback-journal režimu (bez WAL) → čtecí zámek krátce blokuje zápis bota (timeout bota 5 s); záloha poběží až po E2.

## Testy
Nové 23 + 9 passed; existující testy dotčených modulů nad overlay kopií repa s artefaktem: 169 passed, 1 failed = `test_firebase_learning_persistence_schema::…restart_cycle_preserves_qualification`, který padá stejně i na nezměněném lokálním kódu (lokální `paper_adaptive_learning.py` je rozpracovaný mimo git). Lokální outbox hash beze změny během testů.

## Nasazení (plán, po skončení E2 běhu 5 a ověřeném úklidu)
Preflight: plné sha256 4 souborů na serveru = `pre` (jinak STOP), záloha do `/root/backup_firebase_fixes_20261210/`, `py_compile` artefaktu, `install -o root -g root -m 644`, ověřit `post`, `systemctl restart cryptomaster`, ověřit active/nový MainPID/PAPER/`tick complete`; rollback = vrátit zálohu + restart. Pak záloha SQLite. Dashboard se nerestartuje.

## Otázky
1. Vady v diffu, skriptu nebo testech? Odpovídá implementace tvým rozhodnutím?
2. Bod 4: souhlasíš s dokumentem + JSON řetězcem místo `save_batch`, nebo zálohu do Firebase raději úplně vypnout (lokální JSON + nová záloha mimo server stačí)?
3. Je ekvivalence přes otisk projekce dostatečná místo volání `read_outcomes`?
4. Je plán nasazení v pořádku?

Formát: `VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, vady s cestou a řádkem, odpovědi 2–4, rizika.
