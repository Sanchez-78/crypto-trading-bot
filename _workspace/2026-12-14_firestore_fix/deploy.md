# Nasazení opravy Firestore TypeError (2026-12-14)

- Codex `APPROVE_TO_DEPLOY` (`codex_review_r1.md`). Gemini souhlasí (`_workspace/2026-12-14_gemini_decision_verify_24h.md`, bod 3).
- Rezerva kvóty: V5 bridge ~9 000 zápisů/den z vlastního limitu 10 000. Přímé `trades_paper .add()` se do něj nepočítá. Limit Firebase je 20 000/den, oprava přidá ~+180/den.
- Za hodinu nepřišlo okno s 0 otevřenými pozicemi, proto nasazeno s 3 otevřenými (po restartu obnoveny 3).
- Postup: pre `1216afb5…` ověřen, staged `8551ffac…`, `py_compile`, záloha `/root/backup_firestore_fix_20261214/S1/`, `install -m 644`, post ověřen.
- Restart 11:20:21 UTC, MainPID 3763729 → 3787769, NRestarts 0.
- Ověření 11:31 UTC (11 min):
  - Traceback 0, `interrupted` 0, `tick complete` 14
  - `[PAPER_ENTRY]` 2, `[PAPER_EXIT]` 10 řádků
  - `PAPER_TRADE_SAVED` 5, `TRADES_PAPER_WRITE_FAILED` **0** (předtím ~180/den)
  - `STONKFLY_SIGNAL` 4, `STONKFLY_DISABLED` 0, `real_orders=False`
- Zbývá: po 24 h zkontrolovat spotřebu kvóty a nulový počet chyb `TypeError`.

Předtím ve 10:23:59 UTC proběhl řízený restart kvůli obnově Stonkfly (0 otevřených pozic, PID 1953345 → 3763729; první pár 10:25). Drop-in `/etc/systemd/system/cryptomaster-research-eval.service.d/90-cpu-weight.conf` (`CPUWeight=20`) je bez restartu bota. Účinek se ověří při běhu research-eval 14. 12. v 17:47 UTC.
