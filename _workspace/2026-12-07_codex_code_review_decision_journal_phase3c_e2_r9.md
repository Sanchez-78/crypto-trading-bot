E2_RUN_APPROVED

1–2: Opraveno.

Nové blokující vady: žádné. `done` se odesílá až po potvrzení `gone(priv)`. Jinak orchestrátor zavře vstup janitoru, čeká až 300 s a znovu ověří stav hostitele. `OSError` při čtení řadičů nastaví `controllers_restored=False`. Při první kontrole tím předá úklid janitoru, při závěrečné změní případný `E2_PASS` na `E2_FAIL`.

NIT: `scripts/research/pdj_e2.py:981` — po `janitor.kill()` doplnit `janitor.wait()`, aby orchestrátor převzal návratový kód ukončeného procesu.