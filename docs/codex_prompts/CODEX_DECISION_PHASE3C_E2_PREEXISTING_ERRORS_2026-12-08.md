# Rozhodnutí: E2 zastavila už existující chyba bota (úsporné)

Jsi rozhodčí. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Výsledek běhu:** `_workspace/2026-12-07_pdj_e2_result.json` (spuštěno 2026-12-07 13:21 UTC).
- Výsledek: `E2_FAIL`, důvod `new_error_line`. Stop pravidlo v `pdj_e2.py` (`ERROR_RE`, `Watcher._read`) zachytilo řádek bota `[P0_8_PLUS_LIVE] open_paper_position failed for BTCUSDT/trend_cost_aware: OperationalError('interrupted')` v 15:24:27 UTC. Stalo se to během `capture`, tedy před `replay` a `stress`.
- Základna: 100 intervalů, p99 62,6 s, identita beze změny.
- `peak`: pokrytí 30 dní, špička 35 close/3600 s.
- Úklid ověřen: cgroup odstraněna, řadiče `cpu memory pids`, řídicí adresář smazán. Bot běží beze změny (stejný `MainPID`).

**Fakta jen čtením ze `/var/log/syslog*`:** stejný chybový řádek (`OperationalError('interrupted')` v `open_paper_position`, různé symboly) se objevuje i bez testu.
- Počty za den:
  - 4.–7. 12.: 96, 88, 40 a 45;
  - 8. 12. do 06:34: 28, z toho 8 mezi 05:18 a 06:33, dlouho po skončení testu.
- 7. 12. po hodinách UTC:
  - 12h: 5;
  - **13h: 7 a 14h: 2, kdy se teprve sbírala základna a neběžela žádná zátěž ani kopie**;
  - 15h: 4, 16h: 4, 18h: 7.
- Watcher počítá chyby až po zmrazení p99, takže výskyty během základny nikde nezaznamenal.

**Rozhodni:**
1. Jak má stop pravidlo „nová chyba pipeline/close“ zacházet s druhy chyb, které se vyskytují už v základně? Návrh: během základny zaznamenat normalizované podpisy chyb (bez času, PID a symbolu) a jejich četnost. Stop pak nastane:
   - (a) u podpisu, který se v základně nevyskytl;
   - (b) u známého podpisu, jen když jeho četnost během E2 výrazně překročí základnu, například víc než 2× četnost základny plus 3 výskyty za hodinu.

   Případně urči jiné pravidlo.
2. Může se aktuální výsledek uzavřít jako `NOT_RUN` (stop vyvolala chyba, která už existovala před zátěží) a spustit nový běh s opraveným pravidlem? Nebo jde o `E2_FAIL`?
3. Má být chyba bota `OperationalError('interrupted')` v `open_paper_position` (zhruba 40–96× denně) předpokladem, který je nutné vyřešit ještě před E2 nebo aktivací žurnálu? Ta oprava je samostatný úkol mimo žurnál.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E2_ERROR_RULE_DECIDED`.
2. Body 1–3 s přesnými pravidly.
3. Rizika: nejvýš 2.
