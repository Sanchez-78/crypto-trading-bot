VERDIKT: CHANGES_REQUIRED

**1. Vady a bezpečnost háčku**

- **P2 — konflikt posune watermark bez zálohy aktuálního řádku.** Po `INSERT OR REPLACE` se změněným `pnl_pct` zůstane ve Firestore původní verze. Exportér zapíše varování a posune watermark přes opravu. Obnova pak vrátí jiné vstupy pro učení. Před posunem trvale uložit opravenou verzi včetně pořadí revize, případně export na konfliktu zastavit. Při výsledku `same` také přepočítat otisk z načtených polí. Dnes stačí shoda uložené hodnoty `digest`, i když se obsah dokumentu změnil. `p08_learning_firebase.py:190–194, 234–240`.
- **P3 — základna pohltí celý první interval.** Příznak `baseline` vypíná až `take_snapshot()`. Pokud první evaluace přečte `A` a druhá před snímkem `A, B`, první snímek vykáže nulu a `B` už zůstane mezi viděnými ID. Oddělit dokončení prvního čtení od odběru snímku. Přidat test se dvěma evaluacemi před prvním snímkem. `p08_learning_firebase.py:81–89, 99–106`, `test_p08_learning_firebase.py:60–69`.
- **P3 — neúspěšná publikace zahodí interval.** Čítače se vynulují před zápisem do Firestore. Po vyčerpání kvóty nebo chybě sítě se původní snímek znovu neodešle. Pod zámkem oddělit uzavřený interval od nových událostí a potvrdit jej po úspěšném zápisu. Pro ověření 96 snímků zajistit jejich průběžný sběr. Dokument `current` uchovává jen poslední a perioda je 900 s plus doba cyklu. `p08_learning_firebase.py:99–106, 245–248, 261–281`.
- **Worker se po chybě inicializace neobnoví.** `_db_path()` a konstrukce `Exporter` běží před chráněnou smyčkou. Například stavový JSON `[]` vyvolá v `_load()` `AttributeError`. Vlákno skončí a další evaluace kvůli nastavenému `_thread` nové nespustí. Ošetřit inicializaci i kontrolu životnosti. `p08_learning_firebase.py:203–210, 275–294`.
- **Denní kvóta exportu nepočítá některé pokusy.** Po `AlreadyExists` se projektový zápis zaúčtuje ještě před `get()`. Pokud čtení selže, `exported_today` se nezvýší a další cyklus tentýž zápis zopakuje. Pro tvrdý strop 3 000 účtovat pokus před odesláním. `p08_learning_firebase.py:183–193, 223–240`.

Háček předává konečné rozhodnutí včetně zásahu rozpočtu a zachytí výjimku. Firestore I/O probíhá mimo zámek (`paper_source_learning.diff:12–23`, `p08_learning_firebase.py:99–106, 261–266`). Z předloženého auditu P1 souhlasím s ponecháním čteček a `trades_paper` beze změny.

**2. Počáteční watermark**

`MIN(id) − 1` pokrývá vybrané řádky každého zdroje i při nesouladu pořadí `id` a `exit_ts`. Shoda s živým oknem je ale **NOT_VERIFIED**. Inicializační SQL vybírá posledních 500 řádků bez `as_of_ms`, zatímco háček předává čas signálu. Pokud novější řádky vytlačí starší způsobilý řádek pod watermark, obnova jej vynechá. Ověřit shodu ID a `training_hash` pro stejný zdroj a čas, včetně hraničních řádků. `p08_learning_firebase.py:123–136`, `paper_source_learning.diff:4–6`.

**3. Aktivace**

S aktivací přes systemd drop-in a samostatný restart po opravách a ověření vypnutého nasazení souhlasím. Vlastní běh testů: `NOT_RUN`.