# Dashboard deployment

Use `scripts/dashboard_service.py` as root on the Linux host. It leaves the
trading service running, provisions a separate dashboard reader, and tests a
candidate service on loopback port 15001 before replacing the production unit.
The dashboard keeps its separate `/opt/dashboard_venv` and direct Flask entrypoint.

The user's current choice is public web/API without authentication:

```sh
cd /opt/cryptomaster
python3 scripts/dashboard_service.py install --public-unauthenticated
python3 scripts/dashboard_service.py verify
```

This creates no token. The explicit profile clears `LoadCredential`, binds
`0.0.0.0:5001`, and sets both `DASHBOARD_SECURITY_ENABLED=0` and
`DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1`. The process still runs under
`cryptomaster-dashboard` with a read-only filesystem and no capabilities.
The profile persists in `/etc/cryptomaster/dashboard-deployment.json` so later
restore/repair runs preserve it. The base unit retains protected defaults.

## Consolidating the existing host drop-in

Read-only inspection on 2026-09-23 found one existing dashboard drop-in:
`/etc/systemd/system/cryptomaster-dashboard.service.d/zz-paper-learning.conf`.
Its sole active directive is `Environment=TRADING_MODE=paper_train`; SHA-256 is
`80699067c4807c0666cd4521632a2d79b96c94c871e7cda6f2f345c0266d0d73`.
The tracked base unit now includes that setting and explicitly disables both
real-order flags. Consolidate it as part of the root deployment transaction:

1. Back up the currently installed unit, the entire dashboard drop-in directory
   and any deployment-profile configuration in the release rollback directory.
2. Recalculate the drop-in hash immediately before changing it. If it differs
   from the value above, stop this consolidation and inspect the newer content.
3. Remove only the verified `zz-paper-learning.conf` from the active drop-in
   directory, retaining its rollback copy. Run `systemctl daemon-reload`.
   Do not restart the dashboard at this stage; its existing process stays up.
4. Run `scripts/dashboard_service.py install --public-unauthenticated`, then
   `scripts/dashboard_service.py verify`. The installer creates the reviewed
   `20-access-profile.conf`; unexpected additional drop-ins are still rejected.
5. If installation fails, restore the backed-up legacy drop-in and original unit,
   run `systemctl daemon-reload`, and verify the prior service. If new application
   code caused the failure, the release rollback must restore that code too;
   the dashboard installer restores systemd files, not the source tree.

After success, effective `systemctl show` must report the non-root dashboard
user, read-only sandbox, paper mode and both disabled real-order flags.
HTTP on port 5001 remains public and accepts unauthenticated metrics requests,
as explicitly requested. No host mutation was performed during this review.

Provisioning requires `setfacl`, a working external dashboard virtualenv, the
application, and its current JSON/SQLite state. It grants access to an exact
allowlist, not `.env` or credential files. The `data`, `server_local_backups`
and `local_learning_storage` directories inherit the dashboard group. Atomic
state writers must keep group-read mode `0640` on replacement files; default
directory ACLs alone do not overcome a temporary file created with mode `0600`.

The installer rejects unknown systemd drop-ins. It preserves the prior unit
and access profile if the candidate or production HTTP verification fails.
Backups of the prior unit remain in `/etc/systemd/system`. A failed install
returns nonzero; it does not silently claim recovery. Local tests cover both
failure stages and the saved-profile behavior. Actual systemd/ACL behavior
requires the Linux deployment smoke check, not just the Windows test suite.

To enable authentication later, supply an existing client token in a root-owned
`0600` file and an HTTPS origin which already reaches the API, or select the
SSH tunnel explicitly:

```sh
python3 scripts/dashboard_service.py install --protected \
  --credential-file /etc/cryptomaster/dashboard_api_token \
  --ingress-url https://dashboard.example.com
```

The tool does not create a reverse proxy, generate/rotate credentials, or print
the token. Protected verification requires authenticated metrics and rejects
anonymous requests. HTTP redirects are not followed with a bearer token.
Systemd loads the protected token from its credential store; see the
[official systemd credential documentation](https://github.com/systemd/systemd/blob/main/docs/CREDENTIALS.md).
