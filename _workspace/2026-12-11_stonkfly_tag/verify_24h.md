# Ověření po nasazení cooldownu 180 s a výzkumného tagu Stonkfly (měřeno 2026-12-14 ~10:00 UTC)

Zdroj: server read-only. SQLite `mode=ro` + `query_only`, syslog (`/var/log/syslog*`, journal drží jen ~minuty).
Okno: obchody P0.8+ (`paper_source=p0_8_plus_evidence_collection`) otevřené od 2026-12-11 08:05 UTC (~74 h).
Služba běží od 2026-12-11 08:04:22 UTC, MainPID 1953345, PAPER.

## 1. Tag Stonkfly
- **Stonkfly je od 2026-12-11 17:47:56 UTC vypnutý pojistkou:** `[STONKFLY_DISABLED] reason=worker_error:TimeoutError`, `[STONKFLY_ERROR] type=TimeoutError circuit=open`. Od té doby nevznikla žádná predikce ani `shadow_excursion_observations` (poslední: decision 17:42, observation 17:47). Bez restartu se znovu nezapne.
- Do té doby ~11 párů frozen+plastic za hodinu (208 `[STONKFLY_SIGNAL]` za 08:05–17:47).
- **Okno, kdy Stonkfly běžel (08:05–17:47):** 24 BTC obchodů, 21 s tagem = **87,5 %** (cíl ≥ 50 %: **PASS**).
- **Celé okno:** 171 BTC obchodů, 21 s tagem (12,3 %), protože Stonkfly je vypnutý.
- Tagy mimo BTC: 0. Unikátní decision_id 21 a pair_id 21. Obě ID jsou v `shadow_strategy_predictions` (21/21).
- Stáří páru při rozhodnutí (decision − observed): p10 60 s, medián 240 s, p90 300 s. Pásma: ≤10 s 1, 10–60 s 2, >60 s 18.
- `[STONKFLY_CONTEXT] rejected type=ValueError`: ~15× (známý stav `stale` nad 10 s, neblokuje). `STONKFLY_RESEARCH_TAG` chyby: 0.

## 2. Objem a ekonomika
| | n | za den | čistý průměr bps | WR |
|---|---:|---:|---:|---:|
| Epocha před (2026-11-23 → 12-11 08:05) | 5 752 | 313,7 | −7,73 | 36,5 % |
| Po nasazení (12-11 08:05 → 12-14) | 931 | 304,0 | −10,47 | 28,2 % |

- Po dnech vstupu: 12-11 213 (od 08:05), 12-12 293, 12-13 289, 12-14 136 (do ~10 UTC).
- **Cooldown 180 s objem nezvýšil.**
- Limity: `PAPER_PROBE_HOURLY_ENTRIES=30`, `PAPER_PROBE_DAILY_ENTRIES=480`, `PAPER_PROBE_SYMBOL_COOLDOWN_S=180`, `PAPER_MAX_OPEN_POSITIONS=100`, `PAPER_MAX_POSITIONS=50`, `PAPER_MAX_POSITION_AGE_S=900`, `PAPER_LEARNING_CONTROL_FRACTION=1.0`.
- `[PAPER_LEARNING_BUDGET]` uvádí jen `reason=symbol_cooldown` (933× za okno; ve 400 MB dnešního syslogu 55×). Hodinový ani denní limit nebrzdí (304/den < 480).
- Hlášku `max_open` jsme nenašli. Objem tedy omezuje hlavně přísun kandidátů (např. `ECON_BAD_ENTRY_RETURN_TRACE ... weak_ev / weak_score`), ne rozpočet.

## 3. Zdraví
- `Traceback` 2× (2026-12-12 18:36, `asyncio/streams.py __del__` při zavírání streamu). Proces běží dál pod stejným PID, `EMERGENCY_MONITOR` vypsal `CRASH_DETECTED` (falešný poplach).
- `interrupted` 0, `LEARNING_STALL` 0.
- Rozestupy `tick complete`: p50 59,5 s, p99 65,7 s (ze vzorku journalu, 18 ticků). V syslogu 4 520 ticků za ~74 h.
- **`TRADES_PAPER_WRITE_FAILED` 642×** (12-11 155, 12-12 181, 12-13 191, 12-14 115). Chyba: `TypeError: ('Cannot convert to a Firestore Value', TrendFeatures(fast_slope_bps_per_minute=np.float64(...), ...))`. Velká část P0.8+ obchodů se tak nezapíše do Firebase. Lokální SQLite i učení to nezasahuje. Existovalo už 2026-12-10 (78×).
- Velikosti: `shadow_excursion.sqlite` **12,5 GB** (233 397 pozorování, ~54 kB/pozorování, ~250/den, ≈13 MB/den; od 17:47 neroste), `cache.sqlite` 26,6 MB, `v5_trade_outbox.sqlite` 6,9 MB. Disk `/`: 38 GB, použito 22 GB, volných 14 GB (61 %).
- Syslog: dnes do 10 UTC 1,24 GB nekomprimovaně; denní `.gz` 109–165 MB. Nejčastější řádky: `RDE[...]`, `EV=...`, `coherence`, `SCORE_THRESHOLD` (každý ~6 M za 3 dny).
