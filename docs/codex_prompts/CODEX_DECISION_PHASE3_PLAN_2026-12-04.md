# Rozhodnutí: plán fáze 3 a protokol testů na serveru (úsporné)

Jsi auditor a rozhodčí, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

Uživatel svěřil rozhodování ve sporných bodech tobě. Linuxové testy (`inotify`, `fanotify` jako root) smějí běžet na produkčním serveru Hetzner, protože lokálně je jen Windows bez WSL a Dockeru.

**Stav:** fáze 1, 1b, 2a a 2b žurnálu rozhodnutí jsou schválené. Je to artefakt hooků, nic není nasazeno.

**Ke čtení** (jen tyto rozsahy):
- `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 701–1177: §B, předregistrace, export, dohled DB, vyhodnocení;
  - 1223–1300 a 1342–1513: §E, testy, nasazení, převzetí.
- `AGENTS.md` řádek 9: aktuální stav.

**Rozhodni:**
1. **Rozdělení a pořadí fáze 3.** Navrhuji tři části:
   - 3a: platformně nezávislá logika. Vyhodnocení B s `Fraction`, offline kontrola štítků, logika exportu a pravidla `INSUFFICIENT_DATA` s injektovatelnými hlídači. Testy na Windows.
   - 3b: linuxové kopírování přes `inotify`, sken `/proc/*/fd`, dohled `fanotify` a systemd jednotky s časovači. Testy na serveru.
   - 3c: E2 měření a E4 kontroly na serveru, jen čtení.

   Potvrď nebo uprav. Urči hranice modulů (počet souborů a názvy) a co z §E1 patří do které části.
2. **Protokol testů na serveru (3b).** Navrhuji:
   - jen `mktemp -d /tmp/pdj_test_XXXX` vlastněný testem;
   - testovací kopie kódu mimo `/opt` a pracovní strom bota;
   - fanotify značky jen na testovací soubory;
   - žádný přístup k `data/` ani `local_learning_storage/`, žádný restart ani změna služeb, `.env` nebo systemd;
   - simulovaný `MainPID` je testovací proces;
   - po testu úklid a kontrola, že `systemctl is-active cryptomaster` a hash runtime DB se nezměnily.

   Doplň nebo zakaž, co je nebezpečné. Zvlášť posuď sken `/proc/*/fd`, který na produkci uvidí skutečné procesy bota, a test „horký žurnál“ přes `find -xdev`.
3. **Otevřené volby v §B a §E**, které návrh nechává implementaci, například formát archivu, umístění exportéru jako modul nebo skript a spouštění evaluátoru. Rozhodni je stručně. Vypiš jen ty, které implementace skutečně potřebuje.

**Formát** (nejvýš ~700 slov):
1. První řádek: `PLAN_DECIDED`.
2. Body 1–3, každý jako číslovaný seznam rozhodnutí.
3. Rizika: nejvýš 3.
