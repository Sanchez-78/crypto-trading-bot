# Codex re-review R16 — návrh žurnálu rozhodnutí (rev. 16)

- Datum: 2026-12-04
- Spuštění: `codex exec -s read-only -c model_reasoning_effort="high" -c agents.enabled=false` (úsporný prompt, 20 632 tokenů)
- Prompt: `docs/codex_prompts/CODEX_REREVIEW_DECISION_STATE_PATH_JOURNAL_DESIGN_R16_2026-12-04.md`
- Verdikt: **APPROVE_DESIGN** (NIT zapracován do A3)

---

APPROVE_DESIGN

| R15 | Stav | Odůvodnění |
|---|---|---|
| §1 — poslední stránka close žurnálu | Vyřešeno | `research_close` se zapisuje do samostatné DB, takže nespotřebuje stránku provozního close žurnálu, a E1 požaduje shodný výsledek následujícího close na hranici `max_page_count` s příznakem i bez něj (ř. 541–552, 1379–1382). |
| NIT — pád po `prepare` a čítač chyb | Vyřešeno | E1 po restartu vyžaduje právě jednu finalizaci, stav `READY` a při chybějícím dokladu člena TEST výsledek `INSUFFICIENT_DATA`, přičemž zvýšení čítače vyžaduje jen tehdy, když ho proces stihl provést (ř. 1389–1395). |

**Blokující vady:** Žádné v posuzovaných rozsazích.

**NIT**

- Ř. 551: Zápis na sdílený svazek volné místo spotřebuje. Přesnější formulace je „A5 před každou dávkou kontroluje rezervu 6 GiB a přirážku na růst DB a WAL“ (ř. 648–652).