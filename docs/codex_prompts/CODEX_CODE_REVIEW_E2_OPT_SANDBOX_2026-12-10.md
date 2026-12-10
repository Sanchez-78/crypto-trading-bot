# Codex: review opravy izolace E2 (/opt sandbox) – 2026-12-10

Česky, max. ~400 slov. Nic neměň. Navazuje na tvé rozhodnutí `_workspace/2026-12-10_codex_decision_phase3c_e2_run5_fail.md`.

## Čti jen
- `scripts/research/pdj_e2.py` ř. 740–760 (`ISOLATE`).
- `scripts/research/pdj_e2_replay.py` ř. 1–4, 50–100 (`check_mountinfo`, `isolation_ok`, `opt_files`), 470–500 (`main`, režim `import_probe`, `res["opt_sandbox"]`).
- `tests/test_pdj_e2_isolation.py` (celý, ~95 ř.).

## Co bylo uděláno
- `/opt` = bind čerstvého `$D/opt_sandbox` (`mkdir` bez `-p`, selže, pokud existuje), smyčka ro remountu vynechá `$D` a `/opt`; `/run/systemd` dál skrytý tmpfs.
- `check_mountinfo`: právě jeden záznam pro `RUN_DIR` a pro `/opt`, oba `rw`, stejné `major:minor`, kořen `/opt` = kořen `RUN_DIR` + `/opt_sandbox`; jakýkoli jiný `rw` mount → Abort; neparsovatelný řádek → Abort. `isolation_ok` pak vyžaduje prázdný `/opt`.
- `opt_files()` přidá do výsledku každého replay seznam (relativní cesta, velikost, max 200) souborů v sandboxu.
- `import_probe`: jen pro self-test, reálný import `market_stream` + `paper_decision_journal_v1` s kontrolou původu z manifestu. Verdikt E2 ho nepoužívá.

## Ověření
- Lokálně: `tests/test_pdj_e2_isolation.py` + `tests/test_pdj_e2_memory.py` 31 passed (správný bind přijat; cizí rw, rw /proc, jiné zařízení, kořen hostitelského /opt, kořen = run dir, podadresář, tmpfs, ro /opt, chybějící/duplicitní záznam, ro run dir, nesmysl → Abort).
- Server (privátní mktemp, bez cgroup, bot neovlivněn), skript `_workspace/e2_isolation_20261209/selftest_opt_sandbox.sh`: `step code` 285 souborů, `step replay import_probe` rc 0, výsledek `{"market_stream": true, "paper_decision_journal_v1": true, "opt_sandbox": {"count": 1, "files": [["cryptomaster/runtime/learning.db", 16384]]}}`; výpis i `stat` hostitelského `/opt` beze změny; 0 zbylých mountů na hostiteli; tmp smazán.

## Kontext pro běh 6
Mezi běhy nasazuji schválené opravy A–C (restart bota); běh 6 začne nejdřív po ověření posledního nasazení s novou základnou.

## Otázka
Vady (s řádky) ve třech třídách: (1) únik zápisu mimo run dir / hostitelský /opt, (2) falešné přijetí nebo odmítnutí izolace, (3) chyba ovlivňující verdikt E2. Pokud žádná blokující: `E2_RUN6_APPROVED`, jinak `CHANGES_REQUIRED` + seznam.
