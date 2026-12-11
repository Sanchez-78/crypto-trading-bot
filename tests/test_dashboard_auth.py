"""SEC-01 — dashboard authentication, bind, and systemd hardening gates."""

import ast
from collections import defaultdict
from pathlib import Path
import shlex

import pytest

import src.services.dashboard_auth as da


REPO = Path(__file__).resolve().parents[1]
TOKEN = "s3cr3t-token-value-not-in-repo"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in (
        "DASHBOARD_API_TOKEN",
        "DASHBOARD_AUTH_DISABLED",
        "DASHBOARD_BIND_HOST",
        "DASHBOARD_SECURITY_ENABLED",
        "DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC",
        "CREDENTIALS_DIRECTORY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "1")


# -- Pure authentication decisions -----------------------------------------


def test_security_is_enabled_by_default(monkeypatch):
    monkeypatch.delenv("DASHBOARD_SECURITY_ENABLED", raising=False)
    assert da.security_enabled() is True
    assert da.evaluate("") == (False, 503, "auth_not_configured")


def test_unknown_security_value_fails_closed(monkeypatch):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "typo")
    assert da.security_enabled() is True
    assert da.evaluate("")[0] is False


def test_explicit_insecure_mode_is_limited_to_loopback(monkeypatch):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    assert da.security_enabled() is False
    assert da.resolve_bind_host("127.0.0.1") == "127.0.0.1"
    assert da.evaluate("") == (True, 200, None)


def test_no_token_configured_fails_closed():
    assert da.evaluate("Bearer whatever") == (False, 503, "auth_not_configured")


def test_missing_authorization_header_401(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.evaluate("") == (False, 401, "unauthorized")


def test_wrong_token_401(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.evaluate("Bearer not-the-token") == (False, 401, "unauthorized")


def test_correct_token_200(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.evaluate(f"Bearer {TOKEN}") == (True, 200, None)


def test_auth_disabled_is_ignored_when_security_is_enabled(monkeypatch):
    monkeypatch.setenv("DASHBOARD_AUTH_DISABLED", "1")
    assert da.evaluate("") == (False, 503, "auth_not_configured")

    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.evaluate("")[0] is False
    assert da.evaluate(f"Bearer {TOKEN}")[0] is True


def test_malformed_authorization_header(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    for header in ("Basic abc", "Bearer", "Bearer  ", TOKEN, f"bearer {TOKEN}x"):
        assert da.evaluate(header)[0] is False, header
    assert da.evaluate(f"bearer {TOKEN}")[0] is True


def test_non_ascii_token_denied_not_crashed(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.evaluate("Bearer tökén-ünïcödé-☠") == (
        False,
        401,
        "unauthorized",
    )


def test_credential_file_preferred(monkeypatch, tmp_path):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    (tmp_path / "dashboard_api_token").write_text(TOKEN + "\n", encoding="utf-8")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", "env-token-should-lose")
    assert da.load_api_token() == TOKEN


def test_uses_constant_time_comparison():
    source = (REPO / "src/services/dashboard_auth.py").read_text(encoding="utf-8")
    evaluate_source = source.split("def evaluate", 1)[1].split("def ", 1)[0]
    assert "hmac.compare_digest" in evaluate_source
    assert "==" not in evaluate_source.replace("!=", "")


# -- Bind/auth matrix -------------------------------------------------------


@pytest.mark.parametrize("host", ["127.0.0.1", "127.12.34.56", "::1"])
def test_loopback_bind_allows_explicit_local_dev_mode(monkeypatch, host):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    assert da.resolve_bind_host(host) == host


# -- Bracketed IPv6 (IP1) ----------------------------------------------------


def test_bracketed_loopback_ipv6_normalizes_to_unbracketed(monkeypatch):
    """`[::1]` must resolve identically to `::1` -- SEC-01
    evidence-closure: the pre-fix code classified `[::1]` as loopback via
    _is_loopback_host()'s own bracket-stripping, but returned the ORIGINAL
    bracketed string unchanged, whose socket-bind compatibility was never
    verified. Normalizing to the unbracketed canonical form is the
    documented-preferred, unambiguously socket-compatible choice."""
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    assert da.resolve_bind_host("[::1]") == "::1"


@pytest.mark.parametrize("malformed", ["[::1", "::1]", "[]"])
def test_malformed_bracketed_host_is_rejected(monkeypatch, malformed):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    with pytest.raises(RuntimeError):
        da.resolve_bind_host(malformed)


def test_bracketed_non_ip_hostname_is_rejected(monkeypatch):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    with pytest.raises(RuntimeError, match="not a valid numeric IP literal"):
        da.resolve_bind_host("[dashboard.example.invalid]")


def test_bracketed_ipv4_is_rejected():
    """A bracketed IPv4 literal is not valid bind syntax for any socket API
    this service targets -- reject rather than silently unwrap it."""
    with pytest.raises(RuntimeError, match="must be IPv6"):
        da.resolve_bind_host("[127.0.0.1]")


def test_public_bracketed_ipv6_rejects_disabled_security(monkeypatch):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    with pytest.raises(RuntimeError, match="requires enforced authentication"):
        da.resolve_bind_host("[2001:db8::1]")


def test_public_bracketed_ipv6_with_auth_and_token_normalizes_and_succeeds(
    monkeypatch,
):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.resolve_bind_host("[2001:db8::1]") == "2001:db8::1"


def test_localhost_literal_is_not_treated_as_insecure_loopback(monkeypatch):
    """SEC-01-E: the literal string "localhost" must NOT be accepted as an
    automatically-safe insecure-local-dev bind value -- unlike a numeric
    loopback address, this function cannot verify without a DNS lookup
    (deliberately not performed) that "localhost" actually resolves only to
    a loopback address on this host. It must instead fall through to the
    same enforced-auth-and-token requirement as any other non-numeric-
    loopback host."""
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    with pytest.raises(RuntimeError, match="requires enforced authentication"):
        da.resolve_bind_host("localhost")


def test_localhost_literal_with_auth_and_token_is_allowed(monkeypatch):
    """Negative control: "localhost" is not banned outright -- it is simply
    not auto-trusted as loopback. With enforced auth and a real token it is
    accepted like any other non-numeric-loopback host."""
    monkeypatch.delenv("DASHBOARD_SECURITY_ENABLED", raising=False)
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.resolve_bind_host("localhost") == "localhost"


@pytest.mark.parametrize(
    "host", ["0.0.0.0", "::", "203.0.113.10", "dashboard.example.invalid"]
)
def test_non_loopback_bind_rejects_disabled_security(monkeypatch, host):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    with pytest.raises(RuntimeError, match="requires enforced authentication"):
        da.resolve_bind_host(host)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "203.0.113.10"])
def test_non_loopback_bind_rejects_missing_token(monkeypatch, host):
    with pytest.raises(RuntimeError, match="requires a configured API token"):
        da.resolve_bind_host(host)


def test_non_loopback_bind_with_auth_and_token_is_allowed(monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.resolve_bind_host("0.0.0.0") == "0.0.0.0"
    assert da.evaluate("")[0] is False
    assert da.evaluate(f"Bearer {TOKEN}")[0] is True


def test_auth_disabled_cannot_bypass_public_bind(monkeypatch):
    monkeypatch.setenv("DASHBOARD_AUTH_DISABLED", "1")
    with pytest.raises(RuntimeError, match="requires a configured API token"):
        da.resolve_bind_host("0.0.0.0")

    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.resolve_bind_host("0.0.0.0") == "0.0.0.0"
    assert da.evaluate("")[0] is False


def test_empty_or_unset_bind_defaults_to_numeric_loopback(monkeypatch):
    monkeypatch.delenv("DASHBOARD_BIND_HOST", raising=False)
    assert da.resolve_bind_host() == "127.0.0.1"
    assert da.resolve_bind_host("") == "127.0.0.1"
    assert da.resolve_bind_host("   ") == "127.0.0.1"


def test_no_argument_call_reads_env_and_fails_closed(monkeypatch):
    """SEC-01-D: the ACTUAL production call path is resolve_bind_host() with
    NO argument (both entrypoints call it that way -- see
    test_entrypoint_calls_bind_resolver_before_run below); prior coverage
    only exercised the explicit-argument form directly. A hostile or
    misconfigured environment (DASHBOARD_BIND_HOST=0.0.0.0,
    DASHBOARD_SECURITY_ENABLED=0) must still fail closed through the
    no-argument path, not just when the host is passed explicitly."""
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "0.0.0.0")
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.delenv("DASHBOARD_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="requires enforced authentication"):
        da.resolve_bind_host()


def test_no_argument_call_reads_env_missing_token_fails_closed(monkeypatch):
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "0.0.0.0")
    monkeypatch.delenv("DASHBOARD_SECURITY_ENABLED", raising=False)
    monkeypatch.delenv("DASHBOARD_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="requires a configured API token"):
        da.resolve_bind_host()


def test_no_argument_call_reads_env_valid_config_succeeds(monkeypatch):
    """Negative control for the no-argument env path."""
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "0.0.0.0")
    monkeypatch.delenv("DASHBOARD_SECURITY_ENABLED", raising=False)
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert da.resolve_bind_host() == "0.0.0.0"


def test_no_argument_call_unreadable_credential_fails_closed_no_fallback(
    monkeypatch, tmp_path
):
    """D1: the credential FILE is present (os.path.exists succeeds) but
    reading it raises PermissionError -- monkeypatched, no real filesystem
    permission manipulation, no real secret. With no fallback
    DASHBOARD_API_TOKEN set, resolve_bind_host() (the actual no-argument
    call shape both entrypoints use) must still fail closed before any
    bind, and the raised exception must not disclose the token value or
    the temp credential path."""
    cred_dir = tmp_path / "creds"
    cred_dir.mkdir()
    cred_path = cred_dir / "dashboard_api_token"
    cred_path.write_text(TOKEN, encoding="utf-8")  # present, but unreadable below

    real_open = open

    def denying_open(path, *args, **kwargs):
        if str(path) == str(cred_path):
            raise PermissionError(f"Permission denied: {path}")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", denying_open)
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(cred_dir))
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "0.0.0.0")
    monkeypatch.delenv("DASHBOARD_SECURITY_ENABLED", raising=False)
    monkeypatch.delenv("DASHBOARD_API_TOKEN", raising=False)  # no fallback env token

    assert da.load_api_token() is None

    with pytest.raises(RuntimeError) as excinfo:
        da.resolve_bind_host()
    message = str(excinfo.value)
    assert "requires a configured API token" in message
    assert TOKEN not in message
    assert str(cred_path) not in message


# -- Middleware integration without production/runtime data ----------------


@pytest.fixture
def client():
    flask = pytest.importorskip("flask")
    test_app = flask.Flask("dashboard-auth-sec01-test")
    da.install_auth(test_app)

    @test_app.get("/healthz")
    def healthz():
        return flask.jsonify({"status": "ok"})

    @test_app.get("/protected")
    def protected():
        return flask.jsonify({"status": "protected"})

    test_app.config["TESTING"] = True
    return test_app.test_client()


def test_healthz_open_and_minimal(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_protected_endpoint_requires_token(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert client.get("/protected").status_code == 401


def test_protected_endpoint_bad_token_401(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    response = client.get("/protected", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_protected_endpoint_good_token_200(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 200


def test_token_never_in_error_body(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {TOKEN}-wrong"}
    )
    assert response.status_code == 401
    assert TOKEN not in response.get_data(as_text=True)


def test_unconfigured_server_fails_closed_503(client):
    response = client.get("/protected")
    assert response.status_code == 503
    assert response.get_json() == {"error": "auth_not_configured", "degraded": True}


# -- Effective systemd configuration ---------------------------------------


def _service_directives(unit_text):
    """Parse the [Service] section of a TRACKED unit FILE only. This makes
    no claim about live/merged systemd configuration (drop-ins, host
    overrides) -- see SEC-01-F in the evidence-closure delta session for
    why "effective"/"effectively" was removed from every claim derived
    from this parser.

    Line continuations (`\\` at end of line, systemd's own syntax for
    wrapping a directive across lines) are NOT supported by this parser.
    Rather than silently mis-parse a continued directive as two separate
    ones, fail loudly if any is present -- correctness over convenience.
    """
    section = None
    directives = defaultdict(list)
    for raw_line in unit_text.splitlines():
        if raw_line.rstrip("\n").endswith("\\"):
            raise AssertionError(
                "unsupported systemd line continuation (`\\`) found -- this "
                "parser does not join continued directives; extend it "
                "deliberately or confirm the unit has none before trusting "
                "this test's claims"
            )
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section == "Service" and "=" in line:
            key, value = line.split("=", 1)
            # SEC-01-F (final-gaps delta session): a prior version of this
            # parser did not strip whitespace around key/value, so
            # "EnvironmentFile = /tmp/x" (spaced) produced the key
            # "EnvironmentFile " (trailing space) -- the absence-check test
            # below looked up the unspaced key and would have silently
            # missed a spaced directive entirely.
            key = key.strip()
            value = value.strip()
            directives[key].append(value)
    return directives


def _single(directives, key):
    assert len(directives[key]) == 1, f"{key} must have one active value"
    return directives[key][0]


def _tracked_unit_environment_assignments(directives):
    """Merge only the `Environment=` lines WITHIN this one tracked unit file
    (last-wins for a repeated key, matching systemd's own semantics for
    multiple `Environment=` lines in a single unit). This is NOT a claim
    about the live/effective process environment: it does not, and cannot,
    account for `EnvironmentFile=`, `PassEnvironment=`, `UnsetEnvironment=`,
    a live drop-in overlay, or anything set outside this file. See
    test_tracked_unit_declares_no_unsupported_environment_directives for
    the explicit absence check that makes this scope limitation safe to
    rely on for THIS unit today.
    """
    merged = {}
    security_assignments = defaultdict(list)
    for value in directives["Environment"]:
        if value.strip() == "":
            # SEC-01-F: real systemd resets ALL prior Environment=
            # assignments when a later Environment= directive's value is
            # empty (systemd.exec(5)). This parser does not model that
            # reset -- fail closed rather than silently produce a merged
            # view that doesn't match what systemd would actually do.
            raise AssertionError(
                "empty Environment= directive found -- this parser does "
                "not model systemd's reset-on-empty-value semantics; "
                "extend it deliberately or confirm the unit has none "
                "before trusting this function's output"
            )
        for assignment in shlex.split(value, posix=True):
            key, separator, setting = assignment.partition("=")
            assert separator, f"invalid Environment assignment: {assignment!r}"
            merged[key] = setting
            if key in {
                "DASHBOARD_BIND_HOST",
                "DASHBOARD_SECURITY_ENABLED",
                "DASHBOARD_AUTH_DISABLED",
            }:
                security_assignments[key].append(setting)
    for key, values in security_assignments.items():
        assert len(values) == 1, f"conflicting {key} assignments: {values!r}"
    return merged


def test_tracked_unit_declares_no_unsupported_environment_directives():
    """SEC-01-F: `_tracked_unit_environment_assignments()` only reads
    `Environment=` lines. If the unit ever gained `EnvironmentFile=`,
    `PassEnvironment=`, or `UnsetEnvironment=`, that parser's output would
    silently stop being a complete picture even of this ONE file, let alone
    the live process. Assert their absence explicitly so a future edit
    adding one of them fails this test instead of silently invalidating
    every claim derived from `_tracked_unit_environment_assignments()`."""
    unit = (REPO / "systemd/cryptomaster-dashboard.service").read_text(
        encoding="utf-8"
    )
    directives = _service_directives(unit)
    for unsupported in ("EnvironmentFile", "PassEnvironment", "UnsetEnvironment"):
        assert not directives.get(unsupported), (
            f"tracked unit now declares {unsupported}= -- "
            f"_tracked_unit_environment_assignments() does not account for "
            f"it; extend the parser before trusting its output again"
        )


def _assert_exec_start_has_no_inline_env_override(directives):
    """SEC-01-F: `_tracked_unit_environment_assignments()` only models
    `Environment=` lines -- it has no idea what precedence an inline
    `env VAR=x ...` wrapper inside ExecStart= would have relative to them.
    Reject rather than silently ignore."""
    exec_start = _single(directives, "ExecStart")
    forbidden = ("/usr/bin/env", " env ", "DASHBOARD_SECURITY_ENABLED=", "DASHBOARD_BIND_HOST=", "DASHBOARD_AUTH_DISABLED=")
    for pattern in forbidden:
        assert pattern not in exec_start, (
            f"ExecStart contains {pattern!r} -- this parser does not model "
            f"ExecStart-embedded environment overrides or their precedence "
            f"relative to Environment=; extend it deliberately or confirm "
            f"the unit has none before trusting this parser's output"
        )


def test_tracked_unit_exec_start_has_no_inline_env_override():
    unit = (REPO / "systemd/cryptomaster-dashboard.service").read_text(
        encoding="utf-8"
    )
    directives = _service_directives(unit)
    _assert_exec_start_has_no_inline_env_override(directives)


# -- SEC-01-F parser self-tests: synthetic poisoned unit snippets ----------
# None of these read or write the real tracked unit file -- purely
# in-memory strings exercising _service_directives()/
# _tracked_unit_environment_assignments()/_assert_exec_start_has_no_inline_env_override().

_MINIMAL_UNIT_PREFIX = "[Unit]\nDescription=x\n\n[Service]\nType=simple\n"


@pytest.mark.parametrize(
    "unit_text",
    [
        pytest.param(
            _MINIMAL_UNIT_PREFIX + "EnvironmentFile=/tmp/x\nExecStart=/bin/true\n",
            id="environment_file_unspaced",
        ),
        pytest.param(
            _MINIMAL_UNIT_PREFIX + "EnvironmentFile = /tmp/x\nExecStart=/bin/true\n",
            id="environment_file_spaced",
        ),
        pytest.param(
            _MINIMAL_UNIT_PREFIX + "PassEnvironment = DASHBOARD_BIND_HOST\nExecStart=/bin/true\n",
            id="pass_environment_spaced",
        ),
        pytest.param(
            _MINIMAL_UNIT_PREFIX + "UnsetEnvironment = DASHBOARD_SECURITY_ENABLED\nExecStart=/bin/true\n",
            id="unset_environment_spaced",
        ),
    ],
)
def test_parser_self_test_rejects_unsupported_directives(unit_text):
    directives = _service_directives(unit_text)
    found_unsupported = any(
        directives.get(name) for name in ("EnvironmentFile", "PassEnvironment", "UnsetEnvironment")
    )
    assert found_unsupported, (
        "self-test setup error: the synthetic unit did not actually "
        "produce a detectable unsupported directive -- fix the fixture, "
        "not the parser"
    )


def test_parser_self_test_rejects_empty_environment_reset():
    unit_text = (
        _MINIMAL_UNIT_PREFIX
        + 'Environment="DASHBOARD_BIND_HOST=127.0.0.1"\n'
        + "Environment=\n"
        + "ExecStart=/bin/true\n"
    )
    directives = _service_directives(unit_text)
    with pytest.raises(AssertionError, match="reset"):
        _tracked_unit_environment_assignments(directives)


def test_parser_self_test_rejects_inline_exec_start_env_override():
    unit_text = (
        _MINIMAL_UNIT_PREFIX
        + "ExecStart=/usr/bin/env DASHBOARD_BIND_HOST=0.0.0.0 /bin/true\n"
    )
    directives = _service_directives(unit_text)
    with pytest.raises(AssertionError):
        _assert_exec_start_has_no_inline_env_override(directives)


def test_parser_self_test_rejects_line_continuation():
    unit_text = (
        _MINIMAL_UNIT_PREFIX
        + "ExecStart=/bin/true \\\n"
        + "    --flag\n"
    )
    with pytest.raises(AssertionError, match="continuation"):
        _service_directives(unit_text)


def test_parser_self_test_accepts_clean_synthetic_unit():
    """Negative control: a clean synthetic unit with none of the above
    problems must parse and pass both helper checks without raising."""
    unit_text = (
        _MINIMAL_UNIT_PREFIX
        + 'Environment="DASHBOARD_BIND_HOST=127.0.0.1"\n'
        + 'Environment="DASHBOARD_SECURITY_ENABLED=1"\n'
        + "ExecStart=/opt/venv/bin/python3 -u /opt/app/start.py\n"
    )
    directives = _service_directives(unit_text)
    environment = _tracked_unit_environment_assignments(directives)
    assert environment["DASHBOARD_BIND_HOST"] == "127.0.0.1"
    _assert_exec_start_has_no_inline_env_override(directives)


def test_tracked_base_unit_declares_non_root_and_hardening_directives():
    """Renamed from *_is_effectively_non_root_and_hardened (SEC-01-F,
    evidence-closure delta session): this test proves what the TRACKED unit
    FILE declares, not what any live host actually runs. Drop-ins, a
    provisioned credential store, and host ACLs are NOT_RUN -- see
    docs/remediation/AUDIT_REMEDIATION_REPORT.md."""
    unit = (REPO / "systemd/cryptomaster-dashboard.service").read_text(
        encoding="utf-8"
    )
    directives = _service_directives(unit)
    environment = _tracked_unit_environment_assignments(directives)

    assert _single(directives, "User") == "cryptomaster-dashboard"
    assert _single(directives, "Group") == "cryptomaster-dashboard"
    assert _single(directives, "DynamicUser").lower() == "true"
    assert environment["DASHBOARD_SECURITY_ENABLED"] == "1"
    assert environment["DASHBOARD_BIND_HOST"] == "127.0.0.1"
    assert environment.get("DASHBOARD_AUTH_DISABLED", "").lower() not in {
        "1",
        "true",
        "yes",
        "on",
    }
    assert _single(directives, "LoadCredential") == "dashboard_api_token"

    expected = {
        "NoNewPrivileges": "true",
        "PrivateTmp": "true",
        "ProtectSystem": "strict",
        "ProtectHome": "true",
        "RestrictSUIDSGID": "true",
        "UMask": "0077",
    }
    for key, value in expected.items():
        assert _single(directives, key).lower() == value
    assert _single(directives, "CapabilityBoundingSet") == ""
    assert _single(directives, "AmbientCapabilities") == ""

    read_only = set(shlex.split(_single(directives, "ReadOnlyPaths"), posix=True))
    assert {"/opt/cryptomaster", "/opt/dashboard_venv"} <= read_only
    assert not directives["ReadWritePaths"]

    exec_start = _single(directives, "ExecStart")
    assert "start_flask_dashboard.py" in exec_start
    assert "gunicorn" not in exec_start.lower()


@pytest.mark.parametrize("public_override", ["1", "true", "yes", "on"])
def test_explicit_public_unauthenticated_profile(monkeypatch, public_override):
    from src.services.dashboard_auth import evaluate, resolve_bind_host
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC", public_override)
    assert resolve_bind_host("0.0.0.0") == "0.0.0.0"
    assert evaluate("") == (True, 200, None)


@pytest.mark.parametrize("public_override", ["", "0", "false", "typo"])
def test_public_unauthenticated_requires_an_explicit_second_opt_out(monkeypatch, public_override):
    from src.services.dashboard_auth import resolve_bind_host
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC", public_override)
    with pytest.raises(RuntimeError, match="enforced authentication"):
        resolve_bind_host("0.0.0.0")


def test_public_override_cannot_disable_enforced_auth(monkeypatch):
    from src.services.dashboard_auth import evaluate
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "1")
    monkeypatch.setenv("DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC", "1")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    assert evaluate("") == (False, 401, "unauthorized")


def test_both_direct_flask_entrypoints_use_the_bind_validator():
    """Coarse smoke check -- kept alongside the AST/dataflow proof below, not
    as the only evidence (SEC-01-C: a substring match alone can be satisfied
    by a comment, a dead call, or a variable reassigned before use)."""
    for relative in ("start_flask_dashboard.py", "src/services/dashboard_web.py"):
        source = (REPO / relative).read_text(encoding="utf-8")
        assert "resolve_bind_host()" in source, relative
        run_lines = [line for line in source.splitlines() if "app.run(" in line]
        assert run_lines, relative
        for line in run_lines:
            assert "host=host" in line or "host=_host" in line


def assert_entrypoint_is_strict_four_statement_main_guard(
    source: str, filename: str
) -> None:
    """SEC-01-C exact-shape contract, v2 (final-gaps delta session,
    2026-08-19) -- a WHITELIST, not a blacklist. The prior version of this
    check (`assert_entrypoint_uses_validated_host_in_linear_main_guard`,
    itself a rebuild of an even earlier, weaker check) was control-flow
    aware but still used `ast.walk(stmt)` to FIND an app.run() call
    anywhere inside each direct-body statement, and a blacklist of
    forbidden nested-statement types -- both of which can still be evaded
    (e.g. `False and app.run(...)`, `print(app.run(...))`, or a `match`
    statement it never blacklisted). This version instead enumerates the
    ONLY shape it accepts and rejects everything else outright, matching
    the two real entrypoints' CURRENT exact source precisely rather than
    trying to characterize every way that shape could be subverted.

    Whitelisted main-guard body: EXACTLY these four direct statements, in
    this exact order, nothing more, nothing less:
      1. `from src.services.dashboard_auth import resolve_bind_host`
         (module must be exactly `src.services.dashboard_auth`, exactly one
         imported name, no alias/rename);
      2. `<host> = resolve_bind_host()` (no args/kwargs);
      3. `<port> = int(os.getenv("DASHBOARD_PORT", "5001"))` (this exact
         call shape -- narrow and hardcoded deliberately, this is a
         contract lock for the two current files, not a general env-var
         pattern matcher);
      4. a direct expression statement whose value is exactly
         `app.run(host=<host>, port=<port>, ...)` -- additional keyword
         arguments beyond host/port are allowed (both real entrypoints
         pass extra ones), but no positional args, no **kwargs, no
         duplicate host/port keyword, and host=/port= must be bare Names
         matching statements 2/3 exactly.

    Plus, checked against the WHOLE file, not just the guard body:
      - exactly one module-level `if __name__ == "__main__":` guard, with
        no `else`/`elif`;
      - exactly one `app.run(...)` call anywhere in the file (the one
        above);
      - none of `resolve_bind_host`, `app`, `<host>`, or `<port>` is bound
        again anywhere else in the module -- by assignment (including
        tuple/list-destructuring and walrus), annotated/augmented
        assignment, import (including an alias), def/class, del, a
        for-loop target, a `with ... as` target, or a `match` capture
        pattern.
    """
    tree = ast.parse(source, filename=filename)

    def _is_name_eq_main(test) -> bool:
        return (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__"
        )

    main_guards = [
        node for node in tree.body if isinstance(node, ast.If) and _is_name_eq_main(node.test)
    ]
    assert len(main_guards) == 1, (
        f"{filename}: expected exactly one module-level "
        f"`if __name__ == '__main__':` guard, found {len(main_guards)}"
    )
    guard = main_guards[0]
    assert not guard.orelse, f"{filename}: main guard must not have an else/elif clause"

    body = guard.body
    assert len(body) == 4, (
        f"{filename}: main guard body must contain EXACTLY 4 statements "
        f"(import, host assign, port assign, app.run), found {len(body)}"
    )

    # --- statement 1: the import ---
    imp = body[0]
    assert (
        isinstance(imp, ast.ImportFrom)
        and imp.module == "src.services.dashboard_auth"
        and len(imp.names) == 1
        and imp.names[0].name == "resolve_bind_host"
        and imp.names[0].asname is None
    ), (
        f"{filename}: statement 1 must be exactly "
        f"`from src.services.dashboard_auth import resolve_bind_host` "
        f"(no alias, no additional imported names)"
    )

    # --- statement 2: host assignment ---
    host_stmt = body[1]
    assert (
        isinstance(host_stmt, ast.Assign)
        and len(host_stmt.targets) == 1
        and isinstance(host_stmt.targets[0], ast.Name)
        and isinstance(host_stmt.value, ast.Call)
        and isinstance(host_stmt.value.func, ast.Name)
        and host_stmt.value.func.id == "resolve_bind_host"
        and not host_stmt.value.args
        and not host_stmt.value.keywords
    ), (
        f"{filename}: statement 2 must be exactly "
        f"`<name> = resolve_bind_host()` with no arguments"
    )
    host_name = host_stmt.targets[0].id

    # --- statement 3: port assignment (exact hardcoded shape) ---
    port_stmt = body[2]

    def _is_port_call(node) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "int"
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], ast.Call)
            and isinstance(node.args[0].func, ast.Attribute)
            and node.args[0].func.attr == "getenv"
            and isinstance(node.args[0].func.value, ast.Name)
            and node.args[0].func.value.id == "os"
            and len(node.args[0].args) == 2
            and isinstance(node.args[0].args[0], ast.Constant)
            and node.args[0].args[0].value == "DASHBOARD_PORT"
            and isinstance(node.args[0].args[1], ast.Constant)
            and node.args[0].args[1].value == "5001"
        )

    assert (
        isinstance(port_stmt, ast.Assign)
        and len(port_stmt.targets) == 1
        and isinstance(port_stmt.targets[0], ast.Name)
        and _is_port_call(port_stmt.value)
    ), (
        f"{filename}: statement 3 must be exactly "
        f'`<name> = int(os.getenv("DASHBOARD_PORT", "5001"))`'
    )
    port_name = port_stmt.targets[0].id

    # --- statement 4: app.run(...) as a direct expression statement ---
    run_stmt = body[3]
    assert isinstance(run_stmt, ast.Expr), (
        f"{filename}: statement 4 must be a direct expression statement "
        f"(`False and app.run(...)`, `print(app.run(...))`, and similar do "
        f"not count -- the call must BE the statement, not nested inside one)"
    )
    call = run_stmt.value
    assert (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "run"
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "app"
    ), f"{filename}: statement 4 must be exactly `app.run(...)`"
    assert not call.args, f"{filename}: app.run(...) must use only keyword arguments"
    assert all(kw.arg is not None for kw in call.keywords), (
        f"{filename}: app.run(...) must not use **kwargs"
    )
    kw_names = [kw.arg for kw in call.keywords]
    assert kw_names.count("host") == 1, (
        f"{filename}: app.run(...) must have exactly one host= keyword, "
        f"found {kw_names.count('host')}"
    )
    assert kw_names.count("port") == 1, (
        f"{filename}: app.run(...) must have exactly one port= keyword, "
        f"found {kw_names.count('port')}"
    )
    host_kw = next(kw for kw in call.keywords if kw.arg == "host")
    port_kw = next(kw for kw in call.keywords if kw.arg == "port")
    assert isinstance(host_kw.value, ast.Name) and host_kw.value.id == host_name, (
        f"{filename}: app.run(host=...) must be the bare name {host_name!r}"
    )
    assert isinstance(port_kw.value, ast.Name) and port_kw.value.id == port_name, (
        f"{filename}: app.run(port=...) must be the bare name {port_name!r}"
    )

    # --- whole-file invariants ---
    def _is_app_run_call(node) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "run"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "app"
        )

    all_run_calls = [node for node in ast.walk(tree) if _is_app_run_call(node)]
    assert len(all_run_calls) == 1, (
        f"{filename}: expected exactly one app.run(...) in the entire file, "
        f"found {len(all_run_calls)}"
    )

    # `resolve_bind_host`/host_name/port_name are guard-local and must have
    # ZERO bindings anywhere outside the guard. `app` is different: both
    # real working-tree files legitimately bind it exactly once at module
    # scope BEFORE the guard (`from src.services.dashboard_web import app`
    # in start_flask_dashboard.py; `app = Flask(__name__)` in
    # dashboard_web.py itself) -- that is its intended definition, not a
    # shadow of anything. So "app" gets its own check: exactly one
    # module-level binding outside the guard, and that ONE binding must
    # match one of the two known-legitimate shapes; anything else
    # (zero, more than one, or a binding that matches neither shape, e.g.
    # `app = None`) is rejected.
    strict_zero_names = {"resolve_bind_host", host_name, port_name}
    guard_body_ids = {id(stmt) for stmt in body}

    match_capture_types = tuple(
        getattr(ast, name)
        for name in ("MatchAs", "MatchStar", "MatchMapping")
        if hasattr(ast, name)
    )

    def _is_legitimate_app_import(node) -> bool:
        return (
            isinstance(node, ast.ImportFrom)
            and node.module == "src.services.dashboard_web"
            and any(a.name == "app" and a.asname is None for a in node.names)
        )

    def _is_legitimate_app_flask_assign(node) -> bool:
        return (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "app"
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "Flask"
        )

    app_bindings = []  # AST nodes that bind the name "app"

    for node in ast.walk(tree):
        if id(node) in guard_body_ids or node is guard:
            continue
        bound = set()
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bound.add(target.id)
                elif isinstance(target, (ast.Tuple, ast.List)):
                    for elt in target.elts:
                        if isinstance(elt, ast.Name):
                            bound.add(elt.id)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)) and isinstance(
            node.target, ast.Name
        ):
            bound.add(node.target.id)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            bound.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.Delete):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bound.add(target.id)
        elif isinstance(node, (ast.For, ast.AsyncFor)) and isinstance(
            node.target, ast.Name
        ):
            bound.add(node.target.id)
        elif (
            isinstance(node, ast.withitem)
            and node.optional_vars is not None
            and isinstance(node.optional_vars, ast.Name)
        ):
            bound.add(node.optional_vars.id)
        elif match_capture_types and isinstance(node, match_capture_types):
            name = getattr(node, "name", None)
            if name:
                bound.add(name)

        if "app" in bound:
            app_bindings.append(node)
            bound = bound - {"app"}

        overlap = bound & strict_zero_names
        if overlap:
            raise AssertionError(
                f"{filename}: shadow binding of {sorted(overlap)} found at "
                f"line {getattr(node, 'lineno', '?')}, outside the "
                f"whitelisted main-guard body -- this checker requires "
                f"these names never be rebound anywhere else in the file"
            )

    assert len(app_bindings) == 1, (
        f"{filename}: expected exactly one module-level binding of `app` "
        f"outside the main guard, found {len(app_bindings)}"
    )
    app_node = app_bindings[0]
    assert _is_legitimate_app_import(app_node) or _is_legitimate_app_flask_assign(app_node), (
        f"{filename}: the single `app` binding at line "
        f"{getattr(app_node, 'lineno', '?')} must be either "
        f"`from src.services.dashboard_web import app` or "
        f"`app = Flask(...)` -- found something else"
    )


def test_entrypoints_match_strict_four_statement_main_guard():
    """N pytest items passed covering M logical source shapes: this is 1
    pytest item covering 2 logical shapes (one per real working-tree
    entrypoint file, both checked against the exact same whitelist)."""
    for relative in ("start_flask_dashboard.py", "src/services/dashboard_web.py"):
        source = (REPO / relative).read_text(encoding="utf-8")
        assert_entrypoint_is_strict_four_statement_main_guard(source, relative)


_VALID_APP_DEF = "app = Flask(__name__)\n"
_VALID_IMPORT = "from src.services.dashboard_auth import resolve_bind_host\n"
_VALID_HOST_ASSIGN = "host = resolve_bind_host()\n"
_VALID_PORT_ASSIGN = 'port = int(os.getenv("DASHBOARD_PORT", "5001"))\n'
_VALID_RUN = "app.run(host=host, port=port)\n"


def _indent(body: str) -> str:
    return "".join("    " + line if line.strip() else line for line in body.splitlines(True))


def _guarded(body: str) -> str:
    """Wrap `body` (already ending in newlines) in a real
    `if __name__ == '__main__':` guard, indented -- every poisoned variant
    below must actually go through main-guard discovery, not get rejected
    early just because it lacks the guard entirely (a mistake caught and
    fixed during this delta session: an earlier draft of this parametrize
    list concatenated bare top-level statements with no guard at all, so
    every one of those cases was "rejected" for the trivial, unintended
    reason of "no main guard found" rather than exercising the specific
    poison each test id claims to cover)."""
    return "if __name__ == '__main__':\n" + _indent(body)


@pytest.mark.parametrize(
    "poisoned",
    [
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                "# host = resolve_bind_host()  -- fake, never actually called\n"
                "host = '0.0.0.0'\n"
                + _VALID_PORT_ASSIGN
                + _VALID_RUN
            ),
            id="dead_commented_call_wrong_statement_type",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                "if False:\n"
                "    host = resolve_bind_host()\n"
                + _VALID_PORT_ASSIGN
                + _VALID_RUN
            ),
            id="if_false_validator",
        ),
        pytest.param(
            _VALID_APP_DEF
            + "def _never_called():\n"
            "    host = resolve_bind_host()\n"
            "    return host\n"
            + _guarded("host = '0.0.0.0'\n" + _VALID_PORT_ASSIGN + _VALID_RUN),
            id="validator_in_unreachable_function",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                "if some_flag:\n"
                "    host = resolve_bind_host()\n"
                "else:\n"
                "    host = '0.0.0.0'\n"
                + _VALID_PORT_ASSIGN
                + _VALID_RUN
            ),
            id="mutually_exclusive_branches",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + "host = '0.0.0.0'\n" + _VALID_PORT_ASSIGN + _VALID_RUN),
            id="plain_reassignment_five_statements",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + "host: str = resolve_bind_host()\n"
                + "host: str = '0.0.0.0'\n"
                + _VALID_PORT_ASSIGN
                + _VALID_RUN
            ),
            id="annotated_reassignment",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + "host += ''\n" + _VALID_PORT_ASSIGN + _VALID_RUN),
            id="augmented_reassignment",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + _VALID_HOST_ASSIGN
                + _VALID_PORT_ASSIGN
                + "print(host := '0.0.0.0')\n"
                + _VALID_RUN
            ),
            id="walrus_reassignment_separate_statement",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + _VALID_PORT_ASSIGN
                + "app.run(host=(host := resolve_bind_host()), port=port)\n"
            ),
            id="same_statement_walrus_plus_app_run",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + "host, extra = resolve_bind_host(), None\n"
                + _VALID_PORT_ASSIGN
                + _VALID_RUN
            ),
            id="tuple_destructuring_into_host",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN)
            + "import evil as host\n",
            id="import_alias_shadows_host",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN)
            + "from evil_module import resolve_bind_host\n",
            id="second_import_from_another_module",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + "del host\n" + _VALID_PORT_ASSIGN + _VALID_RUN),
            id="del_host",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN)
            + "match '0.0.0.0':\n"
            + "    case host:\n"
            + "        pass\n",
            id="match_case_capture_shadows_host",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + _VALID_HOST_ASSIGN
                + _VALID_PORT_ASSIGN
                + "False and app.run(host=host, port=port)\n"
            ),
            id="boolop_short_circuit_not_direct_expr",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + _VALID_HOST_ASSIGN
                + _VALID_PORT_ASSIGN
                + "print(app.run(host=host, port=port))\n"
            ),
            id="app_run_nested_inside_print",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT
                + _VALID_HOST_ASSIGN
                + _VALID_PORT_ASSIGN
                + "[app.run(host=host, port=port) for _ in range(1)]\n"
            ),
            id="app_run_inside_comprehension",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(
                _VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + "app.run(host='0.0.0.0', port=port)\n"
            ),
            id="literal_host_ignores_validator",
        ),
        pytest.param(
            _VALID_APP_DEF
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN)
            + "def _extra():\n"
            + "    app.run(host='0.0.0.0', port=5001)\n",
            id="second_app_run_outside_guard",
        ),
        pytest.param(
            _VALID_APP_DEF
            + "app = None\n"
            + _guarded(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN),
            id="app_overwritten_before_guard",
        ),
        pytest.param(
            _VALID_APP_DEF
            + "if __name__ == '__main__':\n"
            + _indent(_VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN)
            + "else:\n"
            + "    pass\n",
            id="main_guard_with_else",
        ),
    ],
)
def test_exact_shape_checker_rejects_poisoned_variants(poisoned):
    with pytest.raises(AssertionError):
        assert_entrypoint_is_strict_four_statement_main_guard(poisoned, "<synthetic>")


def test_exact_shape_checker_accepts_the_real_current_shape():
    """Negative control: the checker must not be so strict it rejects the
    actual current shape of both entrypoints (already exercised by
    test_entrypoints_match_strict_four_statement_main_guard above; this
    test pins a minimal synthetic equivalent, matching the real 4-statement
    shape exactly including the port assignment, so a future refactor of
    the checker's internals can't silently make it vacuous)."""
    minimal_valid = _VALID_APP_DEF + "if __name__ == '__main__':\n" + _indent(
        _VALID_IMPORT + _VALID_HOST_ASSIGN + _VALID_PORT_ASSIGN + _VALID_RUN
    )
    assert_entrypoint_is_strict_four_statement_main_guard(minimal_valid, "<synthetic>")


def test_exact_shape_checker_accepts_extra_app_run_keywords():
    """Negative control: start_flask_dashboard.py's app.run(...) call has
    extra keywords (debug=False, use_reloader=False) beyond host=/port= --
    the checker must accept that, not just the bare minimal two-keyword
    form."""
    with_extra_kwargs = _VALID_APP_DEF + "if __name__ == '__main__':\n" + _indent(
        _VALID_IMPORT
        + _VALID_HOST_ASSIGN
        + _VALID_PORT_ASSIGN
        + "app.run(host=host, port=port, debug=False, use_reloader=False)\n"
    )
    assert_entrypoint_is_strict_four_statement_main_guard(with_extra_kwargs, "<synthetic>")


def test_firewall_workflow_is_manual_and_not_auto():
    workflow = (
        REPO / ".github/workflows/hetzner-dashboard-firewall.yml"
    ).read_text(encoding="utf-8")
    yaml = pytest.importorskip("yaml")
    document = yaml.safe_load(workflow)
    triggers = document.get("on") or document.get(True)
    assert "workflow_dispatch" in triggers and "push" not in triggers
    assert "APPLY_FIREWALL" in workflow and "STATUS" in workflow
