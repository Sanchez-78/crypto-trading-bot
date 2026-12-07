# Codex code review — decision journal phase 3c E4 (round 2)

- Date: 2026-12-07
- Tokens: 33 661
- Verdict: E4_REJECTED

---

E4_REJECTED

**Blokující vady**

- **E4.4a — nastavení provozních spojení.** `scripts/research/pdj_e4.py:247` posuzuje nastavení jen podle toho, zda stejný soubor obsahuje textový marker DB. Serverový výsledek přitom uvádí `PRAGMA journal_mode=WAL` v `learning_archive.py:91` a `shadow_excursion_recorder.py:304`. Oba moduly otevírají `self.path` nebo `self.db_path`. Doložit rozvinuté cesty a URI všech dosažitelných spojení k `cache` a `closes`, včetně použitých nastavení a VFS. Neurčenou vazbu označit `NOT_VERIFIED`.
- **E4.4b — původ zápisů a `mmap_size`.** `scripts/research/pdj_e4.py:276` čte `/proc/MainPID/maps` jednou. Spojení s kladným limitem `mmap_size` může být v tu chvíli bez mapování. Na ř. 298 stačí samostatné čítače vytvoření a smazání žurnálu v libovolném pořadí a inotify neposkytuje PID zapisovatele. R3 navíc při kopírování `cache` zaznamenal `foreign_holder_before_copy` (`_workspace/2026-12-07_pdj_e4_result_r3.json:803`). Doložit účinný limit pro každé provozní spojení a u obou DB zachytit uspořádaný cyklus vytvoření a smazání s ověřeným původem zápisu.
- **E4.2 — obě větve vlákna.** `scripts/research/pdj_e4.py:201` přijme výskyt kteréhokoli ze dvou jmen. Ř. 208 hledá `run_live_tick` mezi všemi výchozími hodnotami. Ověřit skutečná volání v obou větvích `_loop`, vazbu `run_tick=run_live_tick` na konkrétní parametr a jeho volání v plánovači.
- **E4.10 — souborový systém obou DB.** `scripts/research/pdj_e4.py:529` předává pouze adresář `closes`. Stejný typ `ext4` připouští různá zařízení. Porovnat a zaznamenat `st_dev` přímo pro `cache`, `closes` a `/tmp` použité při self-testu 3b.

**NIT**

- `_workspace/2026-12-07_pdj_e4_result_r3.json:40` uvádí pro `handle_signal` důvod `RDE_TAKE`. Opravit údaj `None` v popisu kola. Jedinečnost důvodu `P0_8_PLUS_EVIDENCE_COLLECTION` tím zůstává zachována.
- `scripts/research/pdj_e4.py:230` má pro volání bez argumentů ověřit také `not call.value.keywords`. Schválený postimage podle výpisu skutečně volá `_pdj.note_pipeline_tick()`.