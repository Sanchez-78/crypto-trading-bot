# Kontrola Stonkfly po běhu research-eval (CPUWeight=20)

Měřeno 2026-12-15 07:01 UTC, jen read-only (systemctl, syslog/gz, SQLite `mode=ro` + `query_only=ON`). Bot PID 3787769 (start 2026-12-14 11:20:21 UTC, NRestarts 0).

## Verdikt: Stonkfly přežil oba běhy research-eval

Běhy podle syslogu:

| Běh | Začátek–konec (UTC) | Výsledek | CPU |
|---|---|---|---|
| 2026-12-14 | 17:47:20–17:48:40 | Finished, Deactivated successfully | 43,65 s |
| 2026-12-15 | 05:47:03–05:48:26 | Result=success, status 0 | 44,65 s |

Signály `STONKFLY_SIGNAL` přímo v oknech běhu: 18 (12-14 17:40–18:30) a 18 (12-15 05:40–06:30).

| Kontrola | 12-14 17:40–24:00 (syslog.1.gz) | 12-15 00:00–07:01 (syslog) |
|---|---|---|
| STONKFLY_DISABLED | 0 | 0 |
| STONKFLY_ERROR | 0 | 0 |
| TimeoutError | 0 | — (DISABLED/ERROR 0) |
| STONKFLY_SIGNAL | 136 | 152 celkem od 12-14 17:40 v aktuálním souboru* |
| Traceback | 0 | 0 |
| TRADES_PAPER_WRITE_FAILED | 0 | 0 |
| interrupted | 0 | 0 |
| real_orders=True | — | 0 |

\* Aktuální `/var/log/syslog` začíná 12-15 00:00, takže 152 jsou signály za 00:00–07:01.

Další počty z aktuálního syslogu (12-15 00:00–07:01): `tick complete` 487, `[PAPER_ENTRY]` 87, `PAPER_TRADE_SAVED` 84.

### `shadow_strategy_predictions`

| Okno | Predikce | Unikátní `decision_id` |
|---|---|---|
| 2026-12-14 17:40–18:30 | 18 | 18 |
| 2026-12-15 05:40–06:30 | 18 | 18 |

V obou oknech běhu research-eval tedy predikce běžely dál.

`max(decision_ms)` = 2026-12-15T06:59:32Z, tj. 164 s před měřením.

## CPUWeight

- Unit `cryptomaster-research-eval`: `CPUWeight=20`, platí drop-in `90-cpu-weight.conf`.
- Hodnotu `cpu.weight` v cgroup během běhu jsem neviděl. Běh trvá jen ~83 s, takže cgroup po něm už neexistuje. Doklad je efektivní vlastnost unitu přes systemd.

## Závěr

- Opakování výpadku z 2026-12-11 se zatím neobjevilo: 2 běhy, 0 výpadků. Příčina timeoutu ale zůstává neověřená, CPUWeight=20 může být jen jedno z možných vysvětlení.
- Restart není potřeba a Codex nemusí nic rozhodovat.
- Dál sledovat `STONKFLY_DISABLED` po každém běhu. Pojistka (circuit breaker) se sama neobnoví.

## DODATEK (2026-12-15 08:35 UTC): Stonkfly přece spadl, ale ne kvůli research-eval

- V 07:05:55 UTC zalogoval `STONKFLY_DISABLED reason=worker_error:TimeoutError`, tedy 4 minuty po této kontrole.
- Nejpravděpodobnějším spouštěčem je moje vlastní read-only SSH kontrola. Session 07:02:37–07:06:24 spotřebovala 128 s CPU na `zcat`/`grep` přes celý syslog.
- Závěr „přežil“ platí jen pro oba běhy research-eval.
- Důkazy a rozhodnutí: `_workspace/2026-12-15_stonkfly_timeout2/`.
