E2_ERROR_RULE_DECIDED

1. **Stop pravidlo.** Od začátku základny sledovat stejný log a stejný proces bota jako během E2. Z podpisu odstranit čas, PID a obchodní symbol. Zachovat komponentu, operaci, strategii, typ výjimky a text příčiny. Při zmrazení p99 uložit počty pro každý podpis a skutečnou délku základny. Mezera ve sledování nebo změna identity základnu zneplatní. Po zmrazení zastavit při prvním novém nebo nerozpoznaném podpisu. Četnostní výjimku povolit pouze pro `[P0_8_PLUS_LIVE] open_paper_position` s přesnou výjimkou `OperationalError('interrupted')`, pokud se daný podpis vyskytl v základně. Pro něj stanovit `r = počet v základně / délka základny v hodinách`. Při každém výskytu spočítat `N` v klouzavém okně posledních 60 minut od zmrazení. Dokud neuplynula hodina, použít celé dosavadní okno. Pro délku okna `t` v hodinách zastavit při `N > 2 × r × t + 3`. Čítač vést průběžně přes hranice fází. Každá chyba uzavření pozice zastavuje ihned.

2. **Běh ze 7. 12. uzavřít jako `E2_FAIL`** s důvodem `new_error_line`. Tehdy schválené pravidlo se splnilo během `capture`. Stav `NOT_RUN` patří fázím `replay` a `stress`. Historie dokládá předchozí výskyt chyby, její příčinu v okamžiku zastavení neurčuje. Nový běh povolit po ověření a schválení upraveného watcheru, s novou základnou a samostatným výsledkem.

3. **Opravu chyby vést samostatně.** Není podmínkou opakování E2. Aktivace žurnálu vyžaduje přijatý výsledek E2 a splnění podmínek fáze 4. Samotný historický výskyt chyby otevření aktivaci neblokuje. Prokázaná nekonzistence evidence pozic ji blokuje do vyřešení.

**Rizika**

- Shluk chyb během krátké základny může zvýšit práh a zakrýt následné zhoršení.
- Příliš široká normalizace může sloučit dvě různé příčiny pod tolerovaný podpis.