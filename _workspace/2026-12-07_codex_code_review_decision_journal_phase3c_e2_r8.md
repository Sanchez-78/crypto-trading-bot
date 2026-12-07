CHANGES_REQUIRED

**Stav vad 1–3**

1. Opraveno
2. Opraveno
3. Opraveno

**Nové blokující vady**

- `scripts/research/pdj_e2.py:970–974` — Když `os.rmdir(priv)` selže, orchestrátor přesto pošle `done`. Janitor skončí s rc 0 a řídicí adresář může zůstat na hostiteli i po přechodné chybě. Závěrečná kontrola zbytek odhalí až po ukončení janitoru. Poslat `done` pouze při `gone(priv)`. Jinak zavřít vstup janitoru, počkat na jeho pokus o úklid a poté ověřit výsledek.
- `scripts/research/pdj_e2.py:957` — Chyba čtení v `root_controllers()` přeruší blok `finally`. Při první kontrole se přeskočí řízené předání úklidu janitoru, při závěrečné kontrole zápis výsledku do reportu. Zachytit `OSError` a nastavit `controllers_restored=False`. První kontrola pak vyvolá obnovu a závěrečná při trvající chybě označí úklid za nepotvrzený.

**NIT** — žádné.