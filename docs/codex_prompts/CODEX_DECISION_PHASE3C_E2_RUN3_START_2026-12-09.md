# Rozhodnutí: start E2 běhu 3 (úsporné)

Jsi auditor a rozhoduješ. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- `_workspace/interrupted_fix_20261208/effect_24h.md`;
- tvá podmínka v `_workspace/2026-12-08_codex_decision_phase3c_e2_run2_fail.md`, odstavec „Podmínka pro start běhu 3“.

**Otázky:**
1. Je podmínka 24 h bez `interrupted` na `MainPID 191470` splněna?
2. Nová jednosymbolová značka `tick complete … across 1 symbol(s)` přichází 3–6 s po sedmisymbolové, 230× za 24 h. Vadí to watcheru E2?
   - Při ní by p99 základny mohl klesnout. Při p99 nearest-rank nad 100 intervaly to nastane, jen když je takových intervalů hodně.
   - Mezeru 2×p99 tím watcher nepřehlédne.
   - Je potřeba změna kódu, nebo smí běh 3 začít s kódem schváleným v kole 12?
3. Mají se další podmínky (≥100 intervalů a 0× `interrupted` v základně) jen nechat kontrolovat orchestrátorem? Pro `interrupted` to při nulové základně zajistí `new_error_line`.

**Formát** (nejvýš ~250 slov):
1. První řádek: `E2_RUN3_START_APPROVED` nebo `E2_RUN3_HOLD`.
2. Odpovědi 1–3, každá jednou až dvěma větami.
3. Případné změny: soubor, funkce, změna.
