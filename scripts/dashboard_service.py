#!/usr/bin/env python3
"""Provision, verify and install the dashboard without exposing its API token.

No credential is generated or rotated here. The protected profile requires an
existing client token and HTTPS ingress (or SSH tunnel). The explicitly selected
public-unauthenticated profile requires neither and records this operator choice.
Only the dashboard service is restarted. The trading bot is never touched.
"""
from __future__ import annotations

import argparse
import configparser
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

APP = Path("/opt/cryptomaster")
VENV = Path("/opt/dashboard_venv")
USER = "cryptomaster-dashboard"
UNIT = "cryptomaster-dashboard.service"
CANDIDATE = "cryptomaster-dashboard-candidate.service"
CREDENTIAL = Path("/etc/credstore/dashboard_api_token")
CONFIG = Path("/etc/cryptomaster/dashboard-deployment.json")
PROFILE = Path("/etc/systemd/system/cryptomaster-dashboard.service.d/20-access-profile.conf")
UNIT_DIR = Path("/etc/systemd/system")
CANDIDATE_FILE = Path("/run/systemd/system") / CANDIDATE
METRICS = "/api/dashboard/metrics"
STATE_FILES = (
    "data/paper_open_positions.json",
    "server_local_backups/paper_adaptive_learning_state.json",
    "local_learning_storage/cache.sqlite",
)
OPTIONAL_STATE_FILES = ("local_learning_storage/performance_epoch.json",)


class DeploymentError(RuntimeError):
    """Safe operator-facing error: never include a credential or HTTP body."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        # A bearer credential must never follow a redirect to another host.
        return None


def credential(path: Path) -> str:
    try:
        meta = path.lstat()
        if not stat.S_ISREG(meta.st_mode):
            raise DeploymentError("Credential must be a regular file, not a symlink")
        if os.name == "posix" and (meta.st_uid != 0 or stat.S_IMODE(meta.st_mode) & 0o077):
            raise DeploymentError("Credential must be root-owned with mode 0600 or 0400")
        token = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        raise DeploymentError("Credential is missing or unreadable") from None
    if not token or len(token) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise DeploymentError("Credential must be a nonempty printable ASCII bearer token")
    return token


def ingress_url(value: str) -> str:
    parts = urlsplit(value)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment
            or parts.path not in ("", "/")):
        raise DeploymentError("Ingress must be an HTTPS origin without credentials, path or query")
    return value.rstrip("/")


def http_json(base: str, path: str, token: str | None = None) -> tuple[int, dict]:
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(base + path, headers=headers), timeout=5) as response:
            status, body = response.status, response.read(2_000_001)
    except HTTPError as exc:
        status, body = exc.code, exc.read(2_000_001)
    except (OSError, URLError, ValueError):
        raise DeploymentError("Dashboard HTTP request failed") from None
    try:
        value = json.loads(body) if len(body) <= 2_000_000 else None
    except (ValueError, UnicodeError):
        value = None
    return status, value if isinstance(value, dict) else {}


def verify(base: str, token: str | None, require_auth: bool = True) -> None:
    code, health = http_json(base, "/healthz")
    if code != 200 or not health:
        raise DeploymentError("Dashboard health endpoint is not healthy JSON")
    code, metrics = http_json(base, METRICS, token)
    if code != 200 or not metrics or metrics.get("error") or metrics.get("degraded"):
        raise DeploymentError("Authenticated dashboard metrics are unavailable or degraded")
    if require_auth and http_json(base, METRICS)[0] not in (401, 403):
        raise DeploymentError("Dashboard metrics are accessible without authentication")


def run(*args: str) -> str:
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        # systemctl diagnostics can contain inherited Environment= secrets.
        raise DeploymentError(f"Command failed: {Path(args[0]).name} (exit {result.returncode})")
    return result.stdout.strip()


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".dashboard-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            if hasattr(os, "fchmod"):
                os.fchmod(stream.fileno(), mode)
            else:  # Local deployment regression tests also run on Windows.
                os.chmod(temporary, mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def ensure_host() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise DeploymentError("Provisioning requires root on the Linux systemd host")
    for command in ("systemctl", "systemd-analyze", "runuser", "setfacl", "getent", "useradd", "groupadd"):
        if shutil.which(command) is None:
            raise DeploymentError(f"Required host command is missing: {command}")
    if not Path("/run/systemd/system").is_dir():
        raise DeploymentError("systemd is not running on this host")
    if not (VENV / "bin/python3").is_file() or not (APP / "start_flask_dashboard.py").is_file():
        raise DeploymentError("Dashboard application or external virtualenv is missing")


def provision_reads() -> None:
    import grp
    import pwd
    try:
        grp.getgrnam(USER)
    except KeyError:
        run("groupadd", "--system", USER)
    try:
        account = pwd.getpwnam(USER)
        if account.pw_uid == 0 or account.pw_gid != grp.getgrnam(USER).gr_gid:
            raise DeploymentError("Existing dashboard account has unexpected UID/GID")
    except KeyError:
        run("useradd", "--system", "--gid", USER, "--home-dir", "/nonexistent",
            "--no-create-home", "--shell", "/usr/sbin/nologin", USER)
    gid = grp.getgrnam(USER).gr_gid
    # Exact allowlist: never recursively grant access to .env, .git or keys.
    for parent in (APP, APP / "data", APP / "server_local_backups", APP / "local_learning_storage"):
        if parent.is_symlink() or not parent.is_dir():
            raise DeploymentError("Required data directory is absent or is a symlink")
        run("setfacl", "-m", f"u:{USER}:rx", str(parent))
        if parent != APP:
            os.chown(parent, -1, gid)
            os.chmod(parent, stat.S_IMODE(parent.stat().st_mode) | stat.S_ISGID)
            run("setfacl", "-m", f"d:u:{USER}:r-x", str(parent))
    for relative in (*STATE_FILES, *OPTIONAL_STATE_FILES):
        path = APP / relative
        if relative in OPTIONAL_STATE_FILES and not path.exists():
            continue
        if not path.is_file() or path.is_symlink():
            raise DeploymentError(f"Required dashboard state file is absent: {relative}")
        os.chown(path, -1, gid)
        os.chmod(path, stat.S_IMODE(path.stat().st_mode) | stat.S_IRGRP)
        run("setfacl", "-m", f"u:{USER}:r", str(path))
    # SQLite WAL/SHM are needed for a current read-only view when present.
    for suffix in ("-wal", "-shm"):
        path = APP / (STATE_FILES[-1] + suffix)
        if path.exists():
            if path.is_symlink():
                raise DeploymentError("SQLite sidecar must not be a symlink")
            run("setfacl", "-m", f"u:{USER}:r", str(path))


def check_reads() -> None:
    files = [APP / "start_flask_dashboard.py", *(APP / p for p in STATE_FILES),
             *(APP / p for p in OPTIONAL_STATE_FILES if (APP / p).exists())]
    # Run as the actual account; root's access is not proof of service access.
    code = "import sys; [open(p, 'rb').close() for p in sys.argv[1:]]"
    run("runuser", "-u", USER, "--", str(VENV / "bin/python3"), "-c", code, *map(str, files))


def wait_verified(base: str, token: str | None, service: str, require_auth: bool = True) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            run("systemctl", "is-active", "--quiet", service)
            verify(base, token, require_auth)
            return
        except DeploymentError:
            time.sleep(1)
    raise DeploymentError("Dashboard did not pass authenticated verification within 45 seconds")


def access_profile(public_unauthenticated: bool) -> str:
    if public_unauthenticated:
        return (
            "[Service]\n"
            "# Explicit operator choice: public web/API without authentication.\n"
            "LoadCredential=\n"
            'Environment="DASHBOARD_SECURITY_ENABLED=0"\n'
            'Environment="DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1"\n'
            'Environment="DASHBOARD_BIND_HOST=0.0.0.0"\n'
        )
    return (
        "[Service]\n"
        'Environment="DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=0"\n'
    )


def install(token: str | None, ingress: str | None, tunnel_only: bool,
            public_unauthenticated: bool = False) -> None:
    ensure_host()
    if not public_unauthenticated and not ingress and not tunnel_only:
        raise DeploymentError("Configure an existing HTTPS ingress or explicitly choose SSH-tunnel-only access")
    if ingress:
        # Confirm the existing client route before replacing a public listener.
        # Its auth contract is checked again after the new unit starts.
        verify(ingress, token, require_auth=False)
    source = APP / "systemd" / UNIT
    content = source.read_text(encoding="utf-8")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read_string(content)
    if parser["Service"].get("User") != USER or 'DASHBOARD_BIND_HOST=127.0.0.1' not in content:
        raise DeploymentError("Tracked dashboard unit does not match the protected service contract")
    # Reject overriding drop-ins instead of pretending the base unit is effective.
    dropins = run("systemctl", "show", UNIT, "--property=DropInPaths", "--value").split()
    if any(path != str(PROFILE) for path in dropins):
        raise DeploymentError("Dashboard has systemd drop-ins; review and consolidate them before installation")
    provision_reads()
    check_reads()
    if not public_unauthenticated:
        if token is None:
            raise DeploymentError("Protected profile requires a configured token")
        atomic_write(CREDENTIAL, (token + "\n").encode())
    candidate = CANDIDATE_FILE
    if candidate.exists():
        raise DeploymentError("Candidate unit already exists; inspect it before retrying")
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 15001))
        except OSError:
            raise DeploymentError("Candidate dashboard port 15001 is in use") from None
    destination = UNIT_DIR / UNIT
    previous = destination.read_bytes() if destination.exists() else None
    previous_profile = PROFILE.read_bytes() if PROFILE.exists() else None
    if previous is not None:
        backup = destination.with_name(UNIT + f".backup-{time.time_ns()}")
        atomic_write(backup, previous)
    replaced = False
    try:
        candidate_content = content + "\n" + access_profile(public_unauthenticated)
        # Candidate is always loopback, even for the public production profile.
        candidate_content += '\nEnvironment="DASHBOARD_BIND_HOST=127.0.0.1"\n'
        candidate_content = candidate_content.replace('DASHBOARD_PORT=5001', 'DASHBOARD_PORT=15001')
        candidate_content = candidate_content.replace("Restart=always", "Restart=no")
        atomic_write(candidate, candidate_content.encode(), 0o644)
        run("systemd-analyze", "verify", str(candidate))
        run("systemctl", "daemon-reload")
        run("systemctl", "start", CANDIDATE)
        wait_verified("http://127.0.0.1:15001", token, CANDIDATE, not public_unauthenticated)
        # Set replaced first so a failed second write also restores the first.
        replaced = True
        atomic_write(destination, content.encode(), 0o644)
        atomic_write(PROFILE, access_profile(public_unauthenticated).encode(), 0o644)
        run("systemctl", "daemon-reload")
        run("systemctl", "restart", UNIT)
        wait_verified("http://127.0.0.1:5001", token, UNIT, not public_unauthenticated)
        if ingress:
            verify(ingress, token, not public_unauthenticated)
        atomic_write(CONFIG, json.dumps({"ingress_url": ingress, "ssh_tunnel_only": tunnel_only,
                                       "public_unauthenticated": public_unauthenticated}).encode())
    except Exception:
        if replaced:
            if previous_profile is None:
                PROFILE.unlink(missing_ok=True)
            else:
                atomic_write(PROFILE, previous_profile, 0o644)
            if previous is None:
                destination.unlink(missing_ok=True)
            else:
                atomic_write(destination, previous, 0o644)
            run("systemctl", "daemon-reload")
            run("systemctl", "restart", UNIT)
        raise
    finally:
        subprocess.run(["systemctl", "stop", CANDIDATE], capture_output=True)
        candidate.unlink(missing_ok=True)
        subprocess.run(["systemctl", "daemon-reload"], capture_output=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "install"))
    parser.add_argument("--credential-file", type=Path)
    parser.add_argument("--ingress-url")
    parser.add_argument("--ssh-tunnel-only", action="store_true")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--public-unauthenticated", action="store_true",
                         help="explicitly permit public web/API access without authentication")
    profile.add_argument("--protected", action="store_true", help="switch back to the protected profile")
    parser.add_argument("--base-url", default="http://127.0.0.1:5001", help="verify only")
    args = parser.parse_args(argv)
    try:
        config = json.loads(CONFIG.read_text()) if CONFIG.is_file() else {}
        public = args.public_unauthenticated or (not args.protected and config.get("public_unauthenticated", False))
        ingress = args.ingress_url or config.get("ingress_url")
        ingress = ingress_url(ingress) if ingress else None
        token_path = args.credential_file or next((path for path in (
            CREDENTIAL, Path("/etc/cryptomaster/dashboard_api_token")
        ) if path.is_file()), CREDENTIAL)
        token = None if public else credential(token_path)
        if args.action == "verify":
            if args.base_url not in ("http://127.0.0.1:5001", "http://127.0.0.1:15001"):
                ingress_url(args.base_url)
            verify(args.base_url.rstrip("/"), token, not public)
            print("Dashboard verified: healthy JSON and metrics; access profile="
                  + ("public-unauthenticated" if public else "protected"))
        else:
            install(token, ingress, args.ssh_tunnel_only or config.get("ssh_tunnel_only", False), public)
            print("Dashboard installed and verified; trading service untouched")
        return 0
    except (DeploymentError, OSError, ValueError, configparser.Error) as exc:
        message = str(exc) if isinstance(exc, DeploymentError) else "Dashboard deployment configuration or filesystem operation failed"
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
