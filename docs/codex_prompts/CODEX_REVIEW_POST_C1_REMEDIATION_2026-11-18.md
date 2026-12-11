# Codex: nezávislé review po-C1 nápravy (2026-11-18)

**Role:** nezávislý reviewer (implementace: Claude). Jen ověřuj a raď.
**Report:** `_workspace/2026-11-18_codex_review_post_c1_remediation.md` (česky), důkazy do
`_workspace/post_c1_remediation_review_20261118/`. Nic jiného neměň.
**Zakázáno:** commit, push, deploy, restart, mazání, replay outboxu, změna práv. SSH jen ke čtení.
Skutečné C1 výsledky nepřepočítávej.

## Předmět (necommitnuto, pracovní strom)

Report `_workspace/2026-11-18_claude_post_c1_remediation.md` a přesný diff proti produkci
`_workspace/post_c1_remediation_20261118/remediation.diff` (serverové kopie a SHA ve
`server_copies/`):
- `src/services/readiness_monitor.py` a `src/services/dashboard_web.py`: readiness bez importu
  `paper_trade_executor`, PAPER-only odpověď a žádné vlákno při importu;
- `src/services/v5_legacy_bridge/outbox.py` (`backlog_stats`) a `outbox_flush_worker.py`
  (log `[V5_BRIDGE_OUTBOX_TERMINAL]`, `get_status`);
- nový nezapojený `src/services/v5_legacy_bridge/outbox_reconcile.py` (`ENABLED=False`);
- testy `tests/test_readiness_paper_only.py`, `tests/test_outbox_terminal_backlog.py` a
  `tests/test_outbox_reconcile_plan.py`.

## Ověř

1. Příčinu readiness chyby (importní hrana → `load_dotenv` → `InaccessiblePaths`) a tvrzení, že
   readiness v procesu dashboardu byla mrtvá (jiný proces než bot). Je nová odpověď kompatibilní
   pro všechny klienty včetně aplikace (`CryptoMaster_app/src/services/dashboardApi.js`)?
   Nevzniká falešné `ready=true`? Má import `dashboard_web` stále nějaký vedlejší efekt?
2. `backlog_stats()`: správnost agregace, žádná ID ani payloady, zachovaný význam
   `pending_count()` pro všechny klienty a žádný nový zápis do Firebase (log jen při změně).
3. Plánovač rekonciliace: obstojí pravidla vůči `firebase_writer.flush_outbox` (`set()` bez merge
   pro open i close do `v5_trades/{id}`)? Chybí nějaký případ, např. learning před close, nebo
   close s jiným stavovým polem? Je klasifikace chyb správná proti skutečným chybovým textům
   (`t3_outbox_forensics.txt`)?
4. Testy: zachytí návrat původních vad? Je izolace fixture v `test_readiness_paper_only.py`
   (obnova atributů balíčku) dostatečná?
5. Navržené pořadí nasazení a rollback (dashboard zvlášť, outbox přes rozšířený allowlist).

Testy jen uvedené tři soubory plus `tests/test_dashboard_contract_fixes.py`,
`tests/test_sec_01_dashboard_boundary.py`, `tests/test_v5_legacy_bridge_outbox.py` a
`tests/test_phase4d_outbox_flush_worker.py`. Mutace jen v izolované kopii. SHA chráněných runtime
souborů před a po.

## Výstup

APPROVE / CHANGES_REQUIRED zvlášť pro (a) dashboard readiness, (b) viditelnost outboxu a
(c) plánovač rekonciliace, s nálezy, `soubor:řádek`, reprodukcemi a odlišením ověřeného od
předpokládaného.
