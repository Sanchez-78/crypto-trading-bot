# Codex decision — phase 3c E2 design (limits, orchestration, code copy)

- Date: 2026-12-07
- Tokens: 26 210
- Verdict: E2_DESIGN_DECIDED (E2 NOT_RUN on this server: io controller not delegated)

---

E2_DESIGN_DECIDED

1. **Limity.** Volím (c) pouze v již delegovaném testovacím podstromu s řadiči `cpu`, `memory` a `io`. Varianta (a) vytváří přechodnou jednotku systemd a může změnit řadiče v předcích. Tím porušuje podmínku „bez změny služeb a systemd“. Varianta (b) sama nevytváří jednotku systemd, ale `ionice` ani omezení zápisu v Pythonu nevynutí strop čtení a zápisu celé skupiny. Před startem doložit pro všechny zátěžové procesy kvótu 50 % jednoho jádra, `memory.max=536870912` a v `io.max` pro `8:0` obě hodnoty `rbps=10485760 wbps=10485760`. Při popsaném stavu kořene chybí delegace `io`, takže **výsledek pro tento server je `NOT_RUN`**. Platí také `nice +19`, strop 4 GiB testovacích dat, dvě hodiny zátěže a rezerva `6 GiB + 4U + 256 MiB`.

2. **Orchestrace.** Kroky 1–5 schvaluji podmíněně. Po splnění předpokladů běží nejprve samotný `monitor`. Základnu zmrazí po nejméně 100 úplných po sobě jdoucích rozestupech `[P0_8_PLUS_LIVE] tick complete` při stejné aktivní službě, včetně přirozených delších mezer. **`peak` i 40minutový `capture` smějí začít až po zmrazení p99.** Monitor pokračuje přes všechny další kroky. Výpadek před zátěží vyžaduje novou základnu. Během zátěže překročení `2× p99` od poslední značky, změna aktivity či identity služby, nová chyba pipeline/close, ztráta dohledu nebo dosažení limitu okamžitě zastaví celou vlastní zátěž a znamená `E2_FAIL`. Párové běhy použijí prvních 10 a 30 minut téhož souvislého záznamu. Pro `E2_PASS` platí i zkoušky souběžných značek, poruch workeru/writeru, zahlcení, růstu DB a checkpointu. U exportů musí ≥95 ze 100 předem určených exportů uspět do pěti pokusů a počet `FAILED` u souběžných close musí být nula.

3. **Kopie kódu.** Ano. Z `/opt/cryptomaster/src` převzít pouze potřebné běžné soubory kódu, vynechat `src/runtime/`, data a symlinky. Schválený artefakt aplikovat do testovací kopie, ověřit hashe a původ skutečně importované `_dispatch`. Replay spustit v izolaci 3b s `--net`, bez přístupu k produkčním cestám.

**Rizika**

- `/tmp` a `/opt` sdílejí disk. Kopie žurnálu může ovlivnit latenci bota už při `peak`.
- Samotný `load.pids` nezajistí zastavení potomků při pádu monitoru. Ukončení celé vlastní zátěže musí fungovat i v tomto případě.