# Gemini: nezávislý druhý názor – úklid necommitnutého git stromu (2026-12-11)

Odpovídej česky, max. ~900 slov. Nemáš přístup k repu ani k příkazům – rozhoduj jen z přiložených souborů. Kde nelze rozhodnout bez obsahu souboru, napiš `NEJISTE` (to pak ověří jiný agent).

Níže je stejné zadání, jaké dostal Codex (`CODEX_DECISION_DIRTY_TREE_CLEANUP`), a datové přílohy: `git status --porcelain -uall` (kódy: ` M` změněný sledovaný, ` D` smazaný sledovaný, `??` netrackovaný), porovnání lokálních souborů kódu se serverem (`same`/`differs`/`server_missing`), smazané sledované soubory vs server, `.gitignore`.

Výstup ve stejných sekcích jako u Codexu: `NIKDY_NECOMMITOVAT`, `SMAZAT`, `SROVNAT_SE_SERVEREM`, `SMAZANE_SLEDOVANE`, `COMMIT` – s přesnými cestami/globy, bez vymýšlení cest, které v přílohách nejsou.
