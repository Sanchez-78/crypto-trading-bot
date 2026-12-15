**(1) Izolace (`conftest.py`, `test_p11ap_o2_scoped_bootstrap.py`) – SOUHLAS.**
Přesměrování před kolekcí i v `autouse` fixture na `tmp_path`, reset singletonů a zastavení `flush_worker` řeší doložené zápisy do outboxu (115 testů), pozic i únik při čtení lokálního stavu učení. Zda některý modul neukládá cestu už při importu mimo patchované konstanty, je z příloh `NEJISTE` – proto je nutné změny potvrdit prázdným `watch.log` a shodou SHA-256 při opakovaném běhu celé sady.

**(2) Kódování a kvalifikační vstupy – SOUHLAS.**
Explicitní `encoding="utf-8"` odstraňuje chyby na Windows (`charmap`/CP1252 při čtení a generování dočasného skriptu). Doplnění `entry_ts`, příznaků `readiness_eligible`/`real_readiness_eligible`, neexistující záložní cesty při restartu a duplicitního `record_close` srovnává syntetické vstupy s požadavky kvalifikace (samotný produkční kód `paper_adaptive_learning.py` není přiložen, soulad s ním je tedy vůči přílohám `NEJISTE`).

**(3) Zpřísnění allowlistu ve workflow – SOUHLAS.**
Nahrazení `symbols.strip()` za `symbols` brání tomu, aby bílé znaky (`" "`, `"\t"`) u `revert`/`status` prošly jako prázdný seznam a obešly kontrolu `ALLOWED`. Nové aserce v `test_deploy_integrity.py` tuto mezeru přímo kryjí.

**(4) Smazání `test_strict_take_disabled_for_training` – SOUHLAS.**
Diff potvrzuje, že test ověřoval pouze výraz `os.getenv(...)` bez volání produkčního kódu a jeho výsledek závisel čistě na proměnné prostředí při spuštění.

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-15 · Gemini · SOUHLAS se všemi 4 body izolace a oprav testů (UTF-8, kvalifikace, allowlist, smazání env testu).
Přesnost kvalifikačních vstupů a úplnost izolace mimo přílohy ověřit plným re-runem `pytest tests` s hlídačem a kontrolou SHA-256.