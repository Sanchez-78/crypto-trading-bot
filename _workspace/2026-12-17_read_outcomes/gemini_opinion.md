**Souhlasím** s navrženým patchem i s jeho nasazením jako samostatného kroku až po uzavření 24h vyhodnocení pilotu LINK.

Důvody:
1. **Čistá kauzalita:** Oddělení po 17. 12. ~13:47 UTC nesmíchá vliv LINK s úpravou `read_outcomes` a zachová srovnatelnou sadu symbolů pro 24h KEEP vyhodnocení.
2. **Přiměřenost opravy:** Měření na kopii DB podporuje vliv časté kontroly (`1000` vs. `100_000` kroků). Posun na `1,0 s` a `100_000` kroků je bezpečnější než retry nebo delší `timeout`. Přesná produkční příčina 42 výjimek je zatím `NEJISTE`, což vyřeší logování `sqlite=` a `detail=`. (`sqlite_errorname` vyžaduje Python 3.11+, verze na serveru je z příloh `NEJISTE`, fallback `'UNKNOWN'` však pád nezpůsobí.)
3. **Podmínky:** Nasadit až po splnění navržených testů (`NOT_RUN`) a ověření správných EOL v `signal_router.py`. Kritéria KEEP pro p99 rozestupu ticků a Stonkfly spolehlivě hlídají případný přesah limitu `1,0 s`.

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-17 · Gemini · Souhlas s opravou `read_outcomes` (1,0 s / 100 000 kroků + SQLite diagnostika) a samostatným nasazením až po 24h vyhodnocení LINK, po doplnění testů.