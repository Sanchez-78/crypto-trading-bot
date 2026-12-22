**a) Pořadí kroků P0→P1**
Souhlasím. Rozšíření lokálního logu kandidátů (1) a offline párování `signal_id→trade_id→close` proti SQLite (2) jsou nutný základ před shadow srovnáním bran (3), jinak hrozí výběrové zkreslení a nesoulad PnL. Krok 3 musí mít `shadow_only=true`, `can_affect_admission=false` a 0 zápisů do Firestore.

**b) Nejzávažnější chyby před P1**
1. **Firestore 8,3k/10k zápisů + přepis close opožděným openem:** Nejvyšší provozní riziko. Při 90% zaplnění interní kvóty (9k/10k) jakýkoli růst objemu či opakování outboxu strop prolomí a zkazí stav V5. Před navýšením objemu doplnit ochranu pořadí projekcí a po ověření kompatibility nasazeného Android klienta (`NEJISTE`) zpomalit `readiness`/`quota` na 60 s.
2. **Neúčtovaný funding v PAPER a chyba `required_move_pct` (2 300 místo 23 bps):** Funding přímo ovlivní krok 3 na 60/240 min; opravit v cost enginu P1 (kroky 1–2 neblokuje). Chybu 2 300 bps opravit před P1 (dopad mimo logy V5 je z příloh `NEJISTE`).
3. **Chybějící 300s strop `C_WEAK_EV_TRAIN`:** Aktivní využití bucketu v P0.8+ je z příloh `NEJISTE`; pokud platí, vynutit v brokerovi před P1.

**c) Smysl P1–P4 vs. baseline**
Baseline (`n=2 455`, −7,47 bps, WR 35 %, PF 0,48; `HARD_STOP_VOLATILITY` 495× −36,38 bps) potvrzuje předchozí nález: současné krátké signály (medián držení 441 s) mají hrubou hranu ~+1,5 bps proti ~9 bps nákladů a `NO_EXIT_FIX` vyloučil záchranu laděním výstupů. Samotný nákladový filtr P1 ani úprava stopů na dnešních vstupech WR>50 % a P/L>0 nepřinese (nebo zničí objem).
P1–P4 má smysl **jen jako shadow/offline výzkum nových signálů a delších horizontů (60–240 min)** – prioritně H6 (order-flow/recorder), H2 (momentum po dořešení dat) a H7 (mean reversion 1–4 h) – kde hrubý pohyb dokáže překonat náklady. Stávající PAPER nechat běžet naplno pro data a test Stonkfly (~2027-01-03).

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
- Souhlas s pořadím P0→P1; před dalším objemem opravit pořadí open/close ve V5 a snížit periodické Firestore zápisy (8,3k/10k).
- Funding a `required_move_pct` (23 vs 2300 bps) opravit před krokem 3 P1; 300s strop `C_WEAK_EV_TRAIN` ověřit (`NEJISTE`) a případně vynutit.
- P1–P4 vést v shadow/offline na delší horizonty (60–240 min) a nové zdroje signálu; stávající krátký PAPER neomezovat.