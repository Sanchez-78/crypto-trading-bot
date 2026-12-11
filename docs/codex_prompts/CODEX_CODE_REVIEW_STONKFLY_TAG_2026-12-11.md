# Codex: review nasazení výzkumného tagu Stonkfly (2026-12-11)

Česky, max. ~300 slov. Nic neměň. Tvůj návrh: `_workspace/2026-12-11_codex_decision_stonkfly_coverage.md`. Claude ho vložil beze změn kódu podle tvé instrukce (původní těla přejmenována na `_accept_prediction` / `_map_entry_fields`).

## Čti jen
- `_workspace/2026-12-11_stonkfly_tag/artifact.diff` (diff proti bajtům serveru; serverové kopie v `server_copy/`).
- `tests/test_stonkfly_research_tag.py`.

## Ověřeno
- Lokální soubory před úpravou = server (sha256 4535a6cc…, f2e4d28d…). Diff obsahuje jen přejmenování + nové funkce; EOL zachován (LF v dotčených úsecích).
- Testy: `test_paper_neural_context`, `test_p0_8_plus_live_pipeline`, `test_neural_decision_wakeup`, `test_neural_scheduler`, `test_stonkfly_research_tag` → 90 passed.
- Tag `stonkfly_research_v1:…` nezačíná `paper_source_learning_`, `metadata_from_tags` (`paper_source_learning.py` ř. 365–379) ho ignoruje.
- Pozn.: `p0_8_plus_live_pipeline.py` je předobraz artefaktu žurnálu (f2e4d28d…); žurnál je ale po běhu 6 zablokovaný redesignem `path_parts` a stejně se bude přestavovat (D, `read_outcomes`).

## Plán nasazení
Krok 1: instalace obou souborů (pre/post hash, záloha, `py_compile`, restart, PAPER, `tick complete`, bez Traceback) s tagem vypnutým. Krok 2: drop-in `PAPER_STONKFLY_RESEARCH_TAG=1`, restart. Ověření po 24 h dle tvé sekce OVERENI.

## Otázka
Blokující vady (s řádky) v: správnost/no-look-ahead tagu, vliv na otevření pozic a učení, výjimky/vlákna, střet s předobrazem žurnálu. `APPROVE_TO_DEPLOY` nebo `CHANGES_REQUIRED` + seznam.

## Vedlejší nález (rozhodni opravu, nebrání-li nasazení)
Existující `tests/test_p0_8_plus_live_pipeline.py` zapisuje do skutečného lokálního `src/runtime/v5_trade_outbox.sqlite` (hash 9248d89f → 53509699 při jednom běhu; řádky 179 beze změny, `sqlite_sequence` +2). Ostatní 4 testovací soubory ne. Napiš minimální opravu izolace (fixture/monkeypatch cesty outboxu) jako celý blok `### FILE: tests/conftest_outbox_patch.py` nebo náhradní funkci, ať Claude vloží beze změn.
