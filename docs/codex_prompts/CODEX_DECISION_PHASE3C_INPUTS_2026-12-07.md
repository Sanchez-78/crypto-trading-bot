# Rozhodnutí: vstupy E2 (úsporné)

Jsi rozhodčí. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

Tvůj protokol 3c: `_workspace/2026-12-07_codex_decision_phase3c_protocol.md`. Jen čtením na serveru jsem zjistil:
- **journald** drží asi 8 minut (95 MB, nejstarší záznam ~460 s zpět). Pravidelný indikátor existuje: `[P0_8_PLUS_LIVE] tick complete` po ~60 s (poslední rozestupy 59, 62, 58, 60, 120 s).
- **Ticky bota** (`market_stream`, spot `bookTicker` přes WS/REST) se nikde nezaznamenávají. Běží jen `cryptomaster-micro-recorder` (futures USD-M depth20 + likvidace do `/var/lib/cryptomaster-micro`). Je to jiný trh i jiný proud.

**Rozhodni** (krátce):
1. **Vstup přehrávky:**
   - (a) záznam micro-recorderu jako náhrada;
   - (b) krátký samostatný záznam spot `bookTicker` stejných symbolů jako bot: jen čtecí WS, 40 min, do testovacího prostoru, proces s limity, bez zásahu do bota;
   - (c) jiné.
2. **Základna:** živé sledování `journalctl -f` po 10 min před zátěží a průběžně během ní (p99 rozestupu `tick complete`). Stačí to? `run_live_tick` běží jednou za 60 s, takže za 10 min je jen ~10 vzorků.
3. **Pořadí:** E4 (jen čtení) před E2? Smí E2 běžet, když E4 není `PASS`?

**Formát** (nejvýš ~250 slov):
1. První řádek: `INPUTS_DECIDED`.
2. Body 1–3.
