# Test směrového limitu (buy/sell_enforcement): návrh hotový, nasazení odloženo

## Rozhodnutí 2026-12-22 (Codex + Gemini se shodli)
- **Codex `DESIGN_READY`** (`codex_design.md`): výjimka jen pro P0.8+ PAPER, za příznakem `PAPER_DIRECTIONAL_LIMIT_DISABLED=1`, s pojistkami proti REAL.
- **Gemini** (`gemini_opinion.md`) souhlasí s designem. Doporučuje **`CEKAT_NA_STONKFLY`**:
  - Limit počítá poměr přes celé portfolio, takže by změnil výběr BTC obchodů uprostřed 20denního preregistrovaného spárovaného testu Stonkfly.
  - Pouhé vyjmutí BTC nefunguje.
- **Codex podmínky nasazení:**
  1. `read_outcomes` KEEP;
  2. uzamčený vzorek Stonkfly (≥ 500 BTC CONTROL, ≥ 100 párů, ≥ 20 UTC dnů od 12-14, tedy nejdřív ~2027-01-03);
  3. integrační review;
  4. ověřené účinné stropy.

## Účinné stropy (ověřeno 2026-12-22, read-only)
- `PAPER_MAX_POSITIONS=50` (drop-in) exekutor nečte.
- Exekutor čte `PAPER_MAX_OPEN_POSITIONS` (`paper_trade_executor.py:150`, výchozí 5). V `/opt/cryptomaster/.env` je **100**. Proto není vidět v `/proc/<pid>/environ`: načítá ho python-dotenv.
- Bucket P0.8+ omezuje `PAPER_EXPLORE_MAX_OPEN_PER_BUCKET=7` (`paper_trade_executor.py:1550`, rozsah [1, 7], tedy už maximum).
- Na symbol 1 pozice (risk guard `REJECT_RISK_DENIED` a exploration cap).

**Souběh P0.8+ pozic 12-21 10:47 → 12-22 10:47** (340 obchodů, `cache.sqlite` read-only):

| Ukazatel | Hodnota |
|---|---|
| Maximální souběh | 7 |
| Podíl času s 0 / 1 / 2 / 3 pozicemi | 12,8 / 20,5 / 26,3 / 34,5 % |
| Podíl času se 4 / 5 / 6 / 7 pozicemi | 2,7 / 2,6 / 0,6 / 0,1 % |
| Medián držení | 491 s |

**Blokace exekutorem 12-21** (`syslog.1.gz`, PID 783922):
- 337 otevřeno;
- `sell_enforcement` 287, `buy_enforcement` 117;
- žádné `max_open_exceeded` ani blokace bucket capu.

**Závěr:** limit se aktivuje od 3 pozic, a proto souběh drží kolem 3. Bez limitu bude dalším stropem bucket cap 7. To omezí přírůstek: limit odhadem připravuje zhruba o 400 vstupů denně, ale část z nich by narazila na strop 7. Do KEEP pravidla proto doplnit, kolikrát blokuje bucket cap.

## Do nasazení
- Implementovat Codexův diff a testy (unit + integrace).
- Codex review.
- Po `read_outcomes` KEEP a po uzamčení vzorku Stonkfly: čerstvá 24h baseline, pak pilot.

## Implementace (2026-12-22): Codex r2 `APPROVE_CODE`, nenasazeno
- **Výjimka:** `_directional_limit_exempt()` platí jen pro P0.8+ (`reason`, `explore_bucket` i efektivní bucket), jen s `PAPER_DIRECTIONAL_LIMIT_DISABLED=1`, jen v `paper_train`/`paper_live` a bez živého indikátoru. Indikátor se hlídá i zpětně: pokud byl při importu, výjimka neplatí (`_PAPER_SAFETY_OVERRIDDEN`).
- **Log:** `[PAPER_DIRECTIONAL_BYPASS]`.
- **Testy:** `tests/test_paper_directional_limit.py`, 20 passed.
- **Celá sada r2:** 4 769 passed, 2 failed. Obě selhání jsou v `tests/test_deploy_micro_recorder_script.py` (symlink `StateDirectory` ve skriptu nasazení micro recorderu) a s touto změnou nesouvisejí. Proti 12-17 klesl počet skipů z 30 na 9: zřejmě se změnilo prostředí, takže tyto testy už nejsou přeskočené.
- **Nasazení:** podmínky výše platí dál. Nasazuje paralelní relace.
