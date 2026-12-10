## ROZHODNUTÍ

1. **Omezit ztrátový sběr PAPER na vzorek potřebný pro filtr B.** Trend a sideways tvoří 5 058 z 5 359 obchodů (94,4 %) a oba splnily `STOP_NO_EDGE`. Před omezením určit, kolik vstupů filtr B potřebuje, z kterých zdrojů a za jak dlouhé období. Pro ně zachovat náhodný kontrolní vzorek se známou pravděpodobností zařazení, znaky dostupné před vstupem a vazbou na následný výsledek. **GO** pro omezení po ověření této vazby v žurnálu a po skončení měření E2, jehož základnu by změna ovlivnila. **STOP** pro další obchody nad předem daný rozpočet. Breakout má rozpočet vyčerpaný a 39 obchodů `evidence_collection` další příděl neodůvodňuje.

2. **Jako první nový signál prověřit momentum na delším horizontu.** Offline porovnat časové a průřezové momentum na historických svíčkách Binance USDⓈ-M pro 1h, 4h a 1d na desítkách tehdy obchodovatelných symbolů. Předem určit varianty, výběr symbolů a období. Použít vnořený walk-forward s odstupem alespoň jednoho maximálního horizontu a započítat funding podle směru a délky držení. **GO** k modelování plnění jen tehdy, když *průměrný směrový výnos* mimo trénink přesvědčivě překročí orientačních 18 bps za celý obchod. Samotý rozkmit ceny 50–100 bps nestačí. **STOP**, pokud výsledek stojí na jediném období nebo zmizí po nákladech.

3. **Učení ponechat v CONTROL a ztrátové veto vyhodnotit offline proti filtru B.** `PAPER_LEARNING_CONTROL_FRACTION` určuje přiřazení politiky. Snížení na 0,2 by přidělilo obchody do ADAPTIVE, samo o sobě neurčuje objem sběru. Veto předem definovat například blokací kontextu, jehož horní 95% mez čistého průměru z dříve uzavřených obchodů leží pod nulou. **GO** pouze při kladném čistém výsledku ponechaných obchodů na novém období a průkazném zlepšení proti CONTROL na stejných příležitostech. **STOP**, pokud veto pouze zpomalí ztrátu. Nejlepší dosavadní walk-forward skončil na −3,4 bps/obchod.

4. **Preregistrovat jeden test nové informace z recorderu.** Například ověřit, zda nerovnováha depth20 po likvidaci přidává směrovou informaci proti srovnatelným okamžikům bez likvidace. Předem uzamknout horizont, srovnávací vzorek a náklady. **GO** k vyhodnocení po alespoň šesti týdnech kvalitních dat, přibližně 11. ledna 2027. **STOP** při nedostatečném pokrytí nebo neprůkazném čistém přínosu.

5. **Před případným PAPER pilotem vyžadovat proveditelná plnění.** **GO** podle charteru při alespoň 200 mimovzorkových plněních po vstupních branách, profit factoru ≥1,20, čisté rezervě alespoň +2 až +3 bps/obchod a kladné dolní 95% mezi blokového bootstrapu. Výsledek musí obstát v základním i konzervativním modelu plnění, ve dvou režimech nebo v předem omezeném režimu. Žádný symbol nesmí tvořit přes 50 % zisku. **STOP** při nesplnění kterékoli podmínky. [Kritéria charteru](C:/Projects/CryptoMaster_srv/RESEARCH_PIVOT_CHARTER.md:28)

## HNED

Dnes určit požadovaný vzorek pro B a sepsat protokoly pro momentum a recorder před pohledem na výsledky. E2 běh 6 má přednost před změnou provozu. Dnešní rozhodnutí vyžaduje pouze offline přípravu.

## ZAMÍTNUTO

Zapnutí ADAPTIVE nyní nemá oporu v predikci výsledku (Spearmanovo ρ = −0,01). Maker exekuci jako samostatnou záchranu zamítám. I při nákladu 3 bps by hrubých +1,53 znamenalo přibližně −1,47 bps před vlivem nepříznivého výběru plnění. Případný budoucí test vyžaduje agresorské obchody, model fronty a částečných plnění. Zamítám také přeladění TP/SL, prahu −25 a další výběr podle zpětně nejlepší podskupiny breakout SELL.

## UPOZORNĚNÍ

Současná epocha má průměr −7,40 bps/obchod, denní bootstrap 95 % od −8,68 do −6,03 a žádný kladný den z 18. Omezení frekvence sníží očekávanou souhrnnou ztrátu. Ziskovost vyžaduje kladný výsledek po proveditelných nákladech na nových datech. Pokud ho navržené testy neprokážou, doporučuji PAPER obchodování mimo konkrétní měřicí experiment ukončit. [Report epochy](C:/Projects/CryptoMaster_srv/_workspace/2026-12-10_epoch_report/report.md:16)