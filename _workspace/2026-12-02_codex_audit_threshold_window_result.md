# Codex audit výsledku měřicího okna prahu (2026-12-02)

- Prompt: `docs/codex_prompts/CODEX_AUDIT_THRESHOLD_WINDOW_RESULT_2026-12-02.md`
- Výsledek: `_workspace/threshold_window_20261202/result.json` (SHA-256 d9923250…8533), report `_workspace/2026-12-02_threshold_window_result.md`
- Běh: `codex exec -s read-only`, 2026-12-02

---

**ACCEPT_RESULT** — Verdikt `KEEP_CURRENT` plyne ze schváleného pravidla rev. 3. Populace brány splnila minimum 1 000 obchodů a žádný z obou přísnějších řezů nesplnil podmínky pro doporučení. Pro PAPER doporučuji ponechat práh **−25 bps** a dát přednost žurnálu rozhodnutí a průběhu pozic.

### 1. Ověření rozhodnutí

SHA-256 pravidla, skriptu a testů odpovídají schválené revizi. Ověřený SHA-256 souboru `result.json` je `d9923250107c43b7afd738d99bba88b86da2c0184248f02d3ca0340f5a868533`. Čas `evaluated_at` odpovídá 2. 12. 2026 v 09:43:15 UTC, po předepsaném začátku vyhodnocení v 09:30 UTC. Audit vychází z uloženého výsledku a kódu. Údaj o jediném produkčním běhu s návratovým kódem 0 přebírám z provozního záznamu. [Schválení rev. 3](C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_codex_rereview_threshold_window_rule_r3.md:5) · [Provozní záznam](C:/Projects/CryptoMaster_srv/docs/OPERATING_STATE.md:254)

Populace brány **G = 2 007 ≥ 1 000**. Všechny obchody okna měly platnou predikci a prošly prahem −25 bps. Průměr G činil **−8,51 čistého bps na obchod**. [Výsledek okna](C:/Projects/CryptoMaster_srv/_workspace/threshold_window_20261202/result.json:179)

| Řez | Ponecháno | Nově vyřazeno | Rozhodnutí podle pravidla |
|---|---:|---:|---|
| −10 bps | 652 | 1 355 | Testovatelný. Jednostranné p = 0,06123 přesahuje první Holmovu hranici 0,025 / 2 = 0,0125. Hypotéza se nezamítá. |
| 0 bps | 98 | 1 909 | Netestovatelný, protože 98 < 100. V rodině zůstává s hodnotou `None`. Vypočtené p = 0,00875 se při rozhodnutí nepoužije. |

Holmova rodina má tedy stále dva členy. Žádný řez není způsobilý, což přesně odpovídá polím `verdict = KEEP_CURRENT`, `label = NO_CHANGE` a `recommended_cut = −25` v JSON. [Rozhodovací pravidlo](C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_threshold_window_decision_rule.md:51) · [Implementace](C:/Projects/CryptoMaster_srv/scripts/research/threshold_window_eval.py:239)

### 2. Výklad reportu

Report zachází s WR, p-hodnotou i P/L poctivě. WR **22,2 %** pro G, **27,8 %** pro řez −10 a **44,9 %** pro řez 0 popisuje pozorované obchody. Do rozhodnutí nevstupuje. U řezu 0 se p = 0,00875 vztahuje k rozdílu mezi ponechanými a vyřazenými obchody. Samotné ponechané obchody měly průměr **−0,60 bps**, 95% interval od **−7,38 do +4,85 bps** a souhrnný P/L **−0,044 USD**. Report kladný P/L netvrdí. [Tabulka a výklad řezů](C:/Projects/CryptoMaster_srv/_workspace/2026-12-02_threshold_window_result.md:34) · [Výsledek řezu 0](C:/Projects/CryptoMaster_srv/_workspace/threshold_window_20261202/result.json:130)

Doporučuji tři opravy formulací. Verdikt auditu neovlivňují.

- **Řádky 58–59.** „Žádný předem povolený řez prahu to nespraví“ a „signály nemají edge“ zobecňují výsledek za hranice okna. Přesnější znění je „V tomto okně měly G i obě ponechané skupiny záporný průměrný čistý výsledek. Pravidlo nedoporučilo zpřísnění a kladná očekávaná hodnota se neprokázala.“ [Report, ř. 58](C:/Projects/CryptoMaster_srv/_workspace/2026-12-02_threshold_window_result.md:58)
- **Řádky 46 a 65.** Dopad na počet vzorků lze uvést přesně pro pozorované období. „Řezu 0 odpovídalo 98 z 2 007 obchodů tohoto okna (4,88 %). Zbývajících 95,12 % leželo pod tímto prahem.“ Budoucí objem sběru je odhad. [Report, ř. 65](C:/Projects/CryptoMaster_srv/_workspace/2026-12-02_threshold_window_result.md:65)
- **Řádek 67.** Odkaz na čekající R6 je zastaralý. Aktuální návrh žurnálu má **revizi 8 a čeká na re-review R8**. [Report, ř. 67](C:/Projects/CryptoMaster_srv/_workspace/2026-12-02_threshold_window_result.md:67) · [Stav návrhu žurnálu](C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:3)

### 3. Doporučený další krok

**Ponechat −25 bps a vyčkat na data ze žurnálu.** Samostatné okno pro řez 0 nyní nedoporučuji. Ve smoke testu před T0 i v tomto okně měly obchody nad nulovým prahem menší průměrnou ztrátu než vyřazená skupina. V obou obdobích však jejich vlastní průměr zůstal záporný (**−4,02** a **−0,60 bps**). Ani dosažení 100 ponechaných obchodů by samo prokázalo pouze splnění podmínky velikosti vzorku. Test porovnává dvě skupiny, zatímco cílem PAPER je **WR > 50 % a P/L > 0**. [Smoke test před T0](C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_threshold_window_decision_rule.md:99) · [Pravidlo testu](C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_threshold_window_decision_rule.md:53)

Práh −25 zachová širší sběr obchodů. Žurnál po schválení a nasbírání dat umožní přímo testovat, zda údaje dostupné **před otevřením** pomáhají rozpoznat ztrátové vstupy. To je pro stanovený cíl vhodnější další otázka. [Návrh testu vstupního filtru](C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:452)