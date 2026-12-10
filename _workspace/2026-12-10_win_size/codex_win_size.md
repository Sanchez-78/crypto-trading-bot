**PRICINA**

Ze 5 320 obchodů vyhrálo 37,0 %. Průměrná výhra byla +25,2 bps, ztráta −26,6 bps. Při tomto poměru by k nule bylo potřeba 51,4 % výher. Skutečný průměr byl **−7,46 bps na obchod**.

TP a `DYNAMIC_TARGET_EXIT` do okamžiku výstupu zachytily v průměru téměř celý příznivý pohyb. U TP z 40,1 bps hrubého pohybu zbylo 31,1 bps čistého, u dynamického cíle z 46,3 zbylo 37,3. Medián maximálního příznivého pohybu napříč všemi obchody byl jen 14,6 bps. Při maximu 10–20 bps skončilo 84,9 % obchodů na nule nebo ve ztrátě. `HARD_STOP_VOLATILITY` zavřel 1 437 obchodů v průměru za −39,7 bps.

**Pokračování po výstupu.** Každá buňka uvádí průměr a medián v bps a podíl kladných pozorování v %. Pohyb měřím od skutečné výstupní ceny ve směru obchodu. Maximum zahrnuje celé následné svíčky, koncová cena je poslední close do horizontu.

| Výstup | Minuty | Příznivé maximum | Koncová cena |
|---|---:|---:|---:|
| TP | 15 | 40,2 / 26,8 / 89,9 | +3,1 / −2,1 / 45,3 |
| TP | 60 | 79,9 / 55,6 / 96,0 | +2,8 / −9,0 / 46,2 |
| TP | 240 | 148,7 / 110,1 / 97,6 | +3,9 / +3,5 / 51,4 |
| DYNAMIC_TARGET_EXIT | 15 | 64,6 / 40,9 / 90,0 | +0,9 / −5,7 / 45,6 |
| DYNAMIC_TARGET_EXIT | 60 | 118,9 / 73,9 / 95,3 | +5,7 / −1,0 / 49,3 |
| DYNAMIC_TARGET_EXIT | 240 | 231,3 / 142,5 / 97,8 | +18,8 / −6,0 / 48,9 |
| HARD_STOP_STRUCTURAL | 15 | 26,6 / 17,5 / 86,4 | +1,2 / −2,6 / 46,0 |
| HARD_STOP_STRUCTURAL | 60 | 54,9 / 36,0 / 93,3 | +1,3 / −2,4 / 47,8 |
| HARD_STOP_STRUCTURAL | 240 | 109,4 / 77,3 / 96,6 | −3,4 / −1,9 / 49,5 |

Po dynamickém cíli tedy existovala další příležitost, ale i při čtyřhodinovém držení skončila většina těchto obchodů hůře než při skutečném výstupu. Budoucí maximum bylo rozpoznatelné až zpětně.

**VERDIKT — `NO_EXIT_FIX`**

Otestoval jsem 84 kombinací cílů 60/80/120 bps či bez cíle, trailing stopu vypnutého či s aktivací 20/30 a odstupem 10/15/25 bps a timeoutu 15/60/240 minut. A = 23. 11.–1. 12., B = 2.–10. 12. Do srovnání vstoupilo 2 446 + 2 799 obchodů s celým horizontem uvnitř poloviny. Jejich skutečný průměr byl −7,43 bps.

Vítěze určil čistý průměr pouze v tréninkové polovině. Pevný stop podle jejího mediánu |MAE| u `HARD_STOP_VOLATILITY` činil 25,66 bps v A a 26,08 v B. Simulace začíná skutečnou vstupní cenou a používá celé následné 1m svíčky USDM. Při souběhu má přednost stop, posun trailingu platí od další svíčky. Medián absolutní odchylky prvního open od vstupu byl 7,7 bps.

| Výběr → test, vítěz bez trailingu | Náklad | Průměr [95% denní bootstrap] | Výhry | Prům. výhra / ztráta | PF |
|---|---:|---:|---:|---:|---:|
| A → B, cíl 80, 60 min | 9 | −5,21 [−8,64; −1,69] | 30,4 % | +63,6 / −35,3 | 0,79 |
| stejný | 15 | −11,21 [−14,64; −7,69] | 29,6 % | +59,2 / −40,8 | 0,61 |
| B → A, bez cíle, 240 min | 9 | −10,81 [−18,44; −2,17] | 17,4 % | +104,3 / −35,1 | 0,63 |
| stejný | 15 | −16,81 [−24,44; −8,17] | 16,9 % | +101,5 / −40,8 | 0,50 |

Proti skutečným −6,47 bps v B a −8,53 v A se výsledek jednou zlepšil a jednou zhoršil. Oba vítězové skončili mimo vzorek ve ztrátě na všech šesti symbolech. Ani jedna dolní mez nepřekročila −2 bps. Větší jednotlivé výhry nevyvážily pokles jejich četnosti.

**DALSI_KROK**

Claude uzavře analýzu jako `NO_EXIT_FIX`. Produkční TP, SL a timeout ponechá beze změny. Pro PAPER shadow test z této sady nevybere žádnou variantu.