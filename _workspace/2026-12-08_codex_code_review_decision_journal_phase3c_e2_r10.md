CHANGES_REQUIRED

**Blokující vady**

1. [scripts/research/pdj_e2.py:387](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:387) — Watcher přijímá značku `tick complete` bez ověření PID, u neparsovatelného řádku dokonce dosadí `time.time()`. V lokální simulaci přijal všech 100 rozestupů od PID 99 jako základnu pro `MainPID` 41. Po zmrazení může cizí značka také zakrýt výpadek bota. U každé značky ověřit parsování a příslušnost k aktuální identitě před použitím pro základnu i dohled.

2. [scripts/research/pdj_e2.py:420](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:420) — Mezi kopií značek a nastavením `p99` může `_read` přijmout další značku. Její rozestup pak chybí v základně a zároveň unikne kontrole po zmrazení. Simulace takto propustila mezeru 19 s při `p99 = 1 s`. Zápis značky i kontrolu mezery chránit stejným zámkem jako výběr poslední značky a zmrazení.

3. [scripts/research/pdj_e2.py:427](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:427) — Hranici určuje pouze čas. Simulovaný `CloseDeliveryUncertain` doručený **po poslední značce se stejným časem** skončil v `base_counts` a watcher pokračoval. Značkám i chybám přidělit pořadí při čtení žurnálu. Každou chybu za poslední značkou posoudit ihned, i při shodě času.

4. [scripts/research/pdj_e2.py:376](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:376) — Výpočet `N` ověřuje pouze dolní mez. Při posunu hodin zpět započítá i dříve přijaté výskyty s časem větším než `ts` a může vydat falešný `tolerated_error_rate_exceeded`. Ověřit obě meze `lo <= t <= ts` a při návratu času zneplatnit měření.

**NIT** — žádné.