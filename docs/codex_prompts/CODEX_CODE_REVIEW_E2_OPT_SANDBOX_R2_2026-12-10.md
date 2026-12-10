# Codex: review opravy izolace E2 – kolo 2 (2026-12-10)

Česky, max. ~250 slov. Nic neměň. Tvé kolo 1: `_workspace/e2_isolation_20261209/codex_opt_sandbox_r1.md` (`CHANGES_REQUIRED`, body 2 a 3).

## Čti jen
- `scripts/research/pdj_e2_replay.py` ř. 51–115 (`check_mountinfo`, `isolation_ok`, `opt_files`).
- `tests/test_pdj_e2_isolation.py` ř. 75–125.

## Změny
- Bod 2: řádek mountinfo musí mít ≥10 polí, oddělovač `-` na indexu ≥6 a přesně 3 pole za ním (fstype, source, super options), jinak `isolation_mountinfo_unparsable`. Volby musí obsahovat právě jedno z `ro`/`rw` (žádné nebo obě → `isolation_mount_mode_unclear`). Záznamy run dir a `/opt` musí být `rw`.
- Bod 3: `opt_files` nikdy nevyhodí výjimku: `lstat` (nesleduje symlinky) po souborech s `OSError` → `errors`, chyba `os.walk` přes `onerror`, cokoliv jiného → `inventory:<typ>`. Výsledek má klíč `errors` (max 20).
- Testy: zkrácený řádek s `ro`, chybějící oddělovač, krátký/dlouhý konec, žádný/oba režimy, mizející soubor, selhání walk. Lokálně 39 passed (s `test_pdj_e2_memory.py`).
- Server self-test znovu (skutečné mountinfo): `import_probe` rc 0, `opt_sandbox` = 1 soubor `cryptomaster/runtime/learning.db`, `errors: []`; hostitelský `/opt` beze změny, 0 mountů, tmp smazán.

## Otázka
Zbývá blokující vada ve třech třídách z kola 1? `E2_RUN6_APPROVED` nebo `CHANGES_REQUIRED` + seznam.
