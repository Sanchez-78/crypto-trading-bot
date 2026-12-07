CHANGES_REQUIRED

**Stav vad 1–4**

1. Částečně
2. Částečně
3. Opraveno
4. Částečně

**Blokující vady**

- `scripts/research/pdj_e2.py:134–143` — Soubor obsahující JSON `null` dostane stejnou hodnotu `None` jako chybějící soubor. Janitor přeskočí obnovu cgroup a `io`, smaže záznam a může skončit s rc 0. Validovat každý úspěšně načtený obsah ve větvi `else` příkazu `try`. Pro `null` vrátit rc 4 před úklidem.
- `scripts/research/pdj_e2.py:124–127` — Po selhání `stdout.flush()` může Python při `sys.exit()` znovu zkusit vyprázdnit tentýž buffer a přepsat rc 3 či 7 na 120. Po pokusu o úklid ukončit janitor přes `os._exit(rc)`.
- `scripts/research/pdj_e2.py:127,163,174,858,959–960` — `not os.path.exists(...)` může potvrdit odstranění i při chybě přístupu. U cgroup tak janitor může smazat záznam potřebný k obnově. Ověřit nepřítomnost přes `os.lstat()` a uznat ji pouze při `FileNotFoundError`. Při jiné chybě vrátit při startovním úklidu rc 7, při obnově zachovat záznam a v reportu označit odstranění za nepotvrzené.

**NIT** — žádné.