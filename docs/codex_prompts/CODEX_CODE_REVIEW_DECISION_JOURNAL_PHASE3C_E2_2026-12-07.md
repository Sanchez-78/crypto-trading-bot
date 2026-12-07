# Code review fáze 3c: E2 skripty před spuštěním na serveru (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:**
- tvé rozhodnutí o návrhu: `_workspace/2026-12-07_codex_decision_phase3c_e2_design.md`;
- protokoly: `..._phase3c_protocol.md`, `..._phase3c_inputs.md`;
- **uživatel 2026-12-07 povolil dočasné `+io`** v kořeni cgroup („povol dočasné +io a pokračuj s E2“). Platí jen za běhu; po testu se vrátí `-io`, pokud ho zapnul test.

**Ke čtení:** `scripts/research/pdj_e2.py` a `scripts/research/pdj_e2_replay.py` celé.

**Shrnutí realizace:**
- Orchestrátor běží mimo testovací cgroup. Před startem ověří limity zpětným čtením (`cpu.max 50000 100000`, `memory.max` 512 MiB, `io.max 8:0 rbps=wbps=10 MiB/s`), jinak se zastaví.
- Každý zátěžový proces vstoupí do cgroup v `preexec` a má `nice 19` a `ionice -c3`.
- Při stopu nebo chybě se celá cgroup ukončí přes `cgroup.kill`. Každý zátěžový proces navíc skončí sám, když heartbeat orchestrátoru stárne přes 5 s.
- Monitor v orchestrátoru:
  - zmrazí základnu po ≥100 po sobě jdoucích rozestupech při stejné aktivní identitě;
  - pak každou sekundu kontroluje stop pravidla: mezera > 2× p99, identita nebo aktivita služby, nový chybový řádek pipeline nebo close, ztráta monitoru, limit 4 GiB pracovního adresáře;
  - `peak` a `capture` začnou až po zmrazení.
- **`replay`:**
  - kopie jen `.py` souborů z `/opt/cryptomaster/src` bez `runtime/` a odkazů; artefakt s ověřeným hashem z manifestu;
  - běží v `unshare --pid --mount --mount-proc --net` se skrytými `/opt` a `/run/systemd` a s `cwd` v kopii;
  - volá skutečnou `market_stream._dispatch` a zaznamenává cestu skutečně importovaného modulu;
  - párové běhy off/on ×1 a ×3 nad týmž záznamem; běhy ochran (zastavení workeru, zastavení writeru, přetížení ×20) a test růstu při checkpointu.
- **`export_stress`:** zdvojené kopie DB (pořízené přes `copy_once` z živých DB) a zapisovatel v cgroup ve 3× špičce. 100 exportů po nejvýš 5 pokusech na DB přes `copy_once`, kde zapisovatel hraje `MainPID`. Počítají se `FAILED` řádky zapisovatele.

**Úkol:** najdi chyby, které by mohly:
- ohrozit bota nebo hostitele (neomezená zátěž, proces mimo cgroup, zápis mimo pracovní adresář, změna služby);
- nechat po testu stav hostitele změněný;
- dát falešný výsledek E2 vůči tvým prahům.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~600 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek a oprava.
3. `NIT`: nejvýš 3.
