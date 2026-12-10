# Codex: proč jsou výhry malé a jak je zvětšit – analýza + rozhodnutí (2026-12-10)

Česky, max. ~600 slov. Nic neměň v repu. **Výpočty proveď sám** (read-only sandbox: smíš spouštět Python, který jen čte; nic nezapisuj, výsledky vypiš na stdout). Uživatel šetří kredity Claude: analýzu i rozhodnutí dělej ty, Claude jen provede výsledek.

## Data (vše v `_workspace/2026-12-10_win_size/`)
- `trades.csv`: 5 320 obchodů P0.8+ probe_v2, epocha od 2026-11-23 (sloupce: trade_id,symbol,side,learning_source,regime,entry_ts,exit_ts [s],entry_price,exit_price,pnl_pct [%, net, ×100 = bps],exit_reason,mfe_gross_bps,mae_gross_bps,time_to_mfe_ms,time_to_mae_ms). MFE/MAE jsou měřené jen do výstupu.
- `klines/<SYM>.json`: veřejné 1m svíčky Binance USDM `[[open_ms,o,h,l,c],…]`, 2026-11-23 → 2026-12-10 ~12:50 UTC, 7 symbolů.
- `win_size_out.txt`: můj souhrn (WR 37 %, avg win +25,2, avg loss −26,6, payoff 0,95; výstupy: DYNAMIC_TARGET_EXIT 992× +37,3 / MFE 46; TP 247× +31,1; HARD_STOP_VOLATILITY 1 437× −39,7 / MFE 8,9; HARD_STOP_STRUCTURAL 1 033× −1,3 / MFE 20,1; TIMEOUT 991× −8,5; medián držení 4–15 min; MFE 10–20 bps končí ≤0 v 85 %, 20–30 bps v 42 %).
- Logika výstupů: `src/services/dynamic_trend_exit_v1.py` (čti jen podle potřeby, cílené rozsahy). Náklad round-trip 9 bps (citlivost i 15).

## Úkol
1. **Pokračování po výstupu:** pro výherní výstupy (TP, DYNAMIC_TARGET_EXIT) a pro HARD_STOP_STRUCTURAL změř ze svíček příznivý pohyb a cenu za +15/+60/+240 min po `exit_ts` ve směru obchodu (průměr, medián, podíl > 0). Nechávají výstupy peníze na stole?
2. **Kontrafaktuální výstupy na skutečných vstupech** (vstup = entry_price v entry_ts, simulace na 1m high/low; když jsou v jedné svíčce zasaženy stop i cíl, počítej stop): pevný stop jako odhad původního (z dat, např. |MAE| HARD_STOP_VOLATILITY) a varianty: vyšší cíl (60/80/120 bps), trailing stop (aktivace +20/+30, odstup 10/15/25), delší timeout (60/240 min), bez cíle s trailingem. Výběr varianty **jen na 1. polovině dnů**, vyhodnocení na 2. polovině (a obráceně), čistě po 9 i 15 bps, denní bootstrap, podíl výher, průměrná výhra/ztráta, PF, žádný symbol > 50 % zisku.
3. Porovnej se skutečným výsledkem stejných obchodů (−7,46 bps).

## Rozhodni
- `PRICINA`: proč jsou výhry malé (čísla).
- `VERDIKT`: `EXIT_CHANGE_CANDIDATE` (konkrétní varianta s čísly mimo vzorek, splňuje: čistý průměr > 0 po 9 bps na obou polovinách a dolní mez bootstrapu > −2 bps) / `NO_EXIT_FIX` (proč) – pamatuj na dřívější závěr „TIMEOUT dominance = no edge, not geometry“ a zákaz retune bez důkazu.
- `DALSI_KROK`: přesně co má Claude udělat (např. PAPER shadow test varianty, nebo nic), bez změny produkčních TP/SL do dalšího rozhodnutí.
