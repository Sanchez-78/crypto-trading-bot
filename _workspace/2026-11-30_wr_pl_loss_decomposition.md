# Rozklad ztrát v PAPER epoše (2026-11-30, jen čtení)

**Data:** epocha `17b9bb8a…` od `started_at` 1795441124 (2026-11-23 13:38 UTC), `closed_trades` v
`cache.sqlite` přes `mode=ro` + `query_only`. Skript `scripts/research/epoch_loss_decomposition.py`, surový výstup
`_workspace/2026-11-30_epoch_loss_decomposition.json`.

**Jen popisné.** Nic se nerozhoduje a předregistrovaného pravidla pro práh se to netýká, protože to pracuje
s `predicted_net_edge_bps`, kdežto tady se dělí podle výstupu, symbolu, směru a režimu. WIN = net > 5 bps.
Náklad je 9 bps.

**Celkem:** n 2056, WR 23.6 %, průměr -8.56 bps, součet -17598.8 bps, medián MFE
11.94 bps, MFE ≥ 9 bps u 61.4 %, ≥ 18 bps u 35.0 %.

## Podle důvodu výstupu
| Skupina | n | WR % | průměr net bps | součet net bps | medián MFE bps | průměr MAE bps | MFE ≥ 9 bps % | MFE ≥ 18 bps % | medián držení s |
|---|---|---|---|---|---|---|---|---|---|
| HARD_STOP_VOLATILITY | 389 | 0.0 | -38.46 | -14959.6 | 3.48 | -29.46 | 28.3 | 6.2 | 331.1 |
| TIMEOUT | 582 | 14.8 | -8.98 | -5226.8 | 10.15 | -13.51 | 56.5 | 26.5 | 900.0 |
| SL | 134 | 0.0 | -36.94 | -4949.9 | 3.47 | -27.94 | 24.6 | 9.7 | 411.7 |
| TREND_INVALIDATED | 132 | 2.3 | -17.23 | -2274.0 | 3.34 | -13.1 | 13.6 | 1.5 | 300.44 |
| HARD_STOP_STRUCTURAL | 520 | 18.7 | -1.74 | -905.2 | 17.23 | -6.29 | 91.2 | 43.7 | 354.62 |
| TP | 95 | 100.0 | 32.55 | 3092.4 | 35.61 | -5.01 | 100.0 | 100.0 | 426.72 |
| DYNAMIC_TARGET_EXIT | 204 | 100.0 | 37.37 | 7624.2 | 37.54 | -6.09 | 100.0 | 100.0 | 224.48 |

## Podle symbolu
| Skupina | n | WR % | průměr net bps | součet net bps | medián MFE bps | průměr MAE bps | MFE ≥ 9 bps % | MFE ≥ 18 bps % | medián držení s |
|---|---|---|---|---|---|---|---|---|---|
| ADAUSDT | 374 | 20.6 | -10.82 | -4047.9 | 10.3 | -16.25 | 59.4 | 30.2 | 351.03 |
| BTCUSDT | 344 | 21.5 | -8.82 | -3035.0 | 11.5 | -13.7 | 63.4 | 32.6 | 584.54 |
| XRPUSDT | 338 | 25.1 | -8.9 | -3008.4 | 13.23 | -14.69 | 60.1 | 38.2 | 440.73 |
| ETHUSDT | 345 | 23.5 | -8.22 | -2834.9 | 13.27 | -14.19 | 67.0 | 37.1 | 522.92 |
| SOLUSDT | 335 | 29.6 | -7.18 | -2404.2 | 13.35 | -15.24 | 62.1 | 39.7 | 490.57 |
| BNBUSDT | 320 | 21.6 | -7.09 | -2268.4 | 10.8 | -12.59 | 56.6 | 32.5 | 685.18 |

## Podle směru
| Skupina | n | WR % | průměr net bps | součet net bps | medián MFE bps | průměr MAE bps | MFE ≥ 9 bps % | MFE ≥ 18 bps % | medián držení s |
|---|---|---|---|---|---|---|---|---|---|
| BUY | 952 | 22.0 | -9.31 | -8859.7 | 11.78 | -14.97 | 59.6 | 33.8 | 530.19 |
| SELL | 1104 | 25.0 | -7.92 | -8739.1 | 12.05 | -14.07 | 63.0 | 36.0 | 475.3 |

## Podle režimu
| Skupina | n | WR % | průměr net bps | součet net bps | medián MFE bps | průměr MAE bps | MFE ≥ 9 bps % | MFE ≥ 18 bps % | medián držení s |
|---|---|---|---|---|---|---|---|---|---|
| BEAR_TREND | 826 | 22.8 | -8.92 | -7371.9 | 11.74 | -14.48 | 63.0 | 34.5 | 385.85 |
| BULL_TREND | 645 | 21.1 | -9.32 | -6010.4 | 10.93 | -14.86 | 57.8 | 31.3 | 397.63 |
| SIDEWAYS | 585 | 27.5 | -7.21 | -4216.5 | 13.23 | -14.09 | 63.2 | 39.7 | 900.0 |

Zdroj je jediný: všechny obchody jsou `p0_8_plus_evidence_collection`, kromě jednoho.

## Čtení (hypotézy, ne závěry)

1. **Tvrdé stopy nesou celou ztrátu.**
   - HARD_STOP_VOLATILITY (389) a SL (134) dělají 523 obchodů, tedy 25 %, se součtem ≈ −19 900 bps. To je víc
     než celá ztráta epochy (−17 599). Průměr je −37 až −38 bps, **medián MFE jen 3,5 bps**: tyto obchody jdou
     proti hned od vstupu a do plusu se téměř nedostanou.
   - MAE ≈ −29 bps a náklad 9 bps dávají net ≈ −38, takže stop je zhruba 29 bps od vstupu.
2. **Výhry jsou malé vůči stopům.**
   - TP a DYNAMIC_TARGET_EXIT (299) mají +33 až +37 bps.
   - Poměr výhra/ztráta ≈ 1, tedy bod zvratu je WR ≈ 50 % mezi stopy a cíli. Ve skutečnosti je 299 výher
     proti 523 stopům.
3. **TIMEOUT (582) ≈ přesně náklad** (−9 bps, medián MFE 10 bps): bez pohybu.
4. HARD_STOP_STRUCTURAL (520) je skoro nula (−1,7 bps, MFE 17), funguje spíš jako ochrana zisku.
5. TREND_INVALIDATED (132) −17 bps, medián MFE 3,3: také „špatně od začátku“.
6. Rozdíly mezi symboly, směry a režimy jsou malé (−7 až −11 bps), nikde kladné. SIDEWAYS −7,2, SOL/BNB
   −7,1/−7,2.
7. Celkem **35 % obchodů má MFE ≥ 18 bps** (2× náklad). Pohyb tedy existuje, ale výběr vstupu nerozliší,
   které obchody to budou.
