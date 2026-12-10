# P0.8+ — popis evidence epochy

Popis dodaných dat; bez doporučení a bez závěru o edge.
Stop meze jsou orientační: obchody nejsou nezávislé.
Bootstrap: celé UTC dny podle exit_ts, 2000 replikací, pevný seed; málo dnů a závislost mezi dny omezují výklad.
Náklady 9→15 bps: aproximace net15 = net9 - 6, nikoli ověření aktuální sazby účtu.
Bez --since jsou zahrnuty všechny dodané řádky, automatický výběr epochy se neprovádí.
Chybějící predikce jsou NO_DATA; legacy net predikce jsou oříznuté nulou, paper_probe_v2 zachovává znaménko.
Verdikt používá předem daná n>=30 pro rameno a n>=100 v obou ramenech pro efekt; žádné ladění na těchto datech.
CONTROL je náhodný podíl kandidátů, nikoli paralelní portfolio; intervaly nejsou kauzální důkaz.
Welchův standard error se zde násobí předepsaným z=1.96 (normální aproximace); ramena používají z=1.645.
Kalibrace: při n<5 NO_DATA pro rozšířenou diagnostiku; staré popisné průměry zůstávají. Shodné predikce se v kvintilech nedělí.

Stav: OK

## Celkem

n=5359; WIN/LOSS/FLAT=1631/2976/752
Čistý průměr -7.403224 bps; výběrová SD 32.493505 bps.
Denní bootstrap 95 %: [-8.681754, -6.030030] bps; UTC dnů=18.
Stop pravidlo: STOP_NO_EDGE; allowed=False; dolní/horní mez -8.133389/-6.673060 bps.

| Výstup | n | WIN/LOSS/FLAT | Průměr net bps |
|---|---:|---|---:|
| DYNAMIC_TARGET_EXIT | 992 | 992/0/0 | 37.347006 |
| HARD_STOP_STRUCTURAL | 1033 | 205/278/550 | -1.346941 |
| HARD_STOP_VOLATILITY | 1437 | 0/1437/0 | -39.663772 |
| SL | 374 | 0/374/0 | -37.805374 |
| TIMEOUT | 1003 | 177/636/190 | -7.917488 |
| TP | 251 | 251/0/0 | 32.942590 |
| TREND_INVALIDATED | 269 | 6/251/12 | -16.810483 |

Podíl TP/(TP+SL): 0.401600; driftless reference: 0.418892; realizovaný break-even: 0.534367.
Medián TP MFE=35.615600 bps (n=251), SL |MAE|=25.673500 bps (n=374).

| X bps | MFE ≥ X | MAE ≤ −X |
|---:|---|---|
| 10 | 3317/5359 (0.618959) | 3326/5359 (0.620638) |
| 20 | 2159/5359 (0.402874) | 2203/5359 (0.411084) |
| 30 | 1490/5359 (0.278037) | 496/5359 (0.092555) |
| 35 | 1254/5359 (0.233999) | 276/5359 (0.051502) |

Exkurzní podíly mají ve jmenovateli pouze platná měření; NULL není nula.
Kalibrace hrubého pohybu: OK, n=5320, chybí=39; predikce 6.199404, realizace 1.535821, bias (pred−real) 4.663582, MAE 25.650513 bps.
Pearson=0.037073; Spearman=-0.019159.
Uložená net predikce: n=5320, průměr -8.978585 bps; legacy profily oříznuté nulou, paper_probe_v2 se znaménkem.
Aproximace nákladů: net při 9 bps -7.403224; net při 15 bps -13.403224 bps.

| Kvintil predikce | n | Průměr predikce gross bps | Průměr realizace gross bps |
|---:|---:|---:|---:|
| 1 | 1064 | 0.763841 | 1.724354 |
| 2 | 1064 | 1.919016 | 0.645689 |
| 3 | 1064 | 3.467386 | 1.027431 |
| 4 | 1064 | 6.308809 | 0.908140 |
| 5 | 1064 | 18.537967 | 3.373494 |

## paper_evidence_collection

n=39; WIN/LOSS/FLAT=13/23/3
Čistý průměr 0.918462 bps; výběrová SD 67.117074 bps.
Denní bootstrap 95 %: [-26.390000, 12.010000] bps; UTC dnů=3.
Stop pravidlo: CONTINUE; allowed=True; dolní/horní mez -16.760902/18.597825 bps.

| Výstup | n | WIN/LOSS/FLAT | Průměr net bps |
|---|---:|---|---:|
| SL | 23 | 0/23/0 | -43.544348 |
| TIMEOUT | 12 | 9/0/3 | 37.326667 |
| TP | 4 | 4/0/0 | 147.355000 |

Podíl TP/(TP+SL): 0.148148; driftless reference: 0.158390; realizovaný break-even: 0.228101.
Medián TP MFE=156.437850 bps (n=4), SL |MAE|=29.441500 bps (n=23).

| X bps | MFE ≥ X | MAE ≤ −X |
|---:|---|---|
| 10 | 26/39 (0.666667) | 27/39 (0.692308) |
| 20 | 21/39 (0.538462) | 23/39 (0.589744) |
| 30 | 17/39 (0.435897) | 11/39 (0.282051) |
| 35 | 15/39 (0.384615) | 5/39 (0.128205) |

Exkurzní podíly mají ve jmenovateli pouze platná měření; NULL není nula.
Kalibrace hrubého pohybu: NO_DATA, n=0, chybí=39; predikce NO_DATA, realizace NO_DATA, bias (pred−real) NO_DATA, MAE NO_DATA bps.
Pearson=NO_DATA; Spearman=NO_DATA.
Uložená net predikce: n=0, průměr NO_DATA bps; legacy profily oříznuté nulou, paper_probe_v2 se znaménkem.
Aproximace nákladů: net při 9 bps 0.918462; net při 15 bps -5.081538 bps.

## sideways_mean_reversion_paper_probe_v2

n=892; WIN/LOSS/FLAT=244/532/116
Čistý průměr -9.279585 bps; výběrová SD 25.091711 bps.
Denní bootstrap 95 %: [-10.892561, -7.523598] bps; UTC dnů=18.
Stop pravidlo: STOP_NO_EDGE; allowed=False; dolní/horní mez -10.661603/-7.897567 bps.

| Výstup | n | WIN/LOSS/FLAT | Průměr net bps |
|---|---:|---|---:|
| SL | 261 | 0/261/0 | -37.359119 |
| TIMEOUT | 485 | 98/271/116 | -6.060186 |
| TP | 146 | 146/0/0 | 30.222808 |

Podíl TP/(TP+SL): 0.358722; driftless reference: 0.418479; realizovaný break-even: 0.552797.
Medián TP MFE=35.460700 bps (n=146), SL |MAE|=25.518500 bps (n=261).

| X bps | MFE ≥ X | MAE ≤ −X |
|---:|---|---|
| 10 | 507/892 (0.568386) | 577/892 (0.646861) |
| 20 | 300/892 (0.336323) | 342/892 (0.383408) |
| 30 | 183/892 (0.205157) | 43/892 (0.048206) |
| 35 | 146/892 (0.163677) | 22/892 (0.024664) |

Exkurzní podíly mají ve jmenovateli pouze platná měření; NULL není nula.
Kalibrace hrubého pohybu: OK, n=892, chybí=0; predikce 11.714850, realizace -0.279598, bias (pred−real) 11.994448, MAE 22.665530 bps.
Pearson=0.001630; Spearman=-0.037107.
Uložená net predikce: n=892, průměr -3.165334 bps; legacy profily oříznuté nulou, paper_probe_v2 se znaménkem.
Aproximace nákladů: net při 9 bps -9.279585; net při 15 bps -15.279585 bps.

| Kvintil predikce | n | Průměr predikce gross bps | Průměr realizace gross bps |
|---:|---:|---:|---:|
| 1 | 179 | 4.600808 | 0.623580 |
| 2 | 178 | 7.387601 | -1.407929 |
| 3 | 178 | 9.866882 | -1.818436 |
| 4 | 178 | 13.161956 | 0.575739 |
| 5 | 179 | 23.530589 | 0.618935 |

## trend_cost_aware_paper_probe_v2

n=4166; WIN/LOSS/FLAT=1258/2289/619
Čistý průměr -7.395269 bps; výběrová SD 33.407779 bps.
Denní bootstrap 95 %: [-8.851290, -5.848422] bps; UTC dnů=18.
Stop pravidlo: STOP_NO_EDGE; allowed=False; dolní/horní mez -8.246709/-6.543829 bps.

| Výstup | n | WIN/LOSS/FLAT | Průměr net bps |
|---|---:|---|---:|
| DYNAMIC_TARGET_EXIT | 992 | 992/0/0 | 37.347006 |
| HARD_STOP_STRUCTURAL | 1033 | 205/278/550 | -1.346941 |
| HARD_STOP_VOLATILITY | 1437 | 0/1437/0 | -39.663772 |
| TIMEOUT | 435 | 55/323/57 | -11.371655 |
| TREND_INVALIDATED | 269 | 6/251/12 | -16.810483 |

Podíl TP/(TP+SL): NO_DATA; driftless reference: NO_DATA; realizovaný break-even: NO_DATA.
Medián TP MFE=NO_DATA bps (n=0), SL |MAE|=NO_DATA bps (n=0).

| X bps | MFE ≥ X | MAE ≤ −X |
|---:|---|---|
| 10 | 2579/4166 (0.619059) | 2571/4166 (0.617139) |
| 20 | 1687/4166 (0.404945) | 1729/4166 (0.415026) |
| 30 | 1176/4166 (0.282285) | 420/4166 (0.100816) |
| 35 | 992/4166 (0.238118) | 242/4166 (0.058089) |

Exkurzní podíly mají ve jmenovateli pouze platná měření; NULL není nula.
Kalibrace hrubého pohybu: OK, n=4166, chybí=0; predikce 3.526438, realizace 1.604798, bias (pred−real) 1.921640, MAE 25.865974 bps.
Pearson=0.042943; Spearman=-0.039686.
Uložená net predikce: n=4166, průměr -11.719364 bps; legacy profily oříznuté nulou, paper_probe_v2 se znaménkem.
Aproximace nákladů: net při 9 bps -7.395269; net při 15 bps -13.395269 bps.

| Kvintil predikce | n | Průměr predikce gross bps | Průměr realizace gross bps |
|---:|---:|---:|---:|
| 1 | 834 | 0.642696 | 1.336829 |
| 2 | 833 | 1.525453 | 1.518266 |
| 3 | 833 | 2.548529 | 0.725594 |
| 4 | 833 | 4.081632 | 2.443697 |
| 5 | 833 | 8.837342 | 1.999924 |

## volatility_breakout_paper_probe_v2

n=262; WIN/LOSS/FLAT=116/132/14
Čistý průměr -2.380229 bps; výběrová SD 31.807304 bps.
Denní bootstrap 95 %: [-6.999315, 1.673403] bps; UTC dnů=18.
Stop pravidlo: STOP_BUDGET_EXHAUSTED; allowed=False; dolní/horní mez -5.612756/0.852298 bps.

| Výstup | n | WIN/LOSS/FLAT | Průměr net bps |
|---|---:|---|---:|
| SL | 90 | 0/90/0 | -37.632889 |
| TIMEOUT | 71 | 15/42/14 | -7.088732 |
| TP | 101 | 101/0/0 | 32.342970 |

Podíl TP/(TP+SL): 0.528796; driftless reference: 0.414844; realizovaný break-even: 0.537798.
Medián TP MFE=36.341000 bps (n=101), SL |MAE|=25.763800 bps (n=90).

| X bps | MFE ≥ X | MAE ≤ −X |
|---:|---|---|
| 10 | 205/262 (0.782443) | 151/262 (0.576336) |
| 20 | 151/262 (0.576336) | 109/262 (0.416031) |
| 30 | 114/262 (0.435115) | 22/262 (0.083969) |
| 35 | 101/262 (0.385496) | 7/262 (0.026718) |

Exkurzní podíly mají ve jmenovateli pouze platná měření; NULL není nula.
Kalibrace hrubého pohybu: OK, n=262, chybí=0; predikce 29.923817, realizace 6.619785, bias (pred−real) 23.304032, MAE 32.387123 bps.
Pearson=0.075806; Spearman=0.068939.
Uložená net predikce: n=262, průměr 14.810221 bps; legacy profily oříznuté nulou, paper_probe_v2 se znaménkem.
Aproximace nákladů: net při 9 bps -2.380229; net při 15 bps -8.380229 bps.

| Kvintil predikce | n | Průměr predikce gross bps | Průměr realizace gross bps |
|---:|---:|---:|---:|
| 1 | 53 | 13.765598 | 3.841046 |
| 2 | 52 | 20.805835 | 3.346611 |
| 3 | 52 | 26.486059 | 7.260325 |
| 4 | 52 | 32.954574 | 4.882090 |
| 5 | 53 | 55.427302 | 13.686391 |

## Profily a přiřazení politiky

| Profil | n | Průměr net bps | SD bps |
|---|---:|---:|---:|
| UNKNOWN_PROFILE | 39 | 0.918462 | 67.117074 |
| paper_probe_v2 | 5320 | -7.464229 | 32.107249 |

Policy tagy (počty obchodů): OK=5320, NO_POLICY=39, INVALID_TAG=0

| Verze / akce | n | Průměr net bps | SD bps | Dolní / horní mez | Pravděpodobnost min / průměr / max |
|---|---:|---:|---:|---|---|
| NO_POLICY / NO_POLICY | 39 | 0.918462 | 67.117074 | -16.760902 / 18.597825 | NO_DATA / NO_DATA / NO_DATA |
| paper_source_learning_stonkfly_v1 / CONTROL | 7 | -4.717143 | 15.778144 | -14.527228 / 5.092943 | 1.000000 / 1.000000 / 1.000000 |
| paper_source_learning_v1 / CONTROL | 5313 | -7.467849 | 32.123866 | -8.192825 / -6.742872 | 1.000000 / 1.000000 / 1.000000 |

## Předem stanovený verdikt experimentu

### paper_source_learning_stonkfly_v1

EFFECT_INSUFFICIENT_DATA
ADAPTIVE n=0; CONTROL n=7.
Rozdíl ADAPTIVE−CONTROL: NO_DATA bps; Welch SE × 1,96 interval [NO_DATA, NO_DATA] bps.
Denní blokový bootstrap rozdílu: NO_DATA, [NO_DATA, NO_DATA] bps; dnů=5, společných=0, platných replikací=0/2000, vynechaných=0, omezené bloky=False.

### paper_source_learning_v1

CONTROL_NO_EDGE, EFFECT_INSUFFICIENT_DATA
ADAPTIVE n=0; CONTROL n=5313.
Rozdíl ADAPTIVE−CONTROL: NO_DATA bps; Welch SE × 1,96 interval [NO_DATA, NO_DATA] bps.
Denní blokový bootstrap rozdílu: NO_DATA, [NO_DATA, NO_DATA] bps; dnů=18, společných=0, platných replikací=0/2000, vynechaných=0, omezené bloky=False.

## Proč se učení zlepšuje / nezlepšuje

Předpoklady současného pravidla učení (kód *_NOT_SHOWN = test nezamítl nulovou hypotézu, ne důkaz absence; nulový souhrnný hrubý pohyb nevylučuje užitečný výběr). Křivka ADAPTIVE−CONTROL je jen popisná. Testy: chí-kvadrát homogenity průměrů kontextů (p<0,05), jednostranná kritická ρ=1,645/√(n−1); obchody nejsou nezávislé, výklad je orientační.

### paper_source_learning_stonkfly_v1

Kódy: POSITIVE_GROSS_NOT_SHOWN, CONTEXT_DIFFERENCE_INSUFFICIENT_DATA, PERSISTENCE_INSUFFICIENT_DATA, RANKING_INSUFFICIENT_DATA
- Hrubý pohyb po vstupu: 4.283423 ± 11.687693 bps (n=7).
- Rozptyl kontextů: NO_DATA
- Stálost kontextů (1. vs 2. polovina): NO_DATA
- Odhad učení vs výsledek: Spearman -0.315244, Pearson -0.542266 (n=7).
- Pravděpodobnost ADAPTIVE: NO_DATA

| Čtvrtina experimentu | ADAPTIVE n | CONTROL n | Rozdíl bps |
|---:|---:|---:|---:|

### paper_source_learning_v1

Kódy: POSITIVE_GROSS_SHOWN, CONTEXT_DIFFERENCE_SHOWN, POSITIVE_PERSISTENCE_SHOWN, POSITIVE_RANKING_NOT_SHOWN
- Hrubý pohyb po vstupu: 1.532201 ± 0.863802 bps (n=5313).
- Rozptyl kontextů: SD průměrů 5.233684 vs šum 3.976727 bps, poměr 1.316078, χ²=53.278380 (df=32), p=0.010555 (33 kontextů).
- Stálost kontextů (1. vs 2. polovina): Spearman 0.317848, Pearson 0.387934 (33 kontextů).
- Odhad učení vs výsledek: Spearman -0.011586, Pearson 0.010581 (n=5313).
- Pravděpodobnost ADAPTIVE: NO_DATA

| Čtvrtina experimentu | ADAPTIVE n | CONTROL n | Rozdíl bps |
|---:|---:|---:|---:|
| 1 | 0 | 1329 | NO_DATA |
| 2 | 0 | 1329 | NO_DATA |
| 3 | 0 | 1329 | NO_DATA |
| 4 | 0 | 1326 | NO_DATA |

## Časová řada podle UTC dne uzavření

| Den UTC | Akce | n | Průměr net bps |
|---|---|---:|---:|
| 2026-11-23 | CELKEM | 152 | -7.752829 |
| 2026-11-23 | CONTROL | 152 | -7.752829 |
| 2026-11-24 | CELKEM | 322 | -9.439938 |
| 2026-11-24 | CONTROL | 321 | -9.506760 |
| 2026-11-24 | NO_POLICY | 1 | 12.010000 |
| 2026-11-25 | CELKEM | 322 | -7.470031 |
| 2026-11-25 | CONTROL | 322 | -7.470031 |
| 2026-11-26 | CELKEM | 304 | -9.140822 |
| 2026-11-26 | CONTROL | 304 | -9.140822 |
| 2026-11-27 | CELKEM | 292 | -5.889932 |
| 2026-11-27 | CONTROL | 292 | -5.889932 |
| 2026-11-28 | CELKEM | 259 | -11.758069 |
| 2026-11-28 | CONTROL | 259 | -11.758069 |
| 2026-11-29 | CELKEM | 293 | -8.568055 |
| 2026-11-29 | CONTROL | 293 | -8.568055 |
| 2026-11-30 | CELKEM | 290 | -8.392517 |
| 2026-11-30 | CONTROL | 290 | -8.392517 |
| 2026-12-01 | CELKEM | 267 | -8.422809 |
| 2026-12-01 | CONTROL | 267 | -8.422809 |
| 2026-12-02 | CELKEM | 270 | -10.404259 |
| 2026-12-02 | CONTROL | 270 | -10.404259 |
| 2026-12-03 | CELKEM | 376 | -1.914628 |
| 2026-12-03 | CONTROL | 376 | -1.914628 |
| 2026-12-04 | CELKEM | 376 | -3.042952 |
| 2026-12-04 | CONTROL | 376 | -3.042952 |
| 2026-12-05 | CELKEM | 397 | -5.313300 |
| 2026-12-05 | CONTROL | 397 | -5.313300 |
| 2026-12-06 | CELKEM | 359 | -4.134513 |
| 2026-12-06 | CONTROL | 323 | -4.832446 |
| 2026-12-06 | NO_POLICY | 36 | 2.127500 |
| 2026-12-07 | CELKEM | 346 | -9.845607 |
| 2026-12-07 | CONTROL | 344 | -9.749419 |
| 2026-12-07 | NO_POLICY | 2 | -26.390000 |
| 2026-12-08 | CELKEM | 280 | -10.364071 |
| 2026-12-08 | CONTROL | 280 | -10.364071 |
| 2026-12-09 | CELKEM | 318 | -8.544748 |
| 2026-12-09 | CONTROL | 318 | -8.544748 |
| 2026-12-10 | CELKEM | 136 | -7.504779 |
| 2026-12-10 | CONTROL | 136 | -7.504779 |
