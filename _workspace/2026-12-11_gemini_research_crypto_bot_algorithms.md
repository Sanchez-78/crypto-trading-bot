**Metodická poznámka předem:** Živé vyhledávání je nedostupné; veškeré literární odkazy, licence a historické výkonnostní údaje vycházejí z interních znalostí a jsou označeny `NEOVĚŘENO` k následné verifikaci Codexem. Kde nejsou pro období 2023–2026 k dispozici doložitelná čistá čísla po nákladech (retail vs. institucionální desk), je to explicitně označeno `NEJISTE`.

Váš dosavadní výsledek (+1,5 bps hrubého zisku vs. ~9 bps nákladů = −7,4 bps čistého na obchod při horizontu 4–15 min) přesně ilustruje základní bariéru krypto trhů: na krátkých horizontech s taker exekucí požírá poplatek a skluz prakticky veškerý technický signál. Úprava TP/SL tento strukturální deficit nevyřeší, protože snižuje či mění tvar distribuce výnosů, ale nezvyšuje hrubou očekávanou hodnotu před vstupem nad nákladovou bariéru.

---

## 1. PREHLED_ALGORITMU

### 1.1 Market making (Avellaneda-Stoikov, Guéant-Lehalle-Fernandez-Tapia)
- **Princip:** Oboustranné kotování limitních příkazů kolem odhadnuté férové ceny (micro-price) se skewingem podle aktuální zásoby (inventory) a odhadnuté volatility (Avellaneda & Stoikov, *Quantitative Finance*, 2008 `NEOVĚŘENO`; Guéant et al., *Mathematics and Financial Economics*, 2013 `NEOVĚŘENO`). Zisk plyne ze zachycení spreadu a případných maker slev, ztráta z nepříznivé selekce (adverse selection) při trendovém pohybu.
- **Horizont a infrastruktura:** Milisekundy až minuty; nutná nízká latence (kolokace v Tokiu/AWS ap-northeast-1 pro Binance `NEOVĚŘENO`), L2/L3 order book stream, prioritně **maker** příkazy, vysoký obrat pro dosažení VIP maker poplatků (0 až záporné bps).
- **Edge 2023–2026:** U profesionálních firem (Wintermute, GSR, Jump apod.) kladný, ale silně zkoncentrovaný do VIP0-nízkých/VIP9 tierů a kolokace `NEJISTE`. Na úrovni retail VIP0 (maker 2 bps na Binance USDⓈ-M `NEOVĚŘENO`) je čistý market making na likvidních párech (BTC/ETH/SOL) téměř nedosažitelný, protože spread je často 0,1–1 bps a adverse selection poplatek převýší `NEOVĚŘENO`/`NEJISTE`. Edge na top párech dlouhodobě klesá v důsledku komprese spreadů a růstu konkurence HFT firem.

### 1.2 Funding / basis carry a cash-and-carry
- **Princip:** Využití rozdílu mezi cenou perpetual futures a spotem (nebo mezi různými burzami/maturitami). Klasický cash-and-carry drží long spot a short perpetual (při kladném fundingu inkasuje funding každých 8 h na Binance `NEOVĚŘENO`). Detailní rozbor v sekci 4.
- **Horizont a infrastruktura:** Dny až měsíce; nízké nároky na latenci (stačí sekundy/minuty), střední až vysoký kapitál kvůli marginu na dvou nohách; exekuce ideálně **maker** při vstupu/rebalancování.
- **Edge 2023–2026:** Doložený kladný výnos v býčích fázích 2023–2024 (např. veřejné reporty protokolu Ethena či srovnávací práce Schmeling, Schrimpf & Todorov o „crypto carry“, SSRN/BIS 2023–2024 `NEOVĚŘENO`), kde anualizované výnosy v maximech přesahovaly 10–25 % p.a., v klidných či medvědích obdobích však klesají k 0–5 % p.a. nebo do záporu `NEJISTE`. S přílivem institucionálního kapitálu (ETF, Ethena, hedge fondy) se čistý carry edge mezi lety 2024–2026 zmenšuje a komprimuje směrem k bezrizikové dolarové sazbě plus likviditní prémie `NEJISTE`.

### 1.3 Cross-exchange a triangulární arbitráž
- **Princip:** Okamžité využití cenové neefektivity téhož aktiva mezi dvěma burzami (cross-exchange) nebo trojice měnových párů na jedné burze (triangulární).
- **Horizont a infrastruktura:** Sub-sekundové až sekundové; kritická latence, simultánní **taker** exekuce nebo kapitál předem rozložený na obou burzách, VIP fee tiery.
- **Edge 2023–2026:** Makarov & Schoar (*Journal of Financial Economics*, 2020 `NEOVĚŘENO`) zdokumentovali vysoké prémie v letech 2017–2018 a jejich rychlý pokles. Na hlavních burzách (Binance, Bybit, OKX) pro BTC/ETH/SOL je dnes na likvidních párech čistý edge pro retail nulový až záporný kvůli taker poplatkům (8–10 bps RT) a rychlosti specializovaných arb botů `NEJISTE`. Zůstává pouze u obskurních altcoinů, DEX/CEX přechodů (s rizikem MEV a gas poplatků) nebo kapitálových bariér typu „Kimchi premium“ `NEOVĚŘENO`/`NEJISTE`.

### 1.4 Statistická arbitráž / párové obchody (Stat-Arb)
- **Princip:** Kointegrace nebo dočasná divergence mezi silně korelovanými aktivy (např. ETH/BTC, SOL/AVAX, L1 koše), obchodování návratu spreadu ke střední hodnotě (Gatev, Goetzmann & Rouwenhorst, *RFS*, 2006 `NEOVĚŘENO`). V kryptu se často používá PCA / faktorová neutralizace prvního faktoru (BTC/tržní beta).
- **Horizont a infrastruktura:** Hodiny až dny; nízká až střední latence, 1m–1h svíčky, kombinace **maker/taker** (u dvou noh je taker oboustranně drahý: ~18–20 bps za kompletní round-trip páru).
- **Edge 2023–2026:** Akademicky i prakticky je známý problém strukturálních zlomů v kointegraci kryptoměn (tokenomika, výpadky sítí, odlišné narativy). Čistý edge u jednoduchých dvojic na minutových grafech vymizel po započtení 2× taker poplatků; přežívá na denních/4h košových (multi-factor) strategiích s přísnou kontrolou obratu a volatility `NEJISTE`. Edge klesá na jednoduchých párech (ETH/BTC), stabilnější je u širších košů altcoinů (což ale vyžaduje >7 symbolů).

### 1.5 Time-series a cross-sectional momentum
- **Princip:** *Time-series momentum (TSMOM)* nakupuje aktiva s kladným minulým výnosem a shortuje se záporným (Moskowitz, Ooi & Pedersen, *JFE*, 2012 `NEOVĚŘENO`). *Cross-sectional momentum (CSMOM)* řadí aktiva podle relativní síly za lookback okno a jde long top decil/tercil vs. short bottom decil/tercil (Jegadeesh & Titman, *JF*, 1993 `NEOVĚŘENO`; v kryptu Liu, Tsyvinski & Wu, *JF*, 2022 `NEOVĚŘENO`).
- **Horizont a infrastruktura:** 4 hodiny až několik týdnů (krátkodobé v kryptu 1–7 dní, akademicky často 1–4 týdny `NEOVĚŘENO`); nízká citlivost na latenci, OHLCV + funding data, snese i **taker** exekuci, protože průměrný hrubý pohyb je desítky až stovky bps.
- **Edge 2023–2026:** Liu et al. (2022) `NEOVĚŘENO` ukázali silný třífaktorový model (trh, velikost, momentum) pro data do roku 2020. Novější studie a kvantitativní reporty naznačují, že čisté momentum v kryptu má v 2023–2025 stále kladný, avšak výrazně volatilnější a více „crash-prone“ profil (momentum crashes při obratech trhu) a vyžaduje volatilitní škálování a omezení krátkého konce (krátké horizonty <1h často vykazují spíše krátkodobý obrat/šum než momentum) `NEJISTE`.

### 1.6 Mean reversion (návrat ke střední hodnotě)
- **Princip:** Sázení na přestřelení ceny (RSI, Bollinger Bands, Z-score odchylky od VWAP/EMA) a následný návrat k rovnováze, často po likviditních šocích.
- **Horizont a infrastruktura:** Minuty až dny; u krátkých horizontů (4–15 min) vyžaduje extrémně selektivní vstup a ideálně **maker** limitní příkazy za úrovněmi likvidity, jinak náklady zničí edge.
- **Edge 2023–2026:** Na standardních technických indikátorech (RSI/BB na 1m–15m svíčkách) s taker exekucí je čistý edge v 2023–2026 konzistentně záporný – přesně v souladu s vaším pozorováním (−7,4 bps) `NEJISTE`. Mean reversion zůstává ziskové pouze buď jako poskytování likvidity po extrémních šocích (velké odchylky >3σ nebo po kaskádách likvidací), nebo na širším průřezu aktiv (krátkodobá reverze na denních výnosech altcoinů po započtení likvidity `NEOVĚŘENO`/`NEJISTE`).

### 1.7 Order-flow imbalance (OFI) a mikrostrukturální signály
- **Princip:** Využití nerovnováhy v limit order booku a agresivních tržních příkazech: OFI (Cont, Kukanov & Stoikov, *Journal of Financial Econometrics*, 2014 `NEOVĚŘENO`), VPIN (Easley, López de Prado & O'Hara, *RFS*, 2012 `NEOVĚŘENO`), micro-price, trade-to-book ratio, CVD (Cumulative Volume Delta).
- **Horizont a infrastruktura:** Desítky milisekund až jednotky minut; vyžaduje L2/L3 tick-by-tick order book a aggTrades data; pro realizaci většiny předpovězeného pohybu (často 1–5 bps) je nutná nízká latence a buď pasivní **maker** umístění před frontou, nebo extrémní práh signálu pro **taker**.
- **Edge 2023–2026:** Silná prediktivní síla pro směr ceny v horizontu 100 ms–10 s je v akademické literatuře (včetně krypto derivátů) dobře doložena `NEOVĚŘENO`, ale v čisté podobě po poplatcích (9 bps taker RT) je na likvidních párech pro retail nedosažitelná `NEJISTE`. Jako *filtr vstupu* (zabránění vstupu proti zdi či silnému toku) nebo pro načasování maker limitního příkazu na horizontu 5–30 min však mikrostruktura prokazatelně snižuje skluz a adverse selection `NEOVĚŘENO`.

### 1.8 Liquidation cascade (likvidační kaskády)
- **Princip:** Využití vynucených market příkazů při likvidaci napákovaných pozic na perpetual futures. Lze obchodovat dvěma způsoby: (a) momentum během začátku kaskády (obtížné bez sub-sekundové rychlosti), (b) kontrariánský vstup na konci/vyčerpání kaskády („catching the liquidation wick“), kdy nucený prodej dočasně stlačí cenu hluboko pod spotový index.
- **Horizont a infrastruktura:** Sekundy až 1–2 hodiny (u vyčerpání kaskády typicky 15 min – 2 h); vyžaduje real-time stream likvidací (`forceOrder` na Binance), mark/index price, OI a order book hloubku; exekuce kombinovaná (pasivní limitní vrstvy pod trhem nebo taker potvrzení po odeznění špičky).
- **Edge 2023–2026:** Po změně API Binance (agregace/omezení frekvence veřejného `forceOrder` streamu v minulých letech `NEOVĚŘENO`) klesla přesnost jednotlivých likvidačních tiků, nicméně samotný jev nuceného prodeje pod indexovou cenu zůstává strukturálním zdrojem neefektivity na pákových trzích `NEJISTE`. Vzhledem k řídkosti velkých kaskád (jednotky až desítky událostí měsíčně) není edge vysycen tak jako u minutových svíček, ale má vysokou varianci a vyžaduje přísný risk management (ne vždy kaskáda skončí na první vlně).

### 1.9 Grid / DCA (Martingale-like) strategie
- **Princip:** Pokládání mřížky limitních nákupních a prodejních příkazů v předem daném cenovém pásmu (Grid) nebo postupné dokupování při poklesu pro snížení průměrné vstupní ceny (DCA).
- **Horizont a infrastruktura:** Hodiny až týdny; minimální nároky na latenci, typicky **maker** příkazy, vysoký požadavek na volný kolaterál.
- **Edge 2023–2026:** Zásadní rozdíl mezi marketingem (komerční boti jako Pionex/3Commas `NEOVĚŘENO` prezentující 80–95 % win rate) a realitou: Grid a neomezené DCA nevytvářejí statistický edge, pouze transformují distribuci výnosů do strategie „short volatility / short gamma“ – sbíráte malé zisky v bočním trhu (po odečtení maker poplatků 4 bps RT často jen pár desítek bps) za cenu katastrofické ztráty (tail risk / likvidace) při silném trendu bez návratu `NEJISTE`. Bez vlastního prediktivního signálu směru či režimu volatility je čistý dlouhodobý edge po nákladech nulový až záporný `NEJISTE`.

### 1.10 Strojové učení (GBDT, LSTM/Transformery, RL)
- **Princip:** Gradient boosting (LightGBM, CatBoost, XGBoost) na tabulkových technických/mikrostrukturálních/funding příznacích; sekvenční modely (LSTM, Temporal Fusion Transformer) na surových řadách; Reinforcement Learning (PPO, DQN) pro přímou optimalizaci pozice a nákladů.
- **Horizont a infrastruktura:** Minuty až dny; vyžaduje přísnou feature pipeline bez look-ahead chyby, dostatečně dlouhou historii (min. roky dat pro vyšší timeframe, měsíce pro L2).
- **Edge 2023–2026:** Literatura (např. López de Prado, *Advances in Financial Machine Learning*, 2018 `NEOVĚŘENO`; četné arXiv benchmarky krypto predikcí 2022–2025 `NEOVĚŘENO`) ukazuje, že samotné hluboké sítě na cenových svíčkách masivně přeučují šum a v přísném OOS po poplatcích selhávají. Naopak **GBDT (LightGBM) jako meta-model (meta-labeling)** kombinující ekonomicky podložené signály (funding, momentum, volatilitní režim, mikrostruktura) dosahuje stabilnějšího OOS zlepšení než end-to-end hluboké sítě `NEJISTE`. RL má vysokou nestabilitu v nestacionárním prostředí a nízkou reprodukovatelnost.

### 1.11 Sentiment a on-chain signály
- **Princip:** Zpracování textových dat (X/Twitter, zprávy, LLM sentiment, Reddit) nebo metrik z blockchainu (přílivy na burzy – exchange inflows, velrybí peněženky, SOPR, MVRV, změny stablecoinové nabídky).
- **Horizont a infrastruktura:** Hodiny až měsíce (krátkodobé zpravodajské šoky v sekundách vyžadují placené news-feeds a HFT reakci); pro on-chain placené API (Glassnode, CryptoQuant, Nansen `NEOVĚŘENO`) nebo vlastní nody.
- **Edge 2023–2026:** Veřejně dostupný sociální sentiment má vysoký poměr šumu a po nástupu botů i riziko manipulace. On-chain metriky (např. exchange netflow) vykazují v makro horizontech (týdny–měsíce) určitou informační hodnotu, ale od roku 2024 část toků přešla do spotových ETF a OTC vypořádání mimo přímý on-chain dohled burzovních peněženek `NEJISTE`. Bez drahých datových feedů je tento směr pro váš současný setup méně praktický.

---

## 2. CO_SEDI_NA_NAS

Váš profil je jasně definován: **1 server (retail latence)**, **Binance USDⓈ-M perpetual futures**, **7 likvidních symbolů** (BTC, ETH, SOL, …), **taker ~4–5 bps/strana (8–10 bps RT)**, **maker ~0–2 bps/strana (0–4 bps RT)**, a k dispozici máte vlastní záznam **depth20 + likvidace od 2026-11-30**, **1m svíčky**, **Binance Vision (klines, funding, aggTrades)** a výstupy **Stonkfly SNN**.

### Realistické rodiny (4 nejlepší volby):

1. **Time-series a cross-sectional momentum na vyšších timeframech (4h / 1d, případně 1h)**
   - *Proč sedí:* Snižuje frekvenci obchodování a zvyšuje průměrný hrubý zisk na obchod na desítky až stovky bps, čímž klesá podíl nákladů z >100 % (váš současný stav) na 10–25 %. Nevyžaduje nízkou latenci. Lze okamžitě otestovat na několikaleté historii Binance Vision (survivorship-free seznam párů lze aspoň částečně rekonstruovat přes historické páry na Binance Vision, byť u 7 hlavních likvidních symbolů musíme výslovně ohlídat selection bias).
2. **Funding-rate a basis signály (jako směrový/kontrariánský/režimový filtr na perpetuals; a výhledově delta-neutrální carry při přidání spot nohy)**
   - *Proč sedí:* Funding je nativní mechanismus USDⓈ-M perpetuals s nulovou potřebou sub-sekundové latence. Extrémní kladný či záporný funding a odchylka `mark/index` ceny měří přeplněnost páky (crowded positioning) a lze je kombinovat s momentem nebo mean reversion na 1h–1d horizontu. Data jsou kompletně na Binance Vision.
3. **Vyčerpání likvidačních kaskád + depth20/OFI jako exekuční a vstupní filtr (od ~2027-01-11)**
   - *Proč sedí:* Nejde o HFT souboj o každý tik, ale o detekci makro-mikrostrukturálních anomálií (náhlá vlna likvidací + silná odchylka od index price + následná absorpce v depth20). Průměrný odraz po velké kaskádě má dostatečný rozsah (20–80+ bps) na překonání poplatků, zvláště pokud vstoupíte pasivně maker příkazem.
4. **GBDT Meta-labeling (LightGBM) nad čistými ekonomickými příznaky (včetně Stonkfly SNN jako jednoho z vstupů)**
   - *Proč sedí:* Místo hledání surové predikce ceny přes neuronovou síť na 1m šumu vezmete jednoduché signály (momentum, funding extrémy, volatilitní režim, mikrostruktura) a necháte lehký regulovaný model rozhodnout *zda vstoupit a s jakou velikostí* (meta-labeling podle López de Prada `NEOVĚŘENO`), aby očekávaný hrubý pohyb překročil poplatky + skluz.

### Nedosažitelné rodiny (nedoporučuji):
- **Čistý high-frequency market making a triangulární/cross-exchange arbitráž:** Prohráváte latencí, VIP fee tierem (platíte 2 bps maker / 4–5 bps taker, zatímco konkurenti mají 0 nebo záporný maker) i absencí L3 kolokace.
- **Krátkodobý scalping (1m–15m) z technických indikátorů s taker exekucí:** Matematicky ztrátové pro tento nákladový profil.
- **Klasický Stat-Arb na 7 symbolech:** 7 vysoce korelovaných velkých aktiv je příliš malý vesmír pro robustní faktorově neutrální long-short koše a dvojnásobné taker poplatky (16–20 bps na pár) zničí většinu krátkodobých odchylek.

---

## 3. JAK_ZAPOJIT

Pro každou vybranou rodinu je nutný jednotný kauzální testovací rámec před zapojením do PAPER režimu.

### 3.1 Time-series & Cross-sectional Momentum (4h / 1d)
- **Signál a features:**
  - *TSMOM:* Normalizovaný log-výnos za okna $L \in \{12\text{h}, 24\text{h}, 72\text{h}, 7\text{d}\}$ dělený realizovanou EWMA volatilitou $\sigma_t$ (volatilně škálovaná pozice, např. signál $\text{clip}(r_{t-L:t} / (\sigma_t \sqrt{L}), -2, 2)$). Kombinace s trend filtrem (např. cena vs. 20d Donchian nebo EMA křížení) a volatilitním režimem.
  - *CSMOM (na 7 symbolech):* Z-score výnosu aktiva minus průměrný výnos koše všech 7 symbolů za poslední 24h / 72h / 7d (tržně neutrální rank: long top 2, short bottom 2, nebo vážení dle odchylky od průměru).
- **Data:** Historické 1h/4h/1d `klines` + `fundingRate` z Binance Vision (ideálně alespoň 2021–2026 pro zahrnutí býčího, medvědího i bočního trhu).
- **Offline test:**
  - Walk-forward validace s rozšiřujícím se nebo klouzavým oknem (např. 12 měsíců in-sample pro fixaci hyperparametrů z úzké mřížky, 3 měsíce OOS, krok 3 měsíce).
  - Realistické náklady: 5 bps taker + 1–2 bps odhadnutý skluz za stranu (12–14 bps RT), plus **přesné započtení historických 8h plateb fundingu** během držení pozice!
  - Blokový / stacionární bootstrap výnosů OOS equity křivky (Politis & Romano, 1994 `NEOVĚŘENO`, průměrná délka bloku např. 5–10 dní pro zachování autokorelace).
- **GO / STOP kritérium:**
  - OOS Sharpe ratio po nákladech a fundingu $\ge 1{,}0$ (nebo Sortino $\ge 1{,}3$) na celé OOS sérii;
  - 95% dolní mez stacionárního bootstrapu pro průměrný čistý výnos $> 0$ (ideálně p-hodnota $< 0{,}05$ i po korekci na počet testovaných variant – Deflated Sharpe Ratio, Bailey & López de Prado, 2014 `NEOVĚŘENO`);
  - Průměrný čistý výnos na obchod (net expectancy) $\ge +15\text{ bps}$ (rezerva proti reálnému skluzu);
  - Kladný výnos alespoň ve 60 % čtvrtletních OOS bloků.
- **Zapojení do PAPER:** Nový nezávislý modul `strategy_momentum_htf` běžící na uzavření 4h svíčky (s vlastním `strategy_id`, odděleným účetnictvím pozic a rizikovým limitem). Stávající 4–15m bot buď běží paralelně jako kontrolní/srovnávací rameno s minimální alokací, nebo je odděleně logován, aby nedošlo ke kolizi pozic na stejném symbolu (nutná virtuální sub-account logika v PAPER ledgeru!).

### 3.2 Funding & Basis režimové a kontrariánské signály
- **Signál a features:**
  - `funding_zscore`: Rolling Z-score 8h funding rate za posledních 30 dní (90 period) pro daný symbol.
  - `basis_bps`: $(\text{MarkPrice} - \text{IndexPrice}) / \text{IndexPrice} \times 10\,000$ z `markPriceKlines` a `indexPriceKlines` (nebo `premiumIndexKlines`).
  - *Signál 1 (filtr pro momentum):* Nevstupuj do longu při `funding_zscore > +2.5` (riziko long squeeze) a nevstupuj do shortu při `funding_zscore < -2.0` (riziko short squeeze), případně zmenši pozici o 50 %.
  - *Signál 2 (samostatný kontrariánský signál):* Při extrémním fundingu (`|z| > 2.5`) + ztrátě krátkodobého momenta (např. cena pod 4h EMA při kladném fundingu) otevři protitrendový obchod cílující na vyčištění páky (horizont 8–48 h).
- **Data:** Binance Vision (`fundingRate`, `premiumIndexKlines`, `klines`).
- **Offline test:** Stejný walk-forward rámec jako u 3.1; zvlášť sledovat **marginální přínos** (ablation study: momentum samotné vs. momentum + funding filtr) a v kontrariánské větvi kontrolovat čistý zisk po započtení toho, zda inkasujete či platíte funding v 00:00 / 08:00 / 16:00 UTC.
- **GO / STOP kritérium:** Pro filtr: zlepšení OOS Sharpe alespoň o $+0{,}15$ nebo snížení Max Drawdownu o $\ge 15\ \%$ bez snížení celkového čistého zisku. Pro samostatný signál: min. 30–50 OOS obchodů za testované období, net expectancy $\ge +15\text{ bps}$, bootstrap CI dolní mez $> 0$.
- **Zapojení do PAPER:** Jako samostatný režimový filtr do HTF momenta + nezávislé rameno `strategy_funding_extreme` pro sběr živých PAPER statistik.

### 3.3 Likvidační kaskády + Depth20 OFI (po 2027-01-11)
- **Signál a features (striktně kauzálně z vašich logů od 2026-11-30):**
  - `liq_imbalance_w`: Čistý objem likvidací (long likvidace minus short likvidace) za klouzavé okno $w \in \{30\text{s}, 2\text{min}, 5\text{min}\}$ normalizovaný mediánem hodinového objemu.
  - `depth_ofi_L5`: Klasický OFI přes prvních 5–10 hladin vašich snapshotů `depth20` (změna bid size minus změna ask size podmíněná pohybem best bid/ask podle Cont et al., 2014 `NEOVĚŘENO`).
  - `book_asymmetry`: Poměr kumulované hloubky bid vs. ask v pásmu $\pm 20\text{ bps}$ kolem mid-price.
  - *Logika signálu (vyčerpání kaskády):* Detekce velké jednosměrné kaskády (např. $\text{liq\_volume} > 99.\text{ percentil}$) + následné zpomalení tempa likvidací + pozitivní `depth_ofi_L5` (návrat pasivní poptávky po výprodeji).
- **Data:** Váš vlastní záznam `depth20 + likvidace` (k 2027-01-11 budete mít ~6 týdnů dat = ~42 dní, což je pro vzácné kaskády jen základní vzorek!).
- **Offline test:** Vzhledem ke krátké historii (6 týdnů) nelze spoléhat na složité modely s mnoha parametry. Nutno použít přísně jednoduchou parametrizaci (max 2–3 prahy), **purged walk-forward** (např. první 3 týdny pro hrubou kalibraci prahů, druhé 3 týdny striktně slepé OOS) a simulaci exekuce z reálného `depth20` booku (pro taker okamžitý průchod bookem dle velikosti pozice; pro maker realistická fronta – bez záruky fillu, pokud se cena jen dotkne hladiny!).
- **GO / STOP kritérium:** Vzhledem k nízkému $N$ za 6 týdnů bude statistická síla omezená. GO do PAPER pouze pokud: $N_{\text{OOS}} \ge 15$ obchodů, hrubý zisk $\ge +25\text{ bps}$/obchod a čistý zisk po konzervativním taker skluzu (z `depth20`) $\ge +10\text{ bps}$/obchod; při nízkém $N$ brát PAPER fázi jen jako prodloužení sběru dat s nulovou váhou v produkčních metrikách.
- **Zapojení do PAPER:** Oddělené rameno `strategy_liq_exhaustion` a současně jako *exekuční modul* (neotevírat taker obchod jiných strategií v momentě, kdy je spread či `depth_ofi` extrémně proti nám).

### 3.4 Meta-labeling (LightGBM) + integrace Stonkfly SNN
- **Signál a features:** Místo toho, aby ML předpovídalo přímo směr ceny na každé svíčce, definuje se základní signál (např. 4h momentum nebo 15m/1h breakout/reversion) a LightGBM predikuje binární pravděpodobnost $P(\text{čistý zisk} > \text{náklady} + \text{rezerva})$ s použitím Triple-Barrier metody (López de Prado, 2018 `NEOVĚŘENO`). Vstupní features: volatilita, funding, `basis_bps`, hodinový/denní kontext a **predikce Stonkfly SNN** (jejich pravděpodobnost, entropie/jistota a stabilita v posledních $k$ krocích).
- **Data:** Spojená historie uzavřených obchodů + historické features (u Stonkfly SNN pozor: musí existovat historicky zaznamenané kauzální OOS predikce, nikoliv zpětně vyhodnocené na datech, na kterých se SNN trénovala!).
- **Offline test:** **Purged K-Fold Cross-Validation s embargo** (aby se nepřekrývaly labely napříč foldy) + finální zamčený walk-forward OOS test.
- **GO / STOP kritérium:** Model musí v OOS překonat jak náhodný výběr, tak samotný základní signál bez ML (měřeno přes OOS Sharpe a Precision-Recall AUC po započtení nákladů), a důležitost příznaku Stonkfly SNN se musí potvrdit v ablačním testu (s SNN vs. bez SNN). Jinak SNN do rozhodování nezapojovat.
- **Zapojení do PAPER:** Kontrolní A/B test – 50 % signálů prochází přes meta-model (práh $P > p^*$), 50 % prochází nefiltrováno jako kontrolní větev.

### Typické chyby a pasti v backtestu (kritické pro váš tým):
1. **Look-ahead bias:** Použití `close` svíčky pro rozhodnutí a současně pro fill za stejnou cenu; používání budoucích statistik pro normalizaci (Z-score přes celý dataset místo rolling/expanding okna); zpětné přepočítání predikcí Stonkfly SNN na datech z trénovacího okna.
2. **Survivorship & selection bias:** Máte jen 7 dnes likvidních symbolů (BTC, ETH, SOL…). Jejich historická výkonnost (zejména u SOL po roce 2021/2023) trpí výběrovým zkreslením přeživších vítězů! Testujte strategie také na širším historickém koši (např. top 20 k danému datu v minulosti) nebo explicitně penalizujte dlouhé pozice u altcoinů při vyhodnocování.
3. **Přeučení (multiple testing):** Pokud otestujete 500 kombinací oken a filtrů, nejlepší z nich bude mít v OOS falešný Sharpe i při čistém šumu. Veďte striktní registr všech spuštěných experimentů (včetně neúspěšných) a aplikujte Deflated Sharpe Ratio nebo White's Reality Check / Romano-Wolf korekci `NEOVĚŘENO`.
4. **Opomenutí fundingu a reálného skluzu:** Na 1–7denním horizontu může akumulovaný funding při jednostranné expozici tvořit 10–30 % výnosu či ztráty (při extrémech 0,05–0,1 % každých 8 h!). Dále u `depth20`: pokud simulujete maker limitní příkaz, nikdy nepředpokládejte fill jen při dotyku (`low <= limit_price`), ale vyžadujte průchod ceny skrz úroveň (`low < limit_price`) nebo modelujte pozici ve frontě.

---

## 4. FUNDING_A_CARRY

Perpetual futures nemají datum expirace; ukotvení ke spotové ceně zajišťuje **funding rate**, který se na Binance USDⓈ-M vypořádává typicky každých 8 hodin (u vybraných extrémně volatilních párů každé 4 hodiny) podle složky úrokového rozdílu (typicky +0,01 % za 8 h = ~10,95 % p.a. baseline) a prémia (`Premium Index`, tj. rozdíl mezi futures a spot/indexem, omezený kolem baseline „clamping“ pásmem ±0,05 % `NEOVĚŘENO`).

### Dvě odlišné podoby funding strategií:

1. **Delta-neutrální cash-and-carry (spot long + perp short):**
   - *Mechanika:* Koupíte 1 BTC na spotu (nebo v kolaterálu typu coin-margined / cross-margin) a shortujete 1 BTC na perpetual futures. Cenové riziko se vyruší, inkasujete funding (při kladné sazbě).
   - *Výnosy a komprese:* Historicky v letech 2020–2021 dosahovaly výnosy desítek procent p.a.; v období 2023–2024 se během růstových fází pohybovaly zhruba kolem 10–25 % p.a. (viz např. veřejné výnosy Ethena sUSDe či akademické analýzy Schmeling, Schrimpf & Todorov `NEOVĚŘENO`), v klidných fázích 2024–2026 klesají k jednotkám procent a v medvědích obdobích se mohou překlopit do záporu `NEJISTE`.
   - *Rizika:* (a) **Záporný funding** při panice – musíte buď platit sazbu, nebo pozici zavřít se ztrátou poplatků na dvou nohách (~10–18 bps RT pro otevření a zavření při taker, ~4–8 bps při maker); (b) **likvidace short nohy při prudkém růstu**, pokud spotový kapitál není přímo sdílen jako kolaterál (Portfolio Margin / Unified Account); (c) **basis widening** – při dočasném růstu prémia futures nad spot vykazujete nerealizovanou ztrátu (mark-to-market drawdown); (d) **ADL (Auto-Deleveraging)** v extrémní volatilitě, které vám může zlikvidovat jednu nohu a nechat vás odkryté směrem k trhu; (e) **riziko protistrany/burzy** (všechen kapitál držíte na jedné burze).
   - *Dopad na vás:* Protože váš současný bot umí jen Binance USDⓈ-M futures (jednu stranu bez spotové či coin-margined nohy), čistý delta-neutrální carry teď nemůžete spustit bez rozšíření infrastruktury o spotový účet/Portfolio Margin. Lze však uvažovat o **cross-symbol / funding-spread** párech (long aktivum se záporným/nízkým fundingem, short aktivum s vysokým fundingem – to ale nese značné bazické riziko rozchodu cen obou coinů!).

2. **Extrémy fundingu jako směrový / kontrariánský signál (čistě na futures):**
   - *Mechanika:* Místo inkasování 0,01–0,05 % za 8 h využíváte funding a `Premium Index` jako indikátor přeplněné páky. Když je funding vysoce kladný a cena přestává růst (ztráta momenta), dlouhé pozice nesou vysoký průběžný náklad držení (carry drag) a jsou náchylné ke kaskádovému výplachu směrem dolů. Naopak dlouhodobě záporný funding při stabilní či rostoucí ceně signalizuje „short squeeze“ potenciál.
   - *Co lze testovat čistě s daty Binance Vision:* Kompletně všechno potřebné! Binance Vision poskytuje historické CSV archivy `fundingRate` (přesné 8h/4h vyplacené sazby), `premiumIndexKlines`, `markPriceKlines`, `indexPriceKlines` a `klines` `NEOVĚŘENO`. Můžete tak přesně zrekonstruovat kauzální časovou řadu prémia před každým vypořádáním fundingu a simulovat jak čistou carry křivku (včetně odhadu vstupních/výstupních poplatků při přechodu přes nulovou sazbu), tak směrové/kontrariánské strategie na USDⓈ-M futures bez potřeby jakýchkoli externích placených dat. Pozor jen na rozdíl mezi **realizovaným** historickým fundingem v čase $t$ (vyúčtování) a **predikovaným** fundingem v průběhu 8h okna (ten je nutné spočítat kauzálně z průměru `premiumIndexKlines` od začátku aktuálního 8h okna do aktuální minuty, abyste se vyhnuli look-ahead chybě!).

---

## 5. OPEN_SOURCE

Přehled klíčových open-source projektů užitečných pro přejímání architektury či konkrétních komponent (licence nutné ověřit přes Codex, označuji `NEOVĚŘENO`):

1. **Freqtrade** (`GPL-3.0` `NEOVĚŘENO`)
   - *Co převzít:* Architektura oddělení strategie od exekuce, modul **FreqAI** (inspirace pro automatické průběžné přetrénování a správu rolling feature oken bez look-ahead chyby), řešení edge-case stavů u Binance Futures API (částečné filly, rate-limity, ochrana proti přepsání pozic).
   - *Pozor na licenci:* GPL-3.0 je copyleft – pokud přímo začleníte kód a produkt byste někdy distribuovali, musíte otevřít zdrojové kódy; pro interní výzkum/PAPER bota bez distribuce však nepředstavuje problém (a myšlenky/vzory můžete přepsat čistě).

2. **NautilusTrader** (`LGPL-3.0` `NEOVĚŘENO`)
   - *Co převzít:* Špičková event-driven architektura v Rustu/Cythonu s Python API, kde **tentýž kód strategie běží v backtestu nad L2 order bookem i v live/PAPER režimu**. Skvělý vzor pro váš plánovaný test `depth20` + likvidací (simulátor matching engine pro limitní příkazy).

3. **Hummingbot** (`Apache-2.0` `NEOVĚŘENO`)
   - *Co převzít:* Perp-connector logika pro Binance USDⓈ-M, řízení inventory a konkrétní implementace `Avellaneda-Stoikov` a cross-exchange/funding-rate arbitrážních šablon (zejména jak bezpečně řešit dvounouhovou exekuci a selhání jedné nohy, pokud byste někdy rozšiřovali na spot+perp carry). Permissivní licence umožňuje přímé převzetí kódu.

4. **hftbacktest** (`MIT` `NEOVĚŘENO`)
   - *Co převzít:* Specializovaný Python/Rust backtester pro ticková a L2 `depth` data, který explicitně modeluje **latenci feedu, latenci odeslání příkazu a pozici ve frontě (queue position)** v order booku. Pro váš lednový test `depth20` výrazně realističtější než naivní svíčkový backtest.

5. **QuantConnect Lean** (`Apache-2.0` `NEOVĚŘENO`) a **Jesse** (`MIT` `NEOVĚŘENO`)
   - *Co převzít:* Z **Lean** koncept „Universe Selection / Alpha / Portfolio Construction / Execution“ (čisté oddělení signálu od sizingu a exekuce, ideální pro vaše paralelní PAPER strategie). Z **Jesse** jednoduchý a přehledný návrh multi-timeframe výpočtu indikátorů bez look-ahead úniků.

6. **Microsoft Qlib** (`MIT` `NEOVĚŘENO`) / **VectorBT** (`Apache-2.0` pro open-source verzi `NEOVĚŘENO`)
   - *Co převzít:* Z **VectorBT** rychlé vektorizované testování mřížek pro HTF momentum a citlivostní mapy (s opatrností u exaktní simulace poplatků/fundingu, kterou je lepší finálně ověřit v event-driven smyčce). Z **Qlib** pipeline pro cross-sectional ranking a kontrolu data leakage v GBDT modelech.

---

## 6. PORADI

Doporučené pořadí 5 experimentů seřazené podle poměru **očekávaná hodnota / pracnost** (EV/Effort) a s ohledem na dostupnost dat:

1. **Experiment 1 (Nejvyšší priorita, hned): Offline test HTF Time-Series a Cross-Sectional Momenta (1h / 4h / 1d)**
   - *Proč první:* Data na Binance Vision máte okamžitě k dispozici (roky historie), implementace v Pythonu zabere dny, okamžitě adresuje hlavní problém (zvednutí hrubého edge na obchod vysoko nad ~9 bps nákladů). Bez přidání vnějších závislostí.
2. **Experiment 2 (Hned poté, nízká pracnost): Funding & Basis jako filtr a kontrariánský signál**
   - *Proč druhý:* Využívá stejnou infrastrukturu Binance Vision jako Experiment 1 (`fundingRate`, `premiumIndexKlines`). Jako ablační filtr k Experimentu 1 vyžaduje minimální práci navíc a řeší momentum crashes v přepákovaných fázích trhu.
3. **Experiment 3 (Po 2027-01-11, střední pracnost): Vyčerpání likvidačních kaskád + Depth20 OFI exekuční filtr**
   - *Proč třetí:* Teprve v lednu 2027 budete mít ~6 týdnů souvislých `depth20` + likvidačních dat. Nejprve otestujte mikrostrukturu jako *exekuční filtr* (o kolik bps sníží skluz u Experimentu 1 a 2), poté jako samostatný vzácný signál vyčerpání kaskády.
4. **Experiment 4 (Střední až vyšší pracnost): GBDT Meta-labeling + kauzální ablace Stonkfly SNN**
   - *Proč čtvrtý:* Má smysl teprve ve chvíli, kdy máte funkční základní ekonomické signály (Exp. 1–3) a čistě zalogované kauzální OOS predikce SNN. Meta-model pak filtruje obchody s nízkou očekávanou hodnotou a férově změří, zda Stonkfly přidává informační zisk nad jednoduché features.
5. **Experiment 5 (Nižší priorita / budoucí rozšíření): Delta-neutrální cash-and-carry (spot + perp) mimo současné omezení single-venue perp**
   - *Proč pátý:* Vyžaduje rozšíření architektury bota o spotový/margin účet, řešení dvounouhové exekuce a s ohledem na kompresi sazeb v 2024–2026 vyžaduje vyšší kapitálovou efektivitu (Unified Account), takže v poměru cena/výkon pro aktuální PAPER výzkum patří až za směrové HTF a mikrostrukturální experimenty.

---

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI
Krátký 4–15m taker scalping (−7,4 bps) nelze zachránit úpravou TP/SL; je nutný posun k vyšším hrubým pohybům (4h/1d TS a CS momentum + funding/basis z Binance Vision) před testem depth20/likvidací k 2027-01-11.
Všechny strategie musí projít preregistrovaným walk-forward OOS testem včetně přesných 8h plateb fundingu, odhadu skluzu, stacionárního bootstrapu a opravy na vícenásobné testování před vstupem do odděleného PAPER ramene.
Prioritní pořadí experimentů: (1) HTF momentum, (2) funding/basis filtr, (3) likvidace+depth20 jako exekuční filtr a signál vyčerpání, (4) LightGBM meta-labeling se Stonkfly ablací, (5) výhledově spot+perp carry.