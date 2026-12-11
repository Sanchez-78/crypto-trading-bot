# PROJECT: HF-Quant 5.0 (Stabilized)

## ROLE
Senior Python Engineer focused on high-frequency algorithmic trading.

## RULES
- Do NOT overengineer.
- Keep modules small and clear. Stateless wherever possible.
- Always use standard `event_bus` for cross-component signaling.
- Maintain persistent learning state via `firebase_client`.

## MASTER DOCUMENTATION
For detailed context, logic, and architecture, refer to:
- [ARCHITECTURE.md](file:///c:/Projects/CryptoMaster_srv/ARCHITECTURE.md) (High-level design & Data flow)
- [src/services/README.md](file:///c:/Projects/CryptoMaster_srv/src/services/README.md) (Service layer map)
- [src/services/LOGIC.md](file:///c:/Projects/CryptoMaster_srv/src/services/LOGIC.md) (Mathematical models & Calibration)
- [bot2/README.md](file:///c:/Projects/CryptoMaster_srv/bot2/README.md) (Runtime orchestration & Auditor)

## DASHBOARD (Flask, systemd)
- Authoritative unit: `systemd/cryptomaster-dashboard.service` (separate from `cryptomaster.service`). `deploy/cryptomaster-dashboard.service` is stale, never install it.
- NEVER add Gunicorn/WSGI/supervisor wrappers; run Flask directly per the unit's ExecStart (check the file).
- Before deploying: `curl http://localhost:5001/api/dashboard/metrics`.
- Bot deploys don't restart the dashboard; if numbers look frozen, `systemctl restart cryptomaster-dashboard` (see `_workspace/05_dashboard_staleness_intake.md`).

---

## HARNESS: Evidence-Based Development

**Goal:** Prevent patch treadmill by enforcing evidence-first workflow + multi-agent safety gates.

**Trigger:** Report any bug, ask for code change, or request feature → Invoke `evidence-based-patch-orchestrator` skill

**Critical rule:** No patch without forensic evidence. No deployment without all agent approvals.

**Autonomous monitoring loop:** entry point is the `autonomous-monitoring-loop` skill ("spusť autonomní monitoring", "fix bot sám", "opravuj chyby automaticky"); goal WR > 50% + P&L > 0%. Agents and skills: `.claude/agents/`, `.claude/skills/`.

## WORKFLOW
- If logic is complex → Document in [LOGIC.md](file:///c:/Projects/CryptoMaster_srv/src/services/LOGIC.md).

## RTK (Token Optimization)
For long/noisy outputs, use RTK to compress context for Claude/Codex analysis.

**Reference:** See [RTK_CONFIG.md](file:///c:/Projects/CryptoMaster_srv/RTK_CONFIG.md) for detailed workflow patterns and critical command examples for trade exit analysis, canonical state verification, Firebase quota monitoring, and event bus health checks.

**Snapshot Tool:** Run `.\rtk_snapshot.ps1` to capture all diagnostics at once.
