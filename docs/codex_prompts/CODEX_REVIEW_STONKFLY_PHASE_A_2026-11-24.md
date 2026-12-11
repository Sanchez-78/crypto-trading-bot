# Review: Stonkfly fáze A — vstupní citlivost (Codex, 2026-11-24)

Jen audit. Report napiš česky do `_workspace/2026-11-24_codex_review_stonkfly_phase_a.md`.
Verdikt APPROVE / CHANGES_REQUIRED.

## Kontext

Tvoje zadání `docs/codex_prompts/CLAUDE_STONKFLY_LEARNING_REWORK_2026-11-24.md`, fáze A. Report
autora je v `_workspace/2026-11-24_claude_stonkfly_learning_rework.md`. Změny jsou lokální a
**necommitnuté**:
- `scripts/research/stonkfly_input_sensitivity.py`;
- `tests/test_stonkfly_input_sensitivity.py`;
- výstup ze serveru `_workspace/stonkfly_eval_20261123/input_sensitivity_20261124.json`.

Hashovaný balík `src/services/stonkfly/` je beze změny.

Hlavní tvrzení: realistické grafy (čára 1 px) změní podnět 3 335 receptorů R1–R6 jen o 0,2–5 %.
Plochý graf nezasáhne žádný receptor. Příčinou konstantního BUY je tedy nejspíš (b): snímek se mění,
vstup neuronů skoro ne. Běh sítě (A2), R8 a příčina KC=0 jsou NOT_VERIFIED.

## Co ověřit

1. Odpovídá skript přesně upstream vzorkování a podnětu? Porovnej s pinnutými
   `_workspace/pinned-neural-20261012/stonkfly/neural/sensory.py`, `visual.py` a `brain.py:226–231`.
   Zvlášť ověř:
   - zda podnět „30·L/(0,02+L)“ v ustáleném stavu správně reprezentuje vstup;
   - zda je správně ignorovat R8 a lamina bias.
2. Je závěr (b) podložený jen tím, co bylo změřeno? Nejsou formulace silnější než data?
3. Je navržený další krok (A2: běh modelu na kontrolních snímcích, pak případně verzovaný
   `frame_profile` zvolený podle pokrytí receptorů, ne podle zisku) v souladu s tvým zadáním a bez
   ladění na testovacích datech?
4. Testy: izolace, mutace, žádný runtime soubor.

Bez SSH, nasazení a commitu. Testy jen
`python -B -m pytest -q -p no:cacheprovider tests/test_stonkfly_input_sensitivity.py tests/test_stonkfly_integration.py tests/test_paper_neural_context.py`
s kontrolou `protected_sha.py` před a po.
