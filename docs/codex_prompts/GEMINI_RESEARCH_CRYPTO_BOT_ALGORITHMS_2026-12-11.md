# Gemini: hloubkový výzkum algoritmů krypto botů a jak je zapojit (2026-12-11)

Česky, ~2 500–3 500 slov. **Pozn.: živé vyhledávání Google je na našem klíči nedostupné (kvóta) – odpovídej z vlastních znalostí; každý zdroj uveď co nejpřesněji (autoři, název, rok, místo publikace) a označ `NEOVĚŘENO`; tvrzení a zdroje pak ověří Codex s webovým vyhledáváním.** Pokud bys vyhledávat mohl, použij ho důkladně (více dotazů, anglicky i jinak): akademické práce (SSRN, arXiv, Journal of Financial Economics apod.), open-source boty (Freqtrade, Hummingbot, Jesse, NautilusTrader, Lean…), veřejné výsledky a post-mortemy. Ke každému tvrzení o výkonnosti uveď zdroj a rok; odliš **doložený čistý edge po nákladech** od marketingu/backtestů bez nákladů. Co nelze doložit, označ `NEJISTE`.

## Náš kontext (stručně)
- PAPER bot (bez reálných peněz), Binance USDⓈ-M perpetual futures, 7 likvidních symbolů (BTC, ETH, SOL, …), Python, 1 server.
- Teď: krátké obchody 4–15 min z technických signálů (trend, volatility breakout, mean reversion). Výsledek −7,4 bps/obchod: hrubý zisk +1,5 bps vs náklady ~9 bps (taker poplatky + skluz). Win rate 30 %. Výstupy (TP/SL) jsme testovali – nepomohou; chybí edge před vstupem.
- Data, která máme: uzavřené obchody s MFE/MAE a kontextem; 1m svíčky; od 2026-11-30 vlastní záznam order booku depth20 + likvidací; historie Binance Vision (klines, funding, případně aggTrades); predikce experimentální spiking-neural sítě (Stonkfly).
- Plánujeme: offline test cross-sectional/time-series momenta (1h/4h/1d), test order book/likvidace ~2027-01-11.
- Pravidla: nejdřív offline test s preregistrací (kauzálně, mimo vzorek, s náklady), až pak PAPER; žádné REAL obchodování.

## Otázky
1. `PREHLED_ALGORITMU`: rodiny algoritmů, které krypto boty skutečně používají (např. market making / Avellaneda-Stoikov, funding/basis carry a cash-and-carry, cross-exchange a triangulární arbitráž, statistická arbitráž/párové obchody, time-series a cross-sectional momentum, mean reversion, order-flow imbalance / mikrostrukturální signály, liquidation cascade, grid/DCA, ML (gradient boosting, LSTM/transformery, RL), sentiment/on-chain). U každé: jak funguje, typický horizont, potřebná data/infrastruktura (latence, kapitál, maker vs taker), **doložený edge po nákladech v letech 2023–2026** a zda se zmenšuje.
2. `CO_SEDI_NA_NAS`: které 3–5 rodin jsou realistické pro nás (1 server, retail latence, Binance futures, taker ~4–5 bps/strana, maker ~0–2 bps) a proč; které jsou pro nás nedosažitelné (HFT arbitráž apod.).
3. `JAK_ZAPOJIT`: pro každou vybranou rodinu konkrétní plán integrace do našeho pipeline: jaký signál/feature spočítat, z jakých našich dat, jak offline otestovat (walk-forward, OOS, náklady, blokový bootstrap), kritérium GO/STOP, jak pak zapojit do PAPER (nový zdroj signálu vedle stávajících, kontrolní rameno). Upozorni na typické chyby (look-ahead, survivorship, přeučení, funding v backtestu, skluz).
4. `FUNDING_A_CARRY`: zvlášť rozeber funding-rate strategie na perpetual futures (delta-neutrální carry, extrémy fundingu jako kontrariánský signál) – výnosy, rizika, co lze testovat jen s Binance Vision daty.
5. `OPEN_SOURCE`: které open-source projekty/knihovny stojí za převzetí myšlenek nebo kódu (licence!), co z nich konkrétně.
6. `PORADI`: seřazený plán 1–5 experimentů podle očekávané hodnoty / pracnosti.

Na konci sekce `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky).
