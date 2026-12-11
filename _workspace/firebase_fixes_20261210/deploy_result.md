# Firebase/učení – výsledek nasazení A–C (kontrola 2026-12-11 07:15 UTC)

Nasazení 2026-12-10: A `trade_executor.py` 12:05, B `emergency_health_monitor.py` + `v5_legacy_bridge/metrics_publisher.py` 12:13, C `firebase_learning_persistence.py` 12:14 UTC. Zálohy originálů `/root/backup_firebase_fixes_20261210/{A,B,C}/`. Post hashe 1216afb5…, e55143c4…, a032d22c…, 489ab87c… ověřeny. Bot od 12:14 beze restartu (MainPID 1464589), PAPER (`TRADING_MODE=paper_train`, `PAPER_ONLY_MODE=true`).

Syslog 2026-12-11 00:00–07:14 UTC (rotace o půlnoci), čísla `grep -a -c`:

| Značka | Počet | Hodnocení |
|---|---:|---|
| `tick complete` | 499 | bot běží |
| `[PAPER_EXIT]` | 208 | A: loguje |
| `[TRADES_PAPER_WRITE_FAILED]` | 78 | A: známé selhání `trades_paper.add` (TrendFeatures), nyní čitelně označené; učení P0.8+ to neovlivňuje |
| `LEARNING_STALL` | 0 | B: falešný alarm zmizel (před nasazením 1 434× v syslogu dne) |
| `Traceback` | 0 | – |
| `LEARNING_PERSIST*` / `LEARNING_FIREBASE*` | 0 / 0 | C: žádný zápis ani chyba – starý `PaperAdaptiveLearning` je zmrazený od 2026-12-07 01:24 (mtime `paper_adaptive_learning_state.json`), nový snímek nevzniká; nečinnost je očekávaná |
| `[EMERGENCY_MONITOR] 1 alerts: ['DASHBOARD_ZERO']` | 401 | existovalo už před nasazením (mimo rozsah A–C); monitor jen navrhuje `RESTART_SERVICE`, nic nerestartuje |

Závěr: A a B fungují dle návrhu; C je nasazené a nečinné, protože není co ukládat (ověří se až při případném odmrazení starého learneru). D/E (export výsledků P0.8+) odloženy do fáze 4 žurnálu (`_workspace/2026-12-10_codex_decision_phase3c_e2_run5_fail.md`). Otevřené mimo rozsah: alarm `DASHBOARD_ZERO`.
