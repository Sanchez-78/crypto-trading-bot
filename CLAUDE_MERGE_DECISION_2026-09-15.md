# Merge decision – WR50 branch

## Ověření

- Aktuální workspace: `main`.
- `main` je dirty a obsahuje rozpracované změny produkčních souborů,
  runtime SQLite/outbox a untracked auditní artefakty.
- Commit `38fed8b` s `tools/release_gate.py` je přítomen na `origin/main`.
- Větev `wr50/canonical-single-path-phase2` obsahuje vlastní WR50 historii,
  ale její artefakty a Q1–Q5 závěry nejsou v tomto dirty workspace samostatně
  ověřené.

## Rozhodnutí

Merge do `main` nebyl proveden. Merge-only gate nelze bezpečně splnit bez
reconciliace ownershipu dirty změn a nezávislého review canonical admission,
VOID metrik, sink isolation a branch dependency.

Deploy/restart/REAL trading zůstávají zakázány. Nejbližší bezpečný krok je
izolovaný review WR50 branche a teprve potom čistý merge worktree s možností
rollbacku; žádná změna se nemá aplikovat do sdíleného dirty stromu.
