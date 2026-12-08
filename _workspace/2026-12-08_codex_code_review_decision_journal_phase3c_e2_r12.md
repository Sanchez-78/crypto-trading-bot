E2_RUN_APPROVED

1. Opraveno
2. Opraveno
3. Opraveno

`check()` drží zámek od načtení poslední značky až po případný zápis `pipeline_gap_over_2x_p99`.

Při zmrazení se `last_err_ts` nastaví na čas poslední značky základny. V simulaci vyvolala `error_time_went_back` jak první tolerovaná chyba s časem 99 po zmrazení v čase 100, tak chyba jiné tolerované signatury s časem 101 po chybě v čase 102.

Řádek obsahující `tick complete` i `CloseDeliveryUncertain` vyvolal `new_error_line`. Přibyla jedna chyba a počet značek zůstal na jedné.

**Nové blokující vady:** žádné v posuzovaném rozsahu.  
**NIT:** žádné.