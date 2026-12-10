1. **ROZHODNUTÍ:** Ponechat učení P0.8+ lokální. `paper_source_learning` i `paper_learning_budget` čtou kanonické výsledky z lokální SQLite. Firebase slouží k telemetrii, archivaci obchodů a záloze starého učení. Pro případ ztráty disku doporučuji konzistentní zálohu SQLite a příslušné epochy mimo server, s ověřenou obnovou a shodou výsledků `read_outcomes`.

2. **ROZHODNUTÍ:** Zvolit **(b)** a pro `p0_8_plus_evidence_collection` přeskočit pouze zápis do `trades_paper`. Lokální uložení předchází chybě `TrendFeatures`, obchody archivuje také `v5_trades` a sanitizace by přidala asi 300 duplicitních zápisů denně. Před nasazením ověřit externí odběratele kolekce, zachovat `[PAPER_EXIT]` i při přeskočení zápisu a chybu zbývajících zápisů pojmenovat `[TRADES_PAPER_WRITE_FAILED]`.

3. **ROZHODNUTÍ:** Minimální oprava je vyhodnocovat `LEARNING_STALL` starého toku jen tehdy, když přijal způsobilé zavření a očekává aktualizaci. Od tohoto zavření měřit prodlevu, aby při startu nevznikal alarm počítaný od unixové epochy. `learning_updates` a `closed_today` označit jako metriky starého toku. Pro P0.8+ by průkazným markerem bylo až úspěšné načtení nového kanonického výsledku v `read_outcomes` s dosud nezapočteným `trade_id`.

4. **ROZHODNUTÍ:** Opravit po E2, před obnovením zápisů starého učení. Lokální kód drží `threading.Lock` během `save_batch` a při výjimce se pokusí tentýž zámek získat podruhé, což může zablokovat i další ukládání. Držet jen nejnovější čekající snímek, síťový zápis provést mimo zámek a při chybě vrátit snímek k opakování pouze tehdy, pokud mezitím nepřišel novější.

5. **ROZHODNUTÍ:** Zmrazení `PaperAdaptiveLearning` při absenci způsobilých zdrojů odpovídá N4/F5. Rozšíření `ELIGIBLE_PAPER_SOURCES` by smíchalo strategie v segmentaci `symbol:regime:side`. Ověřit na dosažitelné cestě vstupu P0.8+, zda čte staré `segment_weights`, cooldowny či karantény, podle čeho expirují a zda je po restartu znovu uplatní druhý JSON bez kontroly stáří. Dopad na dnešní vstupy z podkladů doložen není.

6. **ROZHODNUTÍ:** Souhlasím s provedením až po doloženém skončení E2 běhu 5 a ověření jeho úklidu. Každou opravu připravit jako samostatný commit s cíleným regresním testem a review. Nasazení schválit a provést samostatně.

**Úkoly a rizika podle priority**

- **P0** — Podklady nedokládají incident vyžadující zásah během E2.
- **P1** — Prověřit vliv zamrzlých vah na vstupy a opravit falešný alarm. Rizikem je trvající omezení vstupů a přehlédnutí skutečného výpadku mezi opakovanými hlášeními.
- **P2** — Ověřit obnovu po ztrátě disku, odběratele `trades_paper` a zachování `[PAPER_EXIT]` při vypnutí duplicity. Před návratem starého toku opravit frontu a otestovat výjimku při souběžném uložení novějšího stavu.