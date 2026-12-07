CHANGES_REQUIRED

**Stav nálezů 1–7**

1. Částečně
2. Částečně
3. Opraveno
4. Částečně
5. Opraveno
6. Částečně
7. Částečně

**Blokující vady**

1. `pdj_e2.py:137–150,164–171` — Janitor po chybě při odstranění cgroup nebo obnově `io` přesto smaže `intent.json`. Pokud orchestrátor zemřel, změna na hostiteli může zůstat bez záznamu potřebného k nápravě. Pád před `os.replace` navíc může zanechat `intent.json.tmp`. Janitor musí ověřit výsledek úklidu, při selhání zachovat záznam a při úspěchu odstranit i vlastní dočasný soubor.
2. `pdj_e2.py:124–145` — Shoda `cg == expected_cg` chrání jen zásah do cgroup. Při neshodě cest a `io_before == False` janitor přesto zapíše `-io` do kořene hostitele. Ověřit shodu před každým zásahem podle záznamu a při neshodě záznam zachovat.
3. `pdj_e2.py:808–818` — Soukromý adresář vzniká před vstupem do `try`. Pokud selže konstrukce `Orchestrator` nebo spuštění janitoru, adresář zůstane v `/tmp`. Zahrnout inicializaci do úklidu od vytvoření prvního prostředku.
4. `pdj_e2_replay.py:231–240,309–312` — `max_late` se měří jen ve větvi bez čekání. Pokud se proces probudí o více než sekundu později a další kotace má dostatečný odstup, `rate_ok` může projít. Změřit zpoždění každého ticku těsně před `_dispatch`, po čekání i kontrole heartbeat.
5. `pdj_e2_replay.py:305–315` — U zahlcení je `input_ok` vždy pravda a `rate_ok` kontroluje pouze délku běhu. Krátká špička s dropem a následná prodleva tak mohou splnit verdikt bez průběžného zatížení. Ověřit počet a časové rozložení syntetických ticků podle zátěžového scénáře.
6. `pdj_e2.py:606–614` — `json.dumps(doc)` může výrazně zmenšit kopii ještě před exportem. U odsazeného objektu s 1 000 položkami klesla velikost z 64 917 na 22 924 bajtů. Pro atomický přepis použít původní bajty, případně změnit značku při zachování původního formátování a ověřit velikost vůči vstupu.

**NIT** — žádné.