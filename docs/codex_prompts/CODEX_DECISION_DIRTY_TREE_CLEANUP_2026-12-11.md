# Codex: revize necommitnutého stromu – co commitnout, co smazat (2026-12-11)

Česky, max. ~900 slov. Nic neměň (read-only; smíš spouštět `git status/diff/log/ls-files/check-ignore`, `ls`, `du`, read-only Python). Šetříme kredity Claude: rozhodni ty, Claude provede přesně podle tvého seznamu.

## Zadání uživatele
„Udělej revizi necommitnutých věcí, pokud jsou nepotřebné zruš/vymaž a hned jak bude možné commit všeho.“ (Ruší dřívější pravidlo „dirty strom nesahat“.) Repo `C:\Projects\CryptoMaster_srv`, větev `main`, remote GitHub (push). Server spouští kód z `/opt/cryptomaster` (nasazuje se ručně, ne z gitu).

## Podklady
- `_workspace/2026-12-11_git_status.txt` – `git status --porcelain -uall` (95 M, 93 D, 3 797 ??). Největší skupiny ??: `_workspace/*-before*`, `_workspace/decision-rollback-*` (17 adresářů), `audit_pytest/` (vendorovaný pytest/pygments…), `src/services`, `src/v5_bot`, `src/clean_core`, `tests/clean_core`, `tests/v5_bot`, `docs/remediation`.
- `_workspace/2026-12-11_local_vs_server.tsv` – 162 lokálních M/?? souborů kódu (src/bot2/scripts/tests) vs `/opt/cryptomaster`: 140 stejné, 10 liší, 8 na serveru chybí.
  - Liší se: `src/core/runtime_mode.py`, `src/services/LOGIC.md`, `dashboard_read_model.py`, `dashboard_web.py`, `paper_trade_executor.py`, `trade_executor.py`, `v5_legacy_bridge/metrics_publisher.py`, 3 testy. U `trade_executor.py` a `metrics_publisher.py` je na serveru nasazená verze z `_workspace/firebase_fixes_20261210/artifact/` (2026-12-10).
- `_workspace/2026-12-11_deleted_vs_server.txt` – 93 smazaných sledovaných souborů: 92 na serveru neexistuje, 1 ano.
- `.gitignore` (25 ř.). Citlivé: `.claude/settings.local.json` (M), `.env*`, SQLite runtime DB (`runtime/*.sqlite`, `src/runtime/*.sqlite` – sledované binárky, M/D).

## Rozhodni (výstup musí být strojově proveditelný)
1. `NIKDY_NECOMMITOVAT`: cesty/vzory (tajemství, runtime DB, lokální nastavení) + co přidat do `.gitignore` (přesné řádky). U sledovaných runtime DB: `git rm --cached` ano/ne.
2. `SMAZAT`: přesné cesty/globy nepotřebných netrackovaných souborů/adresářů (např. vendorovaný `audit_pytest/`, staré `*-before` snapshoty, `decision-rollback-*`) s krátkým důvodem; nic, co je jediná kopie důležitého (ověř např. že snapshot je jen kopie existujícího kódu/historie v gitu nebo zálohy na serveru).
3. `SROVNAT_SE_SERVEREM`: pro 10 lišících se souborů – vzít serverovou verzi (Claude stáhne bajty), ponechat lokální, nebo jinak; zohledni EOL (server CRLF/mixed).
4. `SMAZANE_SLEDOVANE`: 93 D – potvrdit smazání (`git rm`) nebo obnovit (`git restore`).
5. `COMMIT`: pořadí a rozdělení do commitů (zprávy), co přesně `git add`. Žádné velké binárky/dočasné DB. Uveď kontroly před push (velikost, tajemství: grep vzorů klíčů).
