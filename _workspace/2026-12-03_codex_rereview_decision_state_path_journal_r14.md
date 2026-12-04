# Codex re-review R14 — návrh žurnálu rozhodnutí (rev. 14)

- Datum: 2026-12-04
- Spuštění: `codex exec -s read-only -c model_reasoning_effort="high" -c agents.enabled=false` (úsporný prompt, 29 151 tokenů)
- Prompt: `docs/codex_prompts/CODEX_REREVIEW_DECISION_STATE_PATH_JOURNAL_DESIGN_R14_2026-12-03.md`
- Verdikt: CHANGES_REQUIRED → zapracováno v rev. 15 (mapování §P)

---

CHANGES_REQUIRED

| R13 | Stav | Odůvodnění |
|---|---|---|
| §1 — chyba výzkumného zápisu | Částečně vyřešená | Savepoint pokrývá chybu serializace i zamítnutý `INSERT` z E1, ale výzkumný zápis může způsobit vrácení celé transakce a zablokovat další PAPER vstupy. |
| §2 — příliš malé `H` | Vyřešená | Hlídač nejdřív zkopíruje značku průchodu a potom přečte čítač, takže při jediném vlákně pipeline zahrne `H` všechna otevření dokončená před zaznamenaným průchodem. |
| §3 — tolerance P/L | Vyřešená | Přesná shoda projekce s potvrzeným close odmítne odchylku z R13 a výpočet ve `Fraction` zachová přesně nulovou Δ ve všech replikách uvedeného příkladu. |
| §4 — nepotvrzená stránka po pádu | Částečně vyřešená | Inodová značka zachytí zápis přes dočasný odkaz, ale export může přijmout kopii dřív, než dohled příslušnou událost zapíše do logu. |

**Blokující vady**

1. [2026-12-01_decision_state_path_journal_design.md:529](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:529) — Provozní řádek se na stránku vejde, výzkumný `INSERT` potřebuje další stránku a narazí na `SQLITE_FULL`. SQLite může vrátit celou transakci. `ROLLBACK TO research` pak selže kvůli zaniklému savepointu a executor zablokuje PAPER, přestože samotný provozní close by prošel. **Oprava:** po doloženém úplném rollbacku zopakovat původní `prepare` bez metadat. Při nejistém commitu nejdřív ověřit existující close podle `trade_id` a obsahu. E1 má pro tento případ vyžadovat jediný potvrzený close, jednu finalizaci a `READY`. [Obsluha chyby v executoru:3413](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:3413)

2. [2026-12-01_decision_state_path_journal_design.md:781](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:781) — Při pádu zapisovatele z R13 může `FAN_MODIFY` před R1 čekat ve frontě. Export po R2 přečte dosud čistý log. Poslední heartbeat může být čerstvý a nepotvrzená projekce mezitím projde jako `pnl_known=1`. **Oprava:** po posledním čtení snímku vyžádat od téže instance dohledu potvrzení, že následně vyčetla frontu až do `EAGAIN` a trvale zapsala všechny nálezy. Chybějící potvrzení znamená `INSUFFICIENT_DATA`. E1 má pozdržet zpracování cizího zápisu až za R2.

**NIT**

- [Návrh:941](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:941) — Doplnit podmínku `pnl_pct is not None` pro náhradní klasifikaci `outcome`. Při obou hodnotách `None` skutečná projekce ponechá `outcome` jako `NULL`. [Mapování:309](/C:/Projects/CryptoMaster_srv/src/services/local_persistent_cache.py:309)