# Re-review sběrače rev. 8, kolo G (Codex, 2026-11-30)

Jen audit, bez SSH, nasazení a zápisu souborů. Report vrať česky jako poslední zprávu. Claude ho uloží do
`_workspace/2026-11-30_codex_rereview_micro_recorder_r8g.md`. První řádek: **APPROVE_TO_DEPLOY** nebo
**CHANGES_REQUIRED**.

Tvůj předchozí report: `_workspace/2026-11-30_codex_rereview_micro_recorder_r8f.md`. Změny (jen testy) a výsledky
mutací jsou v `_workspace/2026-11-26_micro_recorder_design.md`, sekce „Rev. 8 po re-review R8f“ (na konci).
Skripty jsou beze změny proti R8f: deploy `be42361975849695ee4db13a42f2044650992027c6388c34b4cb4fadfd72a38f`,
fallback rev. 6 `ed10bcad20556135b5e99fc7c7747445811d9d1948b974a2cdb435c31f6728d9`, fallback rev. 5
`c31a1e9b59d2da774a7d5f252010c40ff3852e12712e8f165c5917ded4192174`, sběrač
`2c899fec29461f50285ac041e29b57d10293456e0a83f04333e9f8c9a96923ea`. Testy:
`tests/test_deploy_micro_recorder_script.py` `4a4514c5dec7a524d05e31e7c9cf02f2c16e60c63e4656b1d764d88b68c38015`.
Změny jsou v commitu HEAD (`git show HEAD`).

**Ověř:**
1. Případy `restart_during_du` a `stopped_during_du` (stub `du` mění identitu): zachytí odstranění i přesun
   závěrečné kontroly?
2. Mutační běh jen s testy chování, s vypsaným testem, který mutaci zachytil. 30/31, přežila
   `verify_no_recheck_after_wait` jako ekvivalentní (identita je po změně nevratná). Souhlasíš?
3. Je rev. 8 s postupem z předchozích sekcí (R8b–R8f) připravená k nasazení?
