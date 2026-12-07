CHANGES_REQUIRED

**Stav vad 1–6**

1. Částečně
2. Opraveno
3. Částečně
4. Opraveno
5. Částečně
6. Opraveno

**Blokující vady**

- `scripts/research/pdj_e2.py:121–129,148–157` — Soubor obsahující JSON `null` má stejný účinek jako chybějící záznam. Janitor přeskočí kontrolu cgroup i obnovu `io`, smaže záznam a může skončit s rc 0. Obdobně při platné cestě a chybějícím `io_before` přeskočí obnovu řadiče. Před prvním zásahem odlišit chybějící soubor od neplatného obsahu a ověřit typ záznamu i povinných polí. Neplatný záznam ponechat a vrátit rc 4. Chybu čtení při ověřování řadiče na řádku 153 převést na rc 6.
- `scripts/research/pdj_e2.py:814–829` — Při ukončení orchestrátoru signálem `SIGKILL` mezi `mkdtemp` a spuštěním janitoru zůstane `/tmp/pdj_e2_*` na hostiteli. Při běžné výjimce může adresář rovněž zůstat, protože `rmtree` potlačuje chyby. Přesunout vytvoření adresáře do janitoru a předat cestu orchestrátoru až po inicializaci. Při selhání úklidu uvést v reportu přesnou cestu.
- `scripts/research/pdj_e2_replay.py:311–315` — Pro sudý počet sekund se použije vyšší prostřední hodnota. Ověřený příklad s 30 sekundami po 500 ticích a 30 po 1 300 dává celkem 54 000 ticků. Medián je 900 a minimum 500 splňuje práh 450. Kód vypočte 1 300 a vrátí `rate_ok=False`. Použít `statistics.median(per_s)`.
- `scripts/research/pdj_e2_replay.py:256–268,322` — Tick dokončený po konci okna se započítá do `sent`, ale jeho sekundový čítač se zahodí. Při 39 999 ticích v okně tak poslední opožděný tick může splnit `input_ok`. Pro sekundové čítače i celkový počet použít stejný okamžik měření a práh 40 000 vyhodnotit ze `sum(per_s)` uvnitř okna.

**NIT** — žádné.