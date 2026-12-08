E2_RUN2_DECIDED

**A.** Běh 2 uzavřít jako `E2_FAIL` s důvodem `new_error_line`: zastavil ho slepený řádek s již známou chybou bota `interrupted`. I samostatně zapsaná čtvrtá chyba téhož podpisu by překročila limit (4 > 3,6) a vyvolala `tolerated_error_rate_exceeded`; vliv zátěže E2 na četnost chyb nelze z běhu určit.

**B.** Vyčkat na 24 hodin provozu po nasazení opravy bez výskytu `interrupted`. Tím se ověří účinek opravy ještě před další zátěží E2.

**C.** Zachovat kontrolu celé zprávy. Extrakce od poslední značky `[P0_8_PLUS_LIVE]` by mohla skrýt další chybu v předchozí části řádku, takže zastavení při nerozpoznaném podpisu je správné.

**D.** Pravidlo tolerance ponechat. Při nulovém počtu výskytů daného podpisu v nové základně zastaví `Watcher._judge_error` běh hned při jeho prvním výskytu po zmrazení s důvodem `new_error_line`.

**Změny kódu:** žádné.

**Podmínka pro start běhu 3:** na opraveném botu (`MainPID 191470`) doložit 24 hodin bez `interrupted`, tedy nejdříve 9. 12. 2026 v 09:54 UTC. Před zahájením capture musí nová živá základna stejného procesu obsahovat alespoň 100 intervalů `tick complete` a žádný výskyt `interrupted`.