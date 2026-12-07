CHANGES_REQUIRED

**Stav vad 1–4**

1. Částečně
2. Částečně
3. Opraveno
4. Opraveno

**Blokující vady**

- `scripts/research/pdj_e2.py:128–137` — `lexists()` vrací `False` i při některých chybách `lstat()`. Janitor pak může přeskočit obnovu cgroup a řadiče `io`. Otevřít záznam přímo. Pouze `FileNotFoundError` při chybějícím záznamu smí znamenat stav bez změn. Ostatní chyby čtení musí skončit rc 4 před úklidem. Kontrola typů i rc 6 při chybě čtení řadiče jsou opravené.
- `scripts/research/pdj_e2.py:116–124` — Zemře-li orchestrátor před odesláním inicializačního JSON, zápis nebo `flush()` může skončit `BrokenPipeError`. Janitor se k čekání na EOF vůbec nedostane a `/tmp/pdj_e2_*` zůstane na hostiteli. Zajistit úklid při každé výjimce od úspěšného `mkdtemp()` až po předání cest, včetně selhání vytvoření `work/`.
- `scripts/research/pdj_e2.py:823` — Pokud `LOCK` chybí, `O_CREAT` vytvoří soubor ještě před spuštěním janitoru. Použít předem existující stabilní zámek a při jeho absenci vrátit `NOT_RUN`.
- `scripts/research/pdj_e2.py:839–846` — Při selhání `communicate()` orchestrátor volá `kill()` bez následného `wait()`. Může tak přerušit úklid, vrátit `janitor_rc=None` a vynechat již známou cestu `control_dir`. Při selhání inicializace uzavřít stdin, vyčkat na dokončení janitoru a do `NOT_RUN` uvést skutečný návratový kód i cestu, pokud ji orchestrátor obdržel.

**NIT** — žádné.