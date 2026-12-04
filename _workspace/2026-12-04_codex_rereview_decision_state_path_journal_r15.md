# Codex re-review R15 — návrh žurnálu rozhodnutí (rev. 15)

- Datum: 2026-12-04
- Spuštění: `codex exec -s read-only -c model_reasoning_effort="high" -c agents.enabled=false` (úsporný prompt, 21 599 tokenů)
- Prompt: `docs/codex_prompts/CODEX_REREVIEW_DECISION_STATE_PATH_JOURNAL_DESIGN_R15_2026-12-04.md`
- Verdikt: CHANGES_REQUIRED → zapracováno v rev. 16 (mapování §Q)

---

CHANGES_REQUIRED

| R14 | Stav | Odůvodnění |
|---|---|---|
| §1 — `SQLITE_FULL` při výzkumném zápisu | Vyřešeno | Výzkumná transakce začíná až po provozním commitu, takže její rollback už nemůže vrátit potvrzený close (§A3, ř. 533–548). |
| §2 — nevyčtená událost před R1 | Vyřešeno | Export čeká, až tatáž instance po posledním čtení snímku vyprázdní frontu do `EAGAIN` a trvale zapíše nálezy, takže i událost pozdržená za R2 vede k `INSUFFICIENT_DATA` (ř. 797–812, 1280–1286). |
| NIT — náhradní `outcome` | Vyřešeno | Mapování výslovně podmiňuje náhradní klasifikaci hodnotou `pnl_pct` různou od `None` a pro chybějící hodnotu zachovává `NULL` (ř. 1650). |

**Blokující vady**

1. [Návrh, ř. 545–546](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:545) — Úspěšný výzkumný zápis může zablokovat **následující** provozní close.  
   **Protipříklad.** Na disku je volno nad rezervou A5, ale do `max_page_count` zbývá jedna stránka. Výzkumný `INSERT` ji využije a projde. Další provozní `INSERT`, který potřebuje novou stránku, dostane `SQLITE_FULL` a executor zablokuje PAPER. S vypnutým příznakem by stránka byla volná. [Executor, ř. 3413–3414](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:3413)  
   **Oprava.** Ukládat výzkumné řádky do samostatné DB s omezeným prostorem a zachovanou diskovou rezervou bota. V E1 ověřit i úspěšný výzkumný zápis následovaný dalším provozním close na hranici `max_page_count`.

**NIT**

- [E1, ř. 1386–1393](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:1386) — Pro pád mezi commity ověřit po restartu jedinou finalizaci, `READY` a chybějící doklad. Požadavek `research_write_errors = 1` vztáhnout na chyby, při kterých proces stihl čítač zvýšit.