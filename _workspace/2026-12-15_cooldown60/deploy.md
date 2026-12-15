# Deploy: PAPER_PROBE_SYMBOL_COOLDOWN_S 180 → 60, restoring Stonkfly in the same restart (2026-12-15)

Approved by:
- Codex + Gemini on 2026-12-14 for the volume step (`_workspace/2026-12-14_codex_decision_verify_24h.md` section 2).
- Codex on 2026-12-15 for moving the restart earlier so Stonkfly returns sooner (`codex_decision_shorten.md`). Gemini returned 503 twice.
- Codex on 2026-12-15 for restoring Stonkfly in the same restart (`_workspace/2026-12-15_stonkfly_timeout2/codex_decision.md`).

## Baseline at cooldown 180 (`baseline_180.txt`)

Measured with throttled `scripts/tools/paper_volume_window.py`, bot PID 3787769, window 2026-12-14 11:20:21 to 2026-12-15 09:05 UTC (21.7 h).

| Measure | Value |
|---|---|
| Completed ticks | 1,489 |
| P0.8+ entries | 288 (**19.34 per 100 ticks**) |
| Tick spacing | p50 60 s, p99 63 s, max 66 s |
| `symbol_cooldown` rejections | 340 |
| Traceback / `interrupted` / `TRADES_PAPER_WRITE_FAILED` | 0 / 0 / 0 |
| `PAPER_TRADE_SAVED` | 289 |
| Entry concentration | BTC 22.9 %, ETH 20.1 %, BNB 18.4 %, XRP 16.3 %, SOL 12.2 %, 6 symbols in total |
| Closed P0.8+ trades (by entry time) | n 286, mean −6.38 bps, WR 39.2 % |

Disturbances inside the baseline window:
- Stonkfly was disabled from 07:05:55 UTC (TimeoutError).
- An SSH load ran 07:02–07:06 UTC.

The counterfactual replay from the same logs predicts about +39 % entries at 60 s. This is an upper bound, because the earlier step from 300 to 180 s gave no measurable gain.

## Change
- New drop-in `/etc/systemd/system/cryptomaster.service.d/zzzzzzzzzzzzzzzzz-probe-cooldown-60.conf` (17 z, loaded last):
  ```
  [Service]
  Environment="PAPER_PROBE_SYMBOL_COOLDOWN_S=60"
  ```
- After `daemon-reload`, `systemctl show -p Environment` gives `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`.
- The script waited 30 min for zero open positions and never saw zero. The restart ran at 09:34:26 UTC with 1 open position, which is restored from state.
- The service went active again at 09:34:29 UTC under new PID 118735.

## Verification at 09:34:44 UTC, 15 s after the restart
- Process environment of the new PID: `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`, `TRADING_MODE=paper_train`, `PAPER_LEARNING_CONTROL_FRACTION=1.0`.
- Log counts:

| Line | Count |
|---|---|
| `real_orders=False` | 1 |
| `real_orders=True` | 0 |
| Traceback | 0 |
| `interrupted` | 0 |
| `tick complete` | 1 |
| `STONKFLY_INIT` (frozen_paired, mode=shadow) | 1 |
| `PAPER_TRADE_SAVED` | 1 |
| `TRADES_PAPER_WRITE_FAILED` | 0 |
| `[PAPER_LEARNING_STATE_RESTORE]` | 3 |

- A complete frozen + plastic pair and a BTC tag are checked 14 min after the restart (section below).

## Rollback
1. Remove the drop-in.
2. Run `daemon-reload`.
3. Restart the service. The 180 s value from `zzzzzzzzzzzzzzz-probe-cooldown.conf` then applies again.

## 24 h evaluation (per Codex 2026-12-15)

Compare the matching UTC hours of the 21.7 h baseline: 2026-12-15 11:20 to 2026-12-16 09:05 at 60 s against 2026-12-14 11:20 to 2026-12-15 09:05 at 180 s.

**Keep 60 s only if all of these hold:**
- at least 10 % more unique P0.8+ entries per 100 completed ticks;
- documented entries 60 to <180 s after the previous entry on the same symbol;
- every close is paired once positions have run out;
- `interrupted` = 0 and no backlog growth;
- p99 tick spacing at most 10 % higher.

Otherwise revert to 180 s.

Also report candidate supply, symbol concentration and any SSH load during the window.

## Ověření 14 min po restartu (09:48:55 UTC, PID 118735, NRestarts 0)

| Čítač | Hodnota |
|---|---|
| Traceback | 0 |
| `interrupted` | 0 |
| `tick complete` | 17 |
| `[PAPER_ENTRY]` | 4 |
| `PAPER_TRADE_SAVED` | 2 |
| `TRADES_PAPER_WRITE_FAILED` | 0 |
| `real_orders=True` | 0 |
| `symbol_cooldown` | 1 |
| `STONKFLY_INIT` | 1 |
| `STONKFLY_SIGNAL` | 6 |
| `STONKFLY_DISABLED` / `STONKFLY_ERROR` | 0 / 0 |

- **Stonkfly:** první úplný pár frozen + plastic přišel v 09:35:45. Stonkfly je obnovený.
- **BTC tag:** od restartu se zatím neuzavřel žádný BTC obchod. Ověří se při 24h vyhodnocení.
