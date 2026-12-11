# Preregistrace: offline test momenta Binance USDⓈ-M (uzamčeno 2026-12-11)

Text převzat beze změn z `_workspace/2026-12-11_codex_design_profit_steps_1_2.md` (Codex, sekce KROK2_PROTOKOL). Uzamčeno commitem před stažením jakýchkoli dat pro test; po zobrazení výsledků se nic nemění.

### Preregistrace offline testu momenta Binance USDⓈ-M, 11. 12. 2026

**Hypotéza.** Minulý směrový výnos předpovídá další pohyb dostatečný k překonání 18 bps na obchod. Jednotkou je dokončená long nebo short pozice se stejným vstupním nominálem.

**Vesmír a data.** Každý měsíc v 00:00 UTC prvního dne vybrat 30 tehdy obchodovatelných USDT perpetualů s nejvyšším součtem USDT obratu za předchozích 30 úplných dnů. Vyžadovat 30 dnů historie, shody řadit podle symbolu. Kandidáty rekonstruovat z celého historického archivu včetně později vyřazených kontraktů. Status doložit dobovým `exchangeInfo` nebo oznámeními o zalistování, pozastavení a ukončení. Dnešní `/fapi/v1/exchangeInfo` slouží ke kontrole metadat. Při delistingu během držení použít oficiální vypořádání. Nedoložené členství ovlivňující výběr, chybějící vypořádání či nevyřešená mezera v potřebných datech znamená `INSUFFICIENT`.

Použít Binance Vision `futures/um`, denní klines pro pořadí, hodinové pro výpočet, agregované na 4h a 1d od půlnoci UTC. Doplnění přes `/fapi/v1/klines`, funding přes `/fapi/v1/fundingRate`. Ověřit kontrolní součty, duplicity, návaznost a úplnost fundingových událostí. Odhad za tři roky při 30 symbolech je 0,79 milionu hodinových řádků, řádově 100 MB CSV plus denní data celého vesmíru, funding a historie před zařazením. [Archiv Binance](https://github.com/binance/binance-public-data/blob/master/README.md) · [Veřejné API Binance](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)

**Varianty a účetnictví.** Přesně 12 variant: interval 1h/4h/1d × lookback 4/12 dokončených svíček × časové/průřezové momentum. Skóre `C[t]/C[t−L]−1`. Časová varianta kupuje kladné a prodává záporné skóre, nulu vynechá. Průřezová kupuje nejvyšší a prodává nejnižší pětinu, počet na stranu zaokrouhlí dolů, shody řadí abecedně. Při každém uzavření svíčky rozhodnout, vstoupit za následující open, vystoupit o jednu svíčku později za open. Každé obnovení pozice účtovat jako celý obchod. Hrubé bps jsou `10000 × směr × (výstup/vstup−1)`. Odečíst samostatně 9 a 15 bps round-trip a `10000 × směr × Σ(sazba × markPrice/vstup)` za skutečná vypořádání v intervalu `(vstup, výstup]`.

**Výběr a test.** Čtyři vnější půlroční testy od ledna 2022 do prosince 2023. Každému předchází 12 měsíců tréninku. Uvnitř začít šesti měsíci historie a chronologicky validovat dvě následující čtvrtletí. Vybrat nejvyšší sdružený validační průměr při 15 bps, při shodě první variantu ve výše uvedeném pořadí. Na každé hranici odstranit překrývající se pozice a vynechat vstupy 24 hodin na obou stranách. Starší svíčky smějí sloužit k výpočtu signálu. Hodnotit jedinou posloupnost předem vybraných politik.

**Verdikt.** Vykázat hrubý a oba čisté průměry, PF, počet obchodů, výsledky po půlrocích, symbolech a podle znaménka předchozího 30denního výnosu BTC. Bootstrapovat společně všechny symboly po sedmidenních blocích uvnitř půlroků, 20 000 replikací, seed 20261211. Uvést počet bloků a efektivní velikost vzorku jako rozptyl obchodů dělený bootstrapovým rozptylem průměru. Pro 12 jednotlivých variant použít Bonferroniho korekci `α=0,05/12`. Dodatečný výběr podle testu je zakázán.

`GO_FILL_MODEL` vyžaduje u vybrané posloupnosti dolní 95% mez hrubého průměru >18 bps, při obou nákladech čistý průměr ≥+3 bps, dolní 95% mez >0, PF ≥1,20, ≥200 obchodů, kladný čistý průměr v obou režimech a alespoň třech půlrocích. Žádný symbol nesmí dodat >50 % celkového čistého zisku. Jinak `STOP`. PAPER pilot vyžaduje samostatné potvrzení charteru na ≥200 proveditelných OOS plněních po vstupních branách v základním i konzervativním modelu. Po zobrazení výsledků jsou vesmír, okna, signály, držení, náklady, výběr, statistika i prahy uzamčené. [Charter](/C:/Projects/CryptoMaster_srv/RESEARCH_PIVOT_CHARTER.md:28)


## Dodatek 1 (2026-12-11, před stažením dat; Codex `_workspace/2026-12-11_codex_decision_momentum_universe.md`)

K 00:00 UTC prvního dne měsíce vezmeme sjednocení úplných denních a měsíčních indexů `futures/um/klines` Binance Vision včetně později vyřazených symbolů. Kandidátem je symbol končící `USDT`, bez `_`, s ověřenou denní svíčkou a kladným USDT obratem v každém z 30 předchozích dokončených UTC dnů. Kontrakt s doloženým vypořádáním nejpozději v okamžiku výběru vyřadíme. Vybereme prvních 30 podle součtu obratů sestupně, při shodě podle symbolu vzestupně. Méně než 30 kandidátů znamená `INSUFFICIENT`.

Členství měří aktivitu pozorovanou v archivu. Přesný burzovní status o půlnoci zůstává neověřený. Svíčka začínající v den výběru se k členství nepoužije, protože první obchod může přijít až po půlnoci. Chybějící vstup vybraného symbolu po povoleném doplnění přes REST znamená `INSUFFICIENT`. Náhradní symbol se nedosazuje.

Při delistingu během držení použijeme doloženou oficiální cenu a čas vypořádání. Samotná mezera může znamenat také výpadek dat. Chybějící vypořádání nebo nevyřešená mezera v potřebných hodinách znamená `INSUFFICIENT`.

Pro funding má přednost `markPrice` události, potom mark open z Vision a REST. Pokud mark chybí, použijeme trade close bezprostředně předchozí dokončené UTC hodiny. Zdroj a čas náhrady zapíšeme do `deviations`. Chybějící cena znamená `INSUFFICIENT`. Ostatní ustanovení preregistrace platí.

## Dodatek 2 (2026-12-11, před prvním výpočtem výsledků; Codex `_workspace/2026-12-11_codex_decision_gemini_review.md`, podnět Gemini `_workspace/2026-12-11_gemini_review_learning_profit_plan.md`)

Původní čtyři testovací půlroky vyhodnotíme podle dosavadní preregistrace. K postupu musí původní posloupnost i následné potvrzení samostatně projít. Potvrzovací období má šest bloků od 2024-01-01 do 2026-12-01 UTC, s hranicemi 1. ledna a 1. července. Poslední blok má pět měsíců. Před každým blokem zopakujeme původní vnořený výběr pouze z předchozích dat, včetně původního pořadí při shodě. Použijeme stejný vesmír, embargo, funding, jednotku obchodu a plné náklady za každé obnovení. Bootstrap zachová skutečnou délku každého bloku. Pro potvrzení platí všechny původní brány, s požadavkem kladného čistého průměru alespoň v pěti ze šesti bloků při každé nákladové sazbě. Jedinou potvrzovací hypotézou je vybraná posloupnost. `GO_FILL_MODEL` vyžaduje průchod oběma obdobími. Selhání ekonomické brány znamená `STOP`, neúplné podklady `INSUFFICIENT`. Hold-until-flip se v tomto experimentu nevyhodnotí.

Jde o jednu společnou podmínku pro postup. Druhé období nemůže zachránit neúspěch prvního. Data: rozšířený sběr do 2026-11 (`momentum_data.py::main`, stop=71); vyhodnocení `momentum_test.py::run_confirmed`.
