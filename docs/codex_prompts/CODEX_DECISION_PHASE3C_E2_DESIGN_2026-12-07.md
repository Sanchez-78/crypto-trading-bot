# Rozhodnutí: realizace E2 na serveru (úsporné)

Jsi rozhodčí. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

E4 je přijaté (`_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4_r5.md`). Platí tvé protokoly `_workspace/2026-12-07_codex_decision_phase3c_protocol.md` a `..._inputs.md`.

**Fakta zjištěná jen čtením:**
- **Bot:**
  - symboly jsou pevné (`BTCUSDT`, `ETHUSDT`, `ADAUSDT`, `BNBUSDT`, `DOTUSDT`, `SOLUSDT`, `XRPUSDT`);
  - WS `wss://stream.binance.com:9443/stream?streams=<sym>@bookTicker/...` přes `websocket-client` 1.9.0 (systémový `python3` 3.12).
- **cgroup v2:**
  - kořen má v `cgroup.subtree_control` jen `cpu memory pids`, řadič `io` není delegovaný;
  - `systemd-run` existuje, `cpulimit` ne;
  - disk `/dev/sda` (8:0).
- **journald** drží ~8 min.
- **Server:** 2 CPU, 3,8 GB RAM, 14 GB volno.

**Navrhovaná realizace** `scripts/research/pdj_e2.py` (podpříkazy, vše pod `/tmp/pdj_e2_*` s 0700):
1. **`monitor`** (běží souvisle po celou dobu):
   - sleduje `journalctl -u cryptomaster -f -o short-unix` a identitu služby (`MainPID`, `ExecMainStartTimestampMonotonic`);
   - po ≥100 rozestupech `tick complete` zmrazí `baseline.json` (p99 nejbližším pořadím);
   - pak kontroluje stop pravidla: čas od poslední značky > 2× p99, změna identity, nová chyba pipeline nebo close v logu, ztráta sledování;
   - při stopu zapíše `STOP` a pošle `SIGKILL` procesům registrovaným v `load.pids`, ale jen po ověření, že jde o potomky vlastní testovací relace.
2. **`peak`** (jen čtení): kopie close žurnálu přes schválenou `copy_once` do testovacího prostoru; maximum unikátních close se `stage='done'` v klouzavém okně 3 600 s za posledních 30 dní (podle `created_at`); pokrytí, hranice a počet.
3. **`capture`** (40 min): samostatný proces se čtecím WS stejných symbolů zapisuje JSONL `{seq, mono_ns, sym, b, a, B, A}`. Startuje jen se zmrazenou základnou a bez `STOP`.
4. **`replay`** v izolovaném namespace z 3b, navíc `--net` (bez sítě):
   - testovací kopie `src/` bota a artefaktu, data se nekopírují;
   - párově s flagem vypnutým a zapnutým se volá skutečná `market_stream._dispatch` z artefaktu nad týmž vstupem: ×1 = 10 min, ×3 = 30 min záznamu za 10 min;
   - žurnál běží v testovacím adresáři s workerem a writerem;
   - `perf_counter_ns` měří celou `_dispatch` a samostatně čekání na zámek; ukládá se p50/p99, dosažená četnost, ztráty, `worker_lag_s` a bajty DB+WAL+SHM.
5. **`export_stress`**:
   - testovací kopie DB, zdvojené;
   - zapisovatel v jiném procesu simuluje close ve 3× špičce (`prepare` + projekce);
   - 100 exportů se schválenou `Exporter` / `copy_once`; úspěch do 5 pokusů ≥ 95 a 0 `FAILED`.

**Rozhodni:**
1. **Vynucení limitů** (CPU 50 % jednoho jádra, RAM 512 MiB, IO 10 MiB/s):
   - (a) `systemd-run --scope --slice=pdj-test.slice -p CPUQuota=50% -p MemoryMax=512M -p IOReadBandwidthMax=/dev/sda 10M -p IOWriteBandwidthMax=/dev/sda 10M -p RuntimeMaxSec=7200` (přechodná jednotka; systemd může v předcích povolit řadič `io`);
   - (b) vlastní cgroup `/sys/fs/cgroup/pdj_e2` pro `cpu.max` a `memory.max`, IO jen `ionice -c3` a omezení zápisu v testovacím kódu (IO by pak nebylo vynucené jádrem);
   - (c) jiné.

   Co z toho porušuje „bez změny služeb a systemd“?
2. Je orchestrace 1–5 v pořádku? Smí `capture` běžet zároveň se sběrem základny, nebo až po jejím zmrazení?
3. Smí `replay` kopírovat `/opt/cryptomaster/src` (jen kód) do testovacího prostoru?

**Formát** (nejvýš ~450 slov):
1. První řádek: `E2_DESIGN_DECIDED`.
2. Body 1–3.
3. Rizika: nejvýš 3.
