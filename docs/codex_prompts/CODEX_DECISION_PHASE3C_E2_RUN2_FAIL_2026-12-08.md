# Rozhodnutí: E2 běh 2 = `E2_FAIL new_error_line` (úsporné)

Jsi auditor a rozhoduješ. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- `_workspace/2026-12-08_pdj_e2_result.json` (klíče `baseline.error_baseline`, `errors_seen`, `reason`, `teardown`);
- `scripts/research/pdj_e2.py`: `LINE_RE`, `TOLERATED_RE`, `error_signature`, `Watcher._judge_error`.

**Fakta:**
1. **Základna** (1,67 h, 100 intervalů, p99 62,8 s): `interrupted` se objevila 1× pro každou ze 3 strategií. Každý podpis má tedy r ≈ 0,6/h.
2. **Po zmrazení** přišly 3 chyby `ETH/BTC trend_cost_aware interrupted` (n = 3 ≤ limit). Čtvrtý chybový řádek v syslogu je slepený: výpis bota bez konce řádku (`EV=0.050 … af=1.00`) a hned za ním `[P0_8_PLUS_LIVE] open_paper_position failed for BNBUSDT/tre…`.
   - Podpis neprošel `^`-ukotveným `TOLERATED_RE`, a proto `new_error_line` v 09:01 UTC během capture.
   - Kdyby řádek slepený nebyl, šlo by o 4. výskyt v okně ≈ 0,52 h. Limit je 2·0,6·0,52 + 3 ≈ 3,6, takže by to stejně byl `tolerated_error_rate_exceeded`.
3. **Úklid ověřen:** cgroup odstraněna, řadiče `cpu memory pids`, žádné `/tmp/pdj_e2_*`, stage smazán. Bot po celou dobu beze změny.
4. **Oprava příčiny** (`_workspace/interrupted_fix_20261208/`, tvé `FIX_APPROVED`) je nasazena 2026-12-08 09:54 UTC jako samostatný krok. Nový `MainPID` je 191470. Chyba `interrupted` by teď měla zmizet. Ověření účinku po ~24 h.

**Otázky:**
- A. Uzavřít běh 2 jako `E2_FAIL` (příčinou je existující chyba bota, ne zátěž E2)?
- B. Kdy E2 opakovat? Například po 24 h bez chyby `interrupted`, nebo hned, až bude nová základna čistá?
- C. Má watcher slepené řádky (chybová zpráva za cizím textem bez konce řádku) rozpoznat? Například extrahovat podpis od posledního výskytu `[P0_8_PLUS_LIVE] `. Nebo je správné, že nerozpoznaný řádek zastaví?
- D. Má se zachovat pravidlo tolerované chyby `interrupted`, když je příčina opravena? Bude v nové základně 0 výskytů, takže by případný výskyt zastavil sám.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E2_RUN2_DECIDED`.
2. Odpovědi A–D, každá jednou až dvěma větami.
3. Seznam změn kódu, pokud nějaké jsou: soubor, funkce, změna.
4. Podmínka pro start běhu 3.
