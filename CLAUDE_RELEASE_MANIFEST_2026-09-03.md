# Release manifest — 2026-09-03

## Scope

Working-tree candidate only; **not deployed**. The files contain pre-existing
dirty changes and therefore this manifest is evidence, not a release approval.

## SHA-256 snapshot

| File | SHA-256 |
|---|---|
| `src/services/paper_trade_executor.py` | `DC6FB73447306F0019CE7D1E641E49BDE62250DFFBFE485D29728F0787CA4C2F` |
| `src/services/realtime_decision_engine.py` | `044E7C5DF1FDCA06FD69833AA72302F4771E26649C174042A17CBC2FD0999DC9` |
| `src/services/trade_executor.py` | `FA471E9A479482DD3CE7B3063AB9BAB2928524A7A98833A7E63B952DB0CF1BF0` |
| `src/services/dashboard_web.py` | `6022E019AD977C1AC6F3779EB0566538FFCE87253AC2AC2A6F931CA598C19A3C` |

## Verification

- Targeted paper/STATE/ROUTE/P0.8 regression: `42 passed`.
- Dashboard contract: `2 passed`.
- Syntax and whitespace checks: PASS.
- Host deployment: `NOT_RUN`.
- REAL orders/external writes: `0`.

## Gate

`NOT_READY`: dirty-tree ownership is mixed, host SHA differs, and immutable
rollback artifact has not been created.
