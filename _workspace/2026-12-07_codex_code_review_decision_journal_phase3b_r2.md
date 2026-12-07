# Codex code review — decision journal phase 3b (round 2)

- Date: 2026-12-07
- Tokens: 47 526
- Verdict: CHANGES_REQUIRED / PROTOCOL_CHANGES

---

CHANGES_REQUIRED  
PROTOCOL_CHANGES

| bod | stav | poznámka |
|---|---|---|
| 1 | OK | `pdj_dbwatch.py:136–150` ověří každý otevřený inode, označí jej přes držený fd a zveřejní `start` až po úspěchu všech značek. |
| 2 | VADA | Kopírka ověřuje inode převzatý ze `start`. Při změně identity služby ale dohled přisoudí celou již načtenou dávku novému `MainPID`. Událost se shodným číselným PID nemá čas startu procesu. Samotný `mainpid_change` export připouští. Nejednoznačná dávka musí export zablokovat. `pdj_dbwatch.py:159–172`, `pdj_export.py:138–146`. |
| 3 | VADA | Smyčka dopíše buffer a `fsync` nálezů předchází `drained`. Kontrola jména logu ale probíhá jen vůči drženému adresáři. Po přejmenování adresáře může dohled dál zapisovat do starého logu, zatímco exportér čte z provozní cesty. Ověřit i identitu adresáře na této cestě. `pdj_dbwatch.py:55–79`, `pdj_linux_copy.py:282–284`. |
| 4 | VADA | Kontrola držitelů propaguje chyby. U žurnálů ale shoda `st_dev` přijme i jediný podadresář stejného filesystému. Horký žurnál v sourozeneckém adresáři pak chybí v čistém výsledku. Ověřit pokrytí celého požadovaného filesystému. `pdj_dbwatch.py:222–237`. |
| 5 | VADA | Běžná kopie zapisuje do výhradně vytvořeného fd. SQLite záloha znovu otevře `dst` podle jména a může pozměnit podstrčenou DB ještě před `archive_target_swapped`. Svázat zápis i následný úklid s vlastním cílem. `pdj_export.py:275–282,494–501`, `pdj_linux_copy.py:250–255`. |
| 6 | OK | Oba vstupy přidávají adresář svého `realpath`. Self-test vyžaduje úspěšné `-I --help` a výpis `usage`. `pdj_linux_selftest.py:149–153`. |
| 7 | VADA | Kontroly stavu služby i identit namespace jsou přítomné. Nečitelnost závěrečného snímku nastaví `rc=4`, ale následné porovnání s `unreadable` skončí kódem 3. Zachovat exit 4. `pdj_linux_run.sh:33–38`. |
| 8 | VADA | Sada jmen se kontroluje přesně. WAL test však ignoruje návratový kód zapisovatele, který hlásí `ready` před prvním commitem. Samotný `quick_check` nedokládá přenesený obsah. Vyžadovat potvrzený commit, úspěšné ukončení zapisovatele a při úspěšné záloze ověřit známý řádek. `pdj_linux_selftest.py:497–516`. |

**Nové blokující vady**

`check-ready` přijme historický `start` a libovolně starý `drained`, i když dohled mezitím skončil a nový pokus selhal před zápisem `start`. Převzetí podmínit novým `drained` stejné instance z aktuálního bootu po zahájení kontroly. `pdj_dbwatch.py:197–207,293–298`.

**NIT** — Chybu nebo timeout `findmnt` nezachytí větev pro deklarovaný exit 2. `pdj_dbwatch.py:211–215,285–290`.

Testy i serverový self-test v tomto review `NOT_RUN`.