CHANGES_REQUIRED

1. **Opravena**
2. **Částečně**
3. **Opravena**
4. **Částečně**

**Blokující vady**

- [scripts/research/pdj_e2.py:464](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:464) — `check()` uvolní zámek mezi načtením poslední značky a kontrolou mezery. Lokální simulace při `p99 = 1 s` načetla značku `101`, čtečka mezitím přijala `103` a kontrola v čase `103,1` přesto vyhlásila `pipeline_gap_over_2x_p99`. Načíst poslední značku, vyhodnotit odstup a uložit důvod zastavení pod jedním zámkem.
- [scripts/research/pdj_e2.py:380](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:380) — První tolerovaná chyba dané signatury nemá předchozí čas pro porovnání. Při `freeze_ts = 100` simulace přijala chybu s `ts = 99` bez zastavení. Vznikne záporná délka okna a chyba se do `N` nezapočte. Inicializovat společný poslední čas hodnotou `freeze_ts` a před výpočtem okna kontrolovat návrat času i mezi různými signaturami.
- [scripts/research/pdj_e2.py:400](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:400) — Řádek aktuálního PID obsahující `tick complete` i `CloseDeliveryUncertain` simulace přijala jako značku. `err_log` zůstal prázdný a dohled pokračoval. Vyhodnotit `is_err` samostatně pod stejným zámkem. Řádek splňující oba vzory zpracovat jako chybu a vyřadit jej ze značek.

**NIT** — `seq` se přiděluje až po odfiltrování běžných řádků. Relativní pořadí značek a chyb se zachovává.