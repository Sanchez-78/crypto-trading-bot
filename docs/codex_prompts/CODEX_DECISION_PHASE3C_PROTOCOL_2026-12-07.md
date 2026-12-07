# Rozhodnutí: protokol fáze 3c (E2 měření, E4 kontroly) — úsporné

Jsi auditor a rozhodčí, ne implementátor. Nic nezapisuj, nespouštěj SSH a odpovídej česky. Neprohledávej repo.

**Stav:**
- fáze 1–3b žurnálu rozhodnutí jsou schválené;
- fáze 3b prošla self-testem na serveru 24/24 v izolovaném namespace s nezměněným hostitelem (`_workspace/2026-12-07_pdj_phase3b_server_selftest.md`);
- nic není nasazeno.

Podle tvého plánu (`_workspace/2026-12-04_codex_decision_phase3_plan.md`, bod 1.3) patří do 3c:
- **E2:** desetiminutová přehrávka ×1/×3, latence, zahlcení a disk. Export nad dvojnásobnými kopiemi při trojnásobku nejrušnější hodinové četnosti close musí uspět alespoň v 95 % případů do pěti pokusů, s nulou `FAILED` u souběžných close. Zápisy patří do testovacího prostoru.
- **E4 (jen čtení):** cesta P3, knihovna SQLite Pythonu bota, VFS, `mmap_size`, režim `delete`, ext4, kanonické cesty, podpora `fanotify`.

**Ke čtení** (jen tyto rozsahy):
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 1342–1513: §E2–§E4, nasazení, převzetí;
  - 640–700: A5 objem a disk;
- `_workspace/2026-12-04_codex_decision_phase3_plan.md` celý (krátký);
- `src/services/paper_decision_journal_v1.py` jen konstanty na řádcích 40–60.

**Fakta o serveru:** 2 CPU, 3,8 GB RAM, 14 GB volného místa na `/` (ext4, společné pro `/tmp` i `/opt`), bot běží jako root z `/opt/cryptomaster`, `/usr/bin/python3` 3.12, SQLite 3.45, bez `pytest`.

**Rozhodni:**
1. **Protokol E2 na produkčním serveru:**
   - Přehrávka: ze zachycených ticků nebo syntetických se známou četností? Odkud vzít „nejrušnější hodinu close“ jen čtením?
   - Jak měřit latenci přidanou hookům, když bot neběží s hooky? Doporučuji zátěž žurnálu v izolovaném procesu s `nice` a samostatné měření `_dispatch` s hookem v mikrobenchmarku.
   - Limity: CPU, IO, disk, čas.
   - Podmínky okamžitého zastavení. Jaký dopad na službu je ještě přijatelný a jak ho měřit jen čtením (např. intervaly `PAPER_ENTRY` / `run_live_tick` v journald)?
2. **E4:** přesný seznam kontrol jen čtením a co znamená selhání. Např. `PRAGMA compile_options` musí jít v procesu se stejnou knihovnou bez otevření živé DB, `journal_mode` DB jen přes kopii nebo hlavičku souboru.
3. **Rozdělení:** má 3c jeden skript `scripts/research/pdj_e2_e4.py`, nebo dva? Co se ukládá do `_workspace/` a jaké jsou prahy přijetí, z nichž plyne `E2_PASS` nebo `E2_FAIL`?

**Formát** (nejvýš ~600 slov):
1. První řádek: `PROTOCOL_DECIDED`.
2. Body 1–3 jako číslovaná rozhodnutí.
3. Rizika: nejvýš 3.
