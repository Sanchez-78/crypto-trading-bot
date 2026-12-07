# Codex code review — decision journal phase 3c E4 (round 1)

- Date: 2026-12-07
- Tokens: 22 043
- Verdict: E4_REJECTED

---

E4_REJECTED

**Blokující vady a opravy**

- **E4.1–2.** `scripts/research/pdj_e4.py:86` přeskočí neanalyzovatelný soubor. Ve výsledku je to skutečně `dashboard_v2.py` (`_workspace/2026-12-07_pdj_e4_result.json:30`). Na ř. 93 skript počítá libovolné volání s doslovným `reason`, na ř. 113 pouze počet míst spuštění vlákna. Doložit nedosažitelnost přeskočeného souboru z `start.py`, nebo jej analyzovat. Ověřit konkrétní `open_paper_position` včetně důvodu předaného konstantou a návaznost jediného startu na obě větve téhož vlákna.
- **E4.3.** `scripts/research/pdj_e4.py:141` přijme pouhý výskyt názvu značky, například i `if False: _pdj.note_pipeline_tick()`. Ověřit v AST skutečné volání `_pdj.note_pipeline_tick()` jako první operaci při zapnutém žurnálu a svázat kontrolovaný soubor s hashem schváleného postimage.
- **E4.4.** `scripts/research/pdj_e4.py:151` vyřadí moduly bez textového markeru DB, včetně možného pomocného modulu přijímajícího cestu argumentem. Ř. 163 kontroluje VFS jen v textu volání a ř. 173 přijme i `journal_mode=PERSIST`, pokud poblíž následuje slovo `delete`. Doložit pro obě DB úplný seznam provozních spojení, rozvinout jejich cesty, URI a konstanty a ověřit účinné nastavení `journal_mode`, `mmap_size` a VFS včetně převzatých výchozích hodnot. Nevyřešenou cestu označit `NOT_VERIFIED`.
- **E4.6.** `scripts/research/pdj_e4.py:193` zjišťuje výchozí registrovaný VFS přes `sqlite3_vfs_find(NULL)`. Protokol vyžaduje `SQLITE_FCNTL_VFSNAME` na otevřeném souborovém spojení. Získat a zaznamenat výsledek pro `main` na každé kopii.
- **E4.10.** `scripts/research/pdj_e4.py:314` vkládá pevný odkaz na self-test. Doplnit porovnání jádra a identity ext4 s během 3b a odkázat na konkrétní záznam `FAN_MODIFY` s očekávaným PID.

**Odpovědi 1–3**

1. Seznam tematicky pokrývá bod 2, důkazy jsou neúplné. Ano, chybí doklad nastavení všech provozních spojení. Obě sondy naměřily `delete` na nově otevřených kopiích.
2. Vypsaný první příkaz má při `_pdj is not None` správné pořadí (`_workspace/2026-12-07_pdj_e4_result.json:64`). Samotný podřetězcový test nestačí. Po instalaci se kontrola zopakuje.
3. **Ne. E2 zůstává `NOT_RUN`**, včetně záznamu ticků, základny a zátěže. Identita služby zůstala stejná a kopie uspěly ve 4. a 1. pokusu. Přijetí E4 blokují výše uvedené nedoložené položky.

**NIT** — žádné.