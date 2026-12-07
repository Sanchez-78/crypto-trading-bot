# Codex decision — phase 3c E2 inputs, baseline, order

- Date: 2026-12-07
- Tokens: 31 064
- Verdict: INPUTS_DECIDED

---

INPUTS_DECIDED

1. **Vstup přehrávky — (b).** Pořídit 40 minut spot `bookTicker` pro stejné symboly jako bot. Použít samostatný proces s limity podle 3c, pouze čtecí WS a zápis do testovacího prostoru. U každé zprávy zachovat symbol, pořadí příjmu a monotónní čas příjmu. Pro ×1 použít prvních 10 minut souvislého záznamu, pro ×3 prvních 30 minut. Běhy s vypnutým a zapnutým příznakem musí dostat totožný vstup. Futures `depth20` měří jiný trh i proud, proto jej jako náhradu zamítám.

2. **Základna — živé sledování ano, deset minut nestačí.** Při přibližně deseti rozestupech vychází empirický p99 metodou nejbližšího pořadí jako maximum. Před spuštěním sběrače sledovat `journalctl -f` až do získání alespoň 100 úplných po sobě jdoucích rozestupů `[P0_8_PLUS_LIVE] tick complete` při stejné identitě služby. Zahrnout i přirozené mezery kolem 120 s. Základní p99 zmrazit před zátěží. Sledování vést souvisle přes sběr i E2. Jakmile čas od poslední značky překročí 2× základní p99, ihned zastavit vlastní zátěžové procesy. Na další značku nečekat. Výpadek sledování před zátěží vyžaduje novou základnu, během E2 znamená `E2_FAIL`.

3. **Pořadí — nejprve E4.** Produkční sběr a E2 povolit až po `E4_PASS` pro kontrolovaný stav serveru. Při `FAIL`, `NOT_VERIFIED` nebo chybějícím výsledku E4 uzavřít E2 jako `NOT_RUN`.