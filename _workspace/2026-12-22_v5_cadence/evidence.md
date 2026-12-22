# Evidence: V5 periodic writes (2026-12-22)

## Measured writes per day (12-16 13:47 → ~12-22 00:00)
Source: `FIRESTORE_READ_TRACE_SUMMARY`, cumulative since PID 783922 started, ≈ 5.43 days.

| Call site | Total | Per day |
|---|---|---|
| `v5_legacy_bridge/firebase_client_wrapper.py:62` (all V5 writes) | 49,249 | **≈ 9,070** |
| `firebase_client.py:2168` | 3,782 | ≈ 697 |
| `firebase_client.py:2245` | 3,782 | ≈ 697 |
| `firestore_v1/collection.py:134` (`.add`) | 1,932 | ≈ 356 |
| `firebase_client.py:2154` | 1,533 | ≈ 282 |
| `firebase_client.py:1293` | 1,533 | ≈ 282 |
| `firebase_client.py:1446` | 1,518 | ≈ 280 |
| `firebase_client.py:1565` | 757 | ≈ 139 |

- **Total ≈ 11,800 writes/day** against the 20k Firebase limit.
- The V5 internal cap is 10,000 (`v5_legacy_bridge/config.py:30`). The V5 counter in `src/runtime/v5_quota_usage.sqlite` reads 8,969–9,136 per day.

## V5 log lines in syslog for 12-21
- `V5_BRIDGE_READINESS_METRICS`: 2,772
- `V5_BRIDGE_DASHBOARD_PUBLISH`: 2,771
- `V5_BRIDGE_QUOTA_STATE`: 2,677
- `V5_BRIDGE_OPEN_SAVED` / `V5_BRIDGE_CLOSE_SAVED`: ~340 each

So about 8,300 periodic writes, from the 30 s branch at `bot2/main.py:2080+`, which uses `DASHBOARD_SNAPSHOT_INTERVAL = 30`. The constant `QUOTA_SNAPSHOT_INTERVAL_S = 300` in `v5_legacy_bridge/config.py:57` is not used on this path.

## Consumers
- **Android app (`C:\Projects\CryptoMaster_app\src`, last commit 2026-11-26):** reads `metrics/latest`, `app_metrics/latest`, `dashboard_snapshot/latest`, `signal_summary/latest`, `trades`, `trades_paper` and `server_local_backups/paper_adaptive_learning_state.json`. **No reference to `v5_*`**, so `v5_dashboard/current`, `v5_readiness/current` and `v5_quota/{date}` are not read by the app.
- **Server repo:** no Python/JS reader of these paths outside the writer itself.
- Codex P0 audit: the V5 contract allows a 60 s cadence for readiness and quota (`docs/V5_ANDROID_METRICS_CONTRACT.md:139`).

## KEEP pravidlo po nasazení (doplněno 2026-12-22 na žádost paralelní relace)
- Periodické zápisy V5 klesnou přibližně na polovinu (cíl: V5 celkem ≤ 6 500/den při přepočtu na dvojnásobný objem).
- Outbox neroste.
- `dashboard_snapshot/latest` a data pro Android zůstávají čerstvá do 60 s: stáří `generated_at` ≤ 60 s, bez nárůstu přechodů do stavu zastaralých dat.
- Žádné nové chyby a tracebacky.
