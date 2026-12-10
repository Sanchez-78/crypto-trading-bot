## ROZHODNUTÍ_A…E

1. **C — Prověřit jako první.** Zkreslená historie může ovlivnit správnost vstupu, pokud její odběratel skutečně mění rozhodnutí P0.8+. `StrategyWeights.update()` z historie počítá váhy a RDE ji načítá do šestihodinové cache. Ani jedno nedokládá použití vah při vstupu. Samotné `decide()` čte výsledky ze SQLite.
2. **A — Schválit pro odolnost a reprodukovatelnost.** Jeden dokument na obchod umožní doplnit opožděné zavření i ověřit konkrétní `trade_id`. Kopie rozhodování nezrychlí. Úplná záloha SQLite a epochy zůstává nutná, protože frekvenční rozpočet používá také `paper_close_journal` a otevřené pozice.
3. **B — Schválit pro dohled a důkaznost.** Má ukázat, který nový výsledek živé učení skutečně přečetlo a jakou akci vypočetlo. Samotné zavření obchodu ani úspěšný export tento důkaz neposkytuje.
4. **D — Odložit.** A+B přidají běžně asi 396 zápisů denně. Při současné spotřebě vychází přibližně 12 tisíc z 20 tisíc. Frekvenci V5 nyní ponechat.
5. **E — Zamítnout.** Rozšíření `PaperAdaptiveLearning` o P0.8+ by v segmentu `symbol:regime:side` smíchalo strategie a porušilo rozhodnutí N4/F5.

## PLÁN

**P1 — Odběratelé historie.** Před vypnutím zápisu P0.8+ do `trades_paper` ověřit interní i externí odběratele proti nasazenému manifestu. Během 24 h u každého doložit zdroj včetně cache, spotřebovaná pole a případnou cestu až k přijetí či zamítnutí kandidáta. `global_trades=3` ani den bez čtení Firestore nestačí. Jen pro doloženého rozhodovacího odběratele připravit lokální projekci se stejnou sémantikou polí a časovým řezem. Ve stínovém porovnání vysvětlit všechny změněné vstupy, včetně `trend_cost_aware`. Bez průkazu vlivu čtečku nepřepínat. Audit nepřidává pravidelné cloudové operace.

**P2 — Kanonické výsledky.** Do `learning_p08_outcomes/{trade_id}` ukládat `schema_version`, `paper_source`, `learning_source`, `trade_id`, `symbol`, `side`, `regime`, `tp_sl_profile`, `entry_ts`, `exit_ts`, `pnl_pct` a původní `tags_json` včetně `null`. Každých 15 minut exportovat potvrzené řádky P0.8+ ze SQLite. První naplnění zahrne i historii potřebnou pro reprodukci počátku okna. Běžně ~300 zápisů/den, průběžně 0 cloudových čtení. Po 24 h obnovit uzavřené okno do dočasné SQLite (~300 čtení plus výchozí historie). Vyžadovat shodu všech ID a otisku polí, včetně `trend_cost_aware`, a stejný `policy_training_hash` i akci při shodných vstupech `decide()`.

**P3 — Skutečná aktivita učení.** Do `learning_p08/current` publikovat každých 15 minut čas, kohortu, kontext, `policy_n`, `policy_context_n`, `policy_mean_net_bps` po započtení prioru, pravděpodobnost a akci před případným zásahem rozpočtu. Přidat důvod zásahu, počet nově přečtených unikátních ID a poslední takové ID. První čtení po startu stanoví základnu. Alarm vyhodnotit až při způsobilém zavření a následné evaluaci odpovídající kohorty. Za 24 h porovnat 96 snímků s lokálními událostmi, požadovat nulové dvojí započtení a nulové alarmy při nečinnosti. Náklad je 96 zápisů, 0 čtení producenta a přibližně 96 čtení na průběžného odběratele.

## RIZIKA

Nasazovat jednotlivě po doloženém skončení a úklidu E2 běhu 5 a po schválených opravách. Úspěch replay ani fáze 4 nejsou podmínkou. Zachovat TP/SL, náklady, parametry `decide()`, rozpočet i Stonkfly.

Síťové operace provádět mimo tick a zámky bota. Export musí po výpadku dohledat i pozdě zapsané řádky se starším `exit_ts`. Opakovat zápis pod stejným ID, rozdílný obsah hlásit. Omezit první naplnění i opakované pokusy podle projektové kvóty a stropu V5 při sdíleném účtování. Po 24 h porovnat p99 rozestupů ticků a počet chyb SQLite s výchozím měřením.