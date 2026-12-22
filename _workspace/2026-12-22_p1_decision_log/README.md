# P1 krok 1: lokální rozhodovací log (2026-12-22)

**Stav:** Codex `APPROVE_TO_DEPLOY` (finální brána). Gemini r1 `CHANGES_REQUIRED`, r2 `APPROVE_CODE`. Nenasazeno, nasazuje paralelní relace.

## Co dělá
- Při `PAPER_P0_DECISION_LOG_ENABLED=1` vypíše `run_live_tick` pro každého kandidáta jeden řádek do syslogu: `[P0_DECISION_RECORD] {json}`.
- Řádky se emitují až po všech pokusech o otevření.
- Obsah záznamu:
  - ID, verze, časy, `data_age_ms`, `quote_age_ms`;
  - kód a důvod routeru;
  - gross, cost, net, uncertainty v bps (zástupné nuly routeru jsou `null`);
  - `final_cost` z finální kontroly probe;
  - konečný stav exekutoru (`opened`/`blocked`/`stale_quote`/`exception` + důvod + fáze), `trade_id`, `entry_price`.
- Žádný Firestore. Při vypnutém příznaku se chování nemění, včetně volání `_revalidate_paper_probe` beze změny.
- Selhání logu nikdy neblokuje tick.
- Odhad objemu: 1,9–2,8 MB/den (~0,2–0,3 % syslogu).

## Artefakt
- `server_copy/` obsahuje serverové bajty (shodné s repem k 2026-12-22).
- `deployed/` obsahuje novou verzi; dále `artifact.diff` a `MANIFEST.sha256`.
- Testy jsou v `tests/test_p0_8_plus_live_pipeline.py` (36 passed).
- Celá sada: 4 799 passed, 2 failed. Obě selhání jsou známá a závisí na prostředí: micro recorder pod Windows Git Bash.

## Nasazení
- Samostatný krok. Nainstalovat soubor, přidat drop-in `PAPER_P0_DECISION_LOG_ENABLED=1` a restartovat.
- Nasadit až po verdiktu `read_outcomes`, aby se nenarušilo měřené okno.

**KEEP:**
- počet `[P0_DECISION_RECORD]` = počet řádků `[P0_8_PLUS_LIVE] ... code=` (±1 %);
- p99 ticku a počet vstupů na 100 ticků bez zhoršení;
- 0 záznamů `P0_DECISION_RECORD_ERROR`;
- syslog roste o < 5 MB/den.
