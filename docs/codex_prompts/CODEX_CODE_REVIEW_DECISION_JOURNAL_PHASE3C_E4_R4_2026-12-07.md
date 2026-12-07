# Code review fáze 3c, E4 kolo 4 + změna dohledu podle pravidla (b) (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 3: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4_r3.md`;
- změny: `git diff 5afc074 dad0585 -- scripts/research/pdj_e4.py scripts/research/pdj_dbwatch.py scripts/research/pdj_export.py tests/pdj_linux_selftest.py tests/pdj_linux_run.sh`;
- výsledky ze serveru:
  - E4: `_workspace/2026-12-07_pdj_e4_result_r7.json` (`E4_PASS` 14/14);
  - self-test 3b: `_workspace/2026-12-07_pdj_phase3b_server_selftest_r2.txt` (26/26, hostitel beze změny).

**Mapování vad kola 3:**
- **E4.4b.** Jediná fronta `fanotify` v režimu `FAN_REPORT_DFID_NAME` nad oběma adresáři DB (`CREATE|DELETE|MODIFY|EVENT_ON_CHILD`). Adresář se pozná podle file handle (`name_to_handle_at`), soubor podle jména.
  - Pokus ukázal, že jádro slučuje dosud nepřečtené události téhož jména od téhož PID do jedné události na pozici první z nich. Commit tak dorazí jako žurnál `0x302` (`CREATE|MODIFY|DELETE`) a pak DB `0x2` (vzorek v self-testu). Pořadí vytvoř → zápis → smaž uvnitř cyklu proto `fanotify` principiálně nedoloží.
  - Za doklad režimu DELETE beru událost žurnálu od `MainPID` s bitem `DELETE` a k ní `FAN_MODIFY` DB od `MainPID` v téže dávce nebo během otevřeného žurnálu. PERSIST žurnál nemaže, TRUNCATE ho jen zkrátí, WAL vytváří `-wal`.
  - Smazání bez zápisu je nejednoznačné (`NOT_VERIFIED`). Smazání bez vytvoření nebo žurnál, který na konci zůstal, znamená `FAIL`. Cizí `FAN_MODIFY` znamená `FAIL`.
  - Výsledek: `cache` 37/37 potvrzených, `closes` 56/56, 0 nejednoznačných, 0 mimo pořadí, žádný žurnál od jiného PID. Zapisuje jen `MainPID` (109 událostí `MODIFY`), `maps` mají 2 672 vzorků bez mapování.
- **E4.4a.**
  - `Resolver` bere všechna přiřazení na úrovni modulu, i v blocích `if`/`for`/`try`, a proměnnou cyklu váže na prvky seznamu. Umí `IfExp`. Lokální proměnné funkcí váže tranzitivně jako množiny.
  - Neurčený adresář (`<dir>/`) znamená `NOT_VERIFIED` bez hledání podle jména.
  - Na serveru jsou všichni kandidáti konkrétní cesty. U `learning_database.sqlite` je to všech pět možností z `NETWORK_PATHS` a fallbacků. Žádný není DB, odkaz ani nemá inode DB.
- **E4.2.** Volání plánovače musí ležet v `if` a `run_live_tick(...)` v `while`, nikdy obráceně. Plánovač nesmí přepsat `run_tick` (klíčové slovo, `**kwargs`, `*args`).
- **Pravidlo (b) v dohledu 3b:**
  - cizí `mask & FAN_MODIFY` (i sloučené `0xa`) → `foreign_db_write`;
  - samotné `0x8` → `foreign_rw_close`, neblokující, a `takeover_ready` ho ignoruje;
  - export zná typ `foreign_rw_close` (`KNOWN_FINDINGS`, není v `HOT_KINDS`);
  - nový případ self-testu: cizí otevření pro zápis bez zápisu → `foreign_rw_close` a export ho přijme; skutečný cizí commit dál blokuje.

**Rozhodni:**
1. Přijímáš E4 pro aktuální stav serveru, aby mohla začít E2?
2. Přijímáš změnu dohledu (pravidlo b) včetně self-testu?

**Formát** (nejvýš ~400 slov):
1. První řádek: `E4_ACCEPTED` nebo `E4_REJECTED`. Druhý řádek: `RULE_B_APPROVED` nebo `RULE_B_CHANGES`.
2. Blokující vady: soubor:řádek a oprava.
3. `NIT`: nejvýš 2.
