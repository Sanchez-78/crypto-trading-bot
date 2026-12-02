# Audit výsledku měřicího okna prahu (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_audit_threshold_window_result.md`.

## Podklady

- Schválené pravidlo: `_workspace/2026-11-26_threshold_window_decision_rule.md` (rev. 3, SHA-256 `cf487fbb…b3c8`).
  Tvoje schválení: `_workspace/2026-11-26_codex_rereview_threshold_window_rule_r3.md` (APPROVE_RULE).
- Skript: `scripts/research/threshold_window_eval.py` (SHA-256 `1f999cc1…d4d0`, beze změny), testy
  `tests/test_threshold_window_eval.py`.
- Výstup jediného běhu (2026-12-02 09:43:15 UTC, rc 0): `_workspace/threshold_window_20261202/result.json`
  (SHA-256 `d9923250107c43b7afd738d99bba88b86da2c0184248f02d3ca0340f5a868533`).
- Report: `_workspace/2026-12-02_threshold_window_result.md`.

## Úkol

1. Ověř, že verdikt `KEEP_CURRENT` mechanicky plyne z pravidla a z `result.json`:
   - G = 2 007 ≥ 1 000;
   - řez −10 je testovatelný s p 0,061, Holm ho tedy nezamítá;
   - řez 0 má |K| = 98 < 100, je netestovatelný a v Holmově rodině vystupuje jako `None`.
2. Je výklad reportu poctivý? Zejména:
   - WR je uveden jen jako popis;
   - p 0,0087 u netestovatelného řezu 0 se nepoužije k rozhodnutí;
   - netvrdí se kladný P/L.
   Uveď formulace, které je potřeba opravit.
3. Rada k dalšímu kroku pro cíl WR > 50 % a P/L > 0 (PAPER):
   - Má smysl předregistrovat nové samostatné okno pro řez 0? Řez má popisně stejný směr i ve smoke testu před T0, ale ponechá jen ~5 % vzorků a jeho průměr je stále záporný.
   - Nebo je lepší nechat −25 a čekat na žurnál rozhodnutí a cesty pozic, jehož návrh je v rev. 6 a čeká na tvé R6?
   Doporuč jednu variantu.

Verdikt na začátek: `ACCEPT_RESULT` / `RESULT_INVALID` (s důvodem). Konfiguraci nenavrhuj měnit bez nového
předregistrovaného protokolu.
