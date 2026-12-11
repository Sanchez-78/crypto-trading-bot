"""Centralized Bearer-token auth and bind policy for the dashboard API.

One middleware guards every route. The token is resolved, in order, from:
  1. a systemd credential  ($CREDENTIALS_DIRECTORY/dashboard_api_token)
  2. the DASHBOARD_API_TOKEN env var (development / tests only)

Security contract (SEC-01):
  * constant-time comparison (hmac.compare_digest),
  * token never appears in logs, URLs, or error responses,
  * missing / wrong token -> 401,
  * fail-closed by default: a missing server token returns 503,
  * an explicit local-development opt-out is confined to loopback by default,
  * public unauthenticated access requires a second explicit operator opt-out,
  * the health endpoint is exempt and minimal (no strategy, no metrics),
  * X-Forwarded-For is never trusted for auth decisions.

``DASHBOARD_SECURITY_ENABLED=0`` remains a deliberate development escape hatch.
An operator can explicitly allow public unauthenticated access by ALSO setting
``DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1``. Both executable
entrypoints must call :func:`resolve_bind_host`; the systemd unit also pins the
listener to numeric loopback.  ``DASHBOARD_AUTH_DISABLED`` is retained only for
backwards-compatible diagnostics and cannot bypass an enabled posture.
"""
import hmac
import ipaddress
import logging
import os

log = logging.getLogger(__name__)

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
DEFAULT_EXEMPT = ("/healthz",)
DEFAULT_BIND_HOST = "127.0.0.1"


def security_enabled() -> bool:
    """Return whether authentication is enforced; unknown values fail closed."""
    raw_value = os.getenv("DASHBOARD_SECURITY_ENABLED")
    if raw_value is None:
        return True
    return str(raw_value).strip().lower() not in _FALSE


def auth_disabled() -> bool:
    return str(os.getenv("DASHBOARD_AUTH_DISABLED", "")).strip().lower() in _TRUE


def load_api_token() -> str | None:
    """Return the configured server token, or None if none is set.

    Never logs the token value.
    """
    cred_dir = os.getenv("CREDENTIALS_DIRECTORY")
    if cred_dir:
        cred_path = os.path.join(cred_dir, "dashboard_api_token")
        try:
            if os.path.exists(cred_path):
                with open(cred_path) as f:
                    tok = f.read().strip()
                if tok:
                    return tok
        except OSError:
            log.warning("dashboard_api_token credential present but unreadable")
    tok = os.getenv("DASHBOARD_API_TOKEN", "").strip()
    return tok or None


def _is_loopback_host(host: str) -> bool:
    """Classify a bind host without DNS or any external lookup.

    SEC-01-E: the literal string "localhost" is deliberately NOT special-cased
    as loopback here. Whether "localhost" actually resolves only to loopback
    addresses depends on host-local DNS/hosts-file configuration that this
    function cannot verify without introducing a DNS side effect (explicitly
    disallowed for this check). Treating the literal string as automatically
    safe would let a misconfigured or poisoned resolver silently widen the
    insecure local-dev bind mode to a non-loopback listener. Only addresses
    that are numerically, unconditionally loopback (127.0.0.0/8, ::1) --
    optionally bracketed IPv6 -- are accepted here. A caller that wants
    "localhost" must resolve it to a concrete address itself, or fall through
    to the same enforced-auth-and-token path any other non-numeric-loopback
    host requires.
    """
    normalized = host.strip().lower()
    if normalized.startswith("[") and normalized.endswith("]"):
        normalized = normalized[1:-1]
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _normalize_bracketed_host(host: str) -> str:
    """SEC-01 (evidence-closure delta session): `_is_loopback_host()` only
    ever stripped brackets to CLASSIFY a host as loopback or not -- it never
    changed what `resolve_bind_host()` actually returned, so a caller
    passing `[::1]` got the bracketed string back unchanged. Brackets are
    URL/URI syntax; whether every downstream socket-bind consumer (Flask's
    `app.run(host=...)`, ultimately `socket.bind()`) accepts a bracketed
    literal was never verified here, and this module does not import
    Flask/socket to check. The documented-safe choice: accept only a
    bracketed NUMERIC IPv6 literal and return its unbracketed canonical
    form (which every socket API unambiguously accepts); reject malformed
    brackets and a bracketed hostname outright rather than guess at bind
    compatibility. A host with no brackets at all is returned unchanged.
    """
    starts = host.startswith("[")
    ends = host.endswith("]")
    if not starts and not ends:
        return host
    if starts != ends:
        raise RuntimeError("malformed bracketed dashboard bind host")
    inner = host[1:-1]
    try:
        parsed = ipaddress.ip_address(inner)
    except ValueError:
        raise RuntimeError(
            "bracketed dashboard bind host is not a valid numeric IP literal"
        ) from None
    if parsed.version != 6:
        # A bracketed IPv4 literal ("[127.0.0.1]") is not valid bind syntax
        # for any socket API this service targets -- reject rather than
        # silently unwrap it.
        raise RuntimeError("bracketed dashboard bind host must be IPv6")
    return str(parsed)


def resolve_bind_host(configured_host: str | None = None) -> str:
    """Resolve and validate the dashboard listener before opening a socket.

    Empty/unset values become numeric loopback. Public access requires auth and
    a configured token unless the operator explicitly selected both opt-outs.
    Error messages intentionally contain no token value.
    A bracketed numeric IPv6 literal is normalized to its unbracketed form;
    malformed brackets or a bracketed non-IP value are rejected fail-closed
    (see _normalize_bracketed_host).
    """
    if configured_host is None:
        configured_host = os.getenv("DASHBOARD_BIND_HOST", "")
    host = str(configured_host or "").strip() or DEFAULT_BIND_HOST
    host = _normalize_bracketed_host(host)

    if _is_loopback_host(host):
        return host
    if not security_enabled():
        if str(os.getenv("DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC", "")).strip().lower() in _TRUE:
            return host
        raise RuntimeError(
            "non-loopback dashboard bind requires enforced authentication"
        )
    if not load_api_token():
        raise RuntimeError(
            "non-loopback dashboard bind requires a configured API token"
        )
    return host


def _extract_bearer(authorization: str) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    tok = parts[1].strip()
    return tok or None


def evaluate(authorization_header: str) -> tuple[bool, int, str | None]:
    """Pure auth decision. Returns (allowed, http_status, error_code).

    error_code is a machine-readable string safe to expose (never the token).
    """
    if not security_enabled():
        # The bind validator confines this to loopback unless the operator also
        # explicitly chose DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1.
        return True, 200, None
    if auth_disabled():
        # A hardened posture must not be bypassable by a legacy environment key.
        log.warning("[DASHBOARD_AUTH] DASHBOARD_AUTH_DISABLED ignored while "
                    "dashboard security is enabled — auth stays enforced")
    server_token = load_api_token()
    if not server_token:
        return False, 503, "auth_not_configured"
    provided = _extract_bearer(authorization_header or "")
    # Compare as bytes: hmac.compare_digest raises TypeError on a non-ASCII str,
    # which a hostile client could send to force a 500. Bytes compare is still
    # constant-time and degrades a bad token to a clean 401.
    if provided and hmac.compare_digest(provided.encode("utf-8"), server_token.encode("utf-8")):
        return True, 200, None
    return False, 401, "unauthorized"


def install_auth(app, exempt=DEFAULT_EXEMPT):
    """Register the single before_request auth gate on a Flask app."""
    from flask import jsonify, request

    exempt_set = set(exempt)

    @app.before_request
    def _require_bearer_token():
        if request.path in exempt_set:
            return None
        allowed, status, code = evaluate(request.headers.get("Authorization", ""))
        if allowed:
            return None
        # Body carries only a machine-readable code — never the token or a stack.
        return jsonify({"error": code, "degraded": True}), status

    return app
