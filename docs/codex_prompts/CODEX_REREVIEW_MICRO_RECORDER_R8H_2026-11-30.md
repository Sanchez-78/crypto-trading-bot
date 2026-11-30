# Re-review sběrače rev. 8, kolo H (Codex, 2026-11-30)

Jen audit, bez SSH, nasazení a zápisu souborů. Report vrať česky jako poslední zprávu. Claude ho uloží do
`_workspace/2026-11-30_codex_rereview_micro_recorder_r8h.md`. První řádek: **APPROVE_TO_DEPLOY** nebo
**CHANGES_REQUIRED**.

Tvůj předchozí report: `_workspace/2026-11-30_codex_rereview_micro_recorder_r8g.md`. Změna (jen test) je v
`_workspace/2026-11-26_micro_recorder_design.md`, sekce „Rev. 8 po re-review R8g“ (na konci). Úplný výpis
serverového běhu je v `_workspace/2026-11-30_micro_recorder_r8_mutation_run.txt`: hashe, testy a všech 31
mutací s testem, který je zachytil.

Skripty se proti R8f/R8g nemění: deploy `be42361975849695ee4db13a42f2044650992027c6388c34b4cb4fadfd72a38f`,
fallback rev. 6 `ed10bcad20556135b5e99fc7c7747445811d9d1948b974a2cdb435c31f6728d9`, fallback rev. 5
`c31a1e9b59d2da774a7d5f252010c40ff3852e12712e8f165c5917ded4192174`, sběrač
`2c899fec29461f50285ac041e29b57d10293456e0a83f04333e9f8c9a96923ea`. Testy
`tests/test_deploy_micro_recorder_script.py` `2b64dc9f3a5d92ecd02597b1a0fd85e8abc33fd961d566ac425d93a198cc761d`. Změny jsou v commitu HEAD (`git show HEAD`).

**Ověř:**
1. Případ `identity_unreadable_after_wait`: selhání vázané na fázi mezi `sleep` a `du`, zachytí odstranění
   kontroly po čekání?
2. Výpis mutací 31/31 s testy, které je zachytily.
3. Je rev. 8 s postupem z předchozích sekcí (R8b–R8g) připravená k nasazení?
