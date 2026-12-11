"""SEC-01 adversarial tests for the dashboard static-file trust boundary."""

import ast
import copy
import importlib
import os
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath
import socket
import sqlite3
import sys
import threading
import types
from urllib.parse import unquote

import pytest


TOKEN = "sec01-local-test-token"
SENTINEL = b"SEC01_OUTSIDE_SENTINEL_DO_NOT_SERVE"
# SEC-01-B (evidence-closure delta session): distinct sentinel bytes for each
# escape distance/shape, planted at the EXACT paths a vulnerable
# os.path.join()+open() sink would actually resolve to -- not just
# "somewhere outside assets". See _vulnerable_join_open() and the
# test_sec01b_vulnerable_model_reads_* tests below, which prove each
# sentinel is genuinely reachable by that sink before any test asserts the
# CURRENT resolver rejects the same payload.
SENTINEL_SINGLE_PARENT = b"SEC01_SINGLE_PARENT_SENTINEL_DO_NOT_SERVE"
SENTINEL_SIBLING = b"SEC01_SIBLING_PREFIX_SENTINEL_DO_NOT_SERVE"

# SEC-01-B (final-gaps delta session, 2026-08-19): ONE shared set of exact
# payload strings, used identically by the vulnerable-model canary AND every
# safe-path (resolver/route) rejection test below. A prior version of this
# file used near-but-not-exactly-equivalent payloads in different layers
# (e.g. "nested/../../outside-secret.txt" for the safe-path test vs
# "../../outside-secret.txt" for the vulnerable-model canary) -- "nested"
# was never a real directory in the fixture, so the vulnerable model would
# hit ENOENT before ever reaching the ".." traversal, which is not the same
# proof as actually reading the sentinel. Using identical constants
# everywhere makes that drift structurally impossible.
SINGLE_PARENT_PAYLOAD = "../outside-secret.txt"        # assets -> dist/outside-secret.txt
DOUBLE_PARENT_PAYLOAD = "../../outside-secret.txt"      # assets -> tmp/outside-secret.txt
SIBLING_PAYLOAD = "../assets-evil/secret.txt"           # assets -> dist/assets-evil/secret.txt


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch):
    def denied(*_args, **_kwargs):
        raise AssertionError("SEC-01 tests must not access DNS or the network")

    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


@pytest.fixture
def dashboard_module(monkeypatch, tmp_path):
    pytest.importorskip("flask")
    # dashboard_web currently imports readiness_monitor, whose paper-mode import
    # may start a worker. Stub it before the first dashboard_web import so this
    # security test remains isolated from all runtime state and workers.
    fake_readiness = types.ModuleType("src.services.readiness_monitor")
    fake_readiness.get_current_metrics = lambda: {}
    monkeypatch.setitem(
        sys.modules, "src.services.readiness_monitor", fake_readiness
    )
    monkeypatch.setenv("TRADING_MODE", "sec01_isolated_test")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)

    def forbidden_side_effect(*_args, **_kwargs):
        raise AssertionError("dashboard import/asset tests attempted a runtime side effect")

    monkeypatch.setattr(threading.Thread, "start", forbidden_side_effect)
    monkeypatch.setattr(sqlite3, "connect", forbidden_side_effect)
    return importlib.import_module("src.services.dashboard_web")


@pytest.fixture
def boundary_tree(tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    nested = assets / "chunks"
    nested.mkdir(parents=True)
    (dist / "index.html").write_text("<html>SEC01 INDEX</html>", encoding="utf-8")
    (assets / "app.js").write_bytes(b"console.log('safe');")
    (assets / "app.css").write_bytes(b"body { color: white; }")
    (assets / "blob.bin").write_bytes(b"\x00\x01\x02")
    (assets / "app..js").write_bytes(b"valid-double-dot-filename")
    (nested / "app.abc.js").write_bytes(b"nested-safe")

    outside = tmp_path / "outside-secret.txt"
    outside.write_bytes(SENTINEL)

    # SEC-01-B: additional escape targets at the EXACT distance/shape a
    # request payload would need to reach.
    #   assets/../outside-secret.txt          -> dist/outside-secret.txt   (single-parent)
    #   assets/../../outside-secret.txt       -> tmp/outside-secret.txt   (double-parent / SPA, `outside` above)
    #   assets/../assets-evil/secret.txt      -> dist/assets-evil/secret.txt (sibling-prefix)
    outside_single_parent = dist / "outside-secret.txt"
    outside_single_parent.write_bytes(SENTINEL_SINGLE_PARENT)

    assets_evil = dist / "assets-evil"
    assets_evil.mkdir()
    outside_sibling = assets_evil / "secret.txt"
    outside_sibling.write_bytes(SENTINEL_SIBLING)

    # Canonical target assertions (final-gaps delta session): prove, before
    # any test relies on it, that each named payload constant actually
    # resolves (via plain pathlib normalization, independent of any
    # application code) to the sentinel file this fixture just created --
    # not to some other, coincidentally-also-rejected path.
    assert (assets / SINGLE_PARENT_PAYLOAD).resolve() == outside_single_parent.resolve()
    assert (assets / DOUBLE_PARENT_PAYLOAD).resolve() == outside.resolve()
    assert (assets / SIBLING_PAYLOAD).resolve() == outside_sibling.resolve()

    return {
        "dist": dist,
        "assets": assets,
        "outside": outside,
        "outside_single_parent": outside_single_parent,
        "outside_sibling": outside_sibling,
    }


def _vulnerable_join_open(base_dir, requested_path):
    """Synthetic model of the ORIGINAL SEC-01 sink (os.path.join() + open(),
    no containment check of any kind). Never imported from or used by
    application code -- exists ONLY so canary tests can prove a sentinel is
    genuinely reachable by the exact bug class this suite defends against,
    rather than merely absent (see SEC-01 evidence-closure delta session,
    2026-08-19: the prior canary asserted rejection of a payload whose
    target file did not exist, so the original vulnerable sink would also
    have 404'd -- not a real mutation-sensitive proof)."""
    candidate = os.path.join(str(base_dir), requested_path)
    with open(candidate, "rb") as handle:
        return handle.read()


def test_sec01b_vulnerable_model_reads_single_parent_sentinel(boundary_tree):
    """B1: proves SINGLE_PARENT_PAYLOAD sits at a path a naive join+open
    sink would actually read -- the safe resolver rejecting the exact same
    constant elsewhere is therefore a real mutation-sensitive result, not a
    coincidental 404."""
    data = _vulnerable_join_open(boundary_tree["assets"], SINGLE_PARENT_PAYLOAD)
    assert data == SENTINEL_SINGLE_PARENT


def test_sec01b_vulnerable_model_reads_double_parent_sentinel(boundary_tree):
    """B2."""
    data = _vulnerable_join_open(boundary_tree["assets"], DOUBLE_PARENT_PAYLOAD)
    assert data == SENTINEL


def test_sec01b_vulnerable_model_reads_sibling_prefix_sentinel(boundary_tree):
    """B3."""
    data = _vulnerable_join_open(boundary_tree["assets"], SIBLING_PAYLOAD)
    assert data == SENTINEL_SIBLING


@pytest.fixture
def pure_resolver():
    """Load the exact resolver AST without importing Flask or application code."""
    source_path = Path("src/services/dashboard_web.py")
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name)
            and target.id == "_WINDOWS_RESERVED_BASENAMES"
            for target in node.targets
        ):
            selected.append(node)
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_resolve_confined_regular_file"
        ):
            selected.append(node)
    assert len(selected) == 2, "resolver or its deny-set is missing"
    namespace = {
        "Path": Path,
        "PurePosixPath": PurePosixPath,
        "PureWindowsPath": PureWindowsPath,
    }
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace["_resolve_confined_regular_file"]


@pytest.fixture
def asset_app(monkeypatch, dashboard_module, boundary_tree):
    dist = boundary_tree["dist"]
    assets = boundary_tree["assets"]
    outside = boundary_tree["outside"]

    monkeypatch.setattr(
        dashboard_module, "_dashboard_dist_directories", lambda: (dist,)
    )
    monkeypatch.setattr(
        dashboard_module, "_dashboard_asset_directories", lambda: (assets,)
    )
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "1")
    monkeypatch.setenv("DASHBOARD_API_TOKEN", TOKEN)
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "127.0.0.1")
    dashboard_module.app.config["TESTING"] = True
    return {
        "module": dashboard_module,
        "client": dashboard_module.app.test_client(),
        "dist": dist,
        "assets": assets,
        "outside": outside,
        "auth": {"Authorization": f"Bearer {TOKEN}"},
    }


@pytest.mark.parametrize(
    ("name", "expected", "content_type"),
    [
        ("app.js", b"console.log('safe');", "application/javascript"),
        ("app.css", b"body { color: white; }", "text/css"),
        ("blob.bin", b"\x00\x01\x02", "application/octet-stream"),
        ("chunks/app.abc.js", b"nested-safe", "application/javascript"),
        ("app..js", b"valid-double-dot-filename", "application/javascript"),
    ],
)
def test_valid_assets_are_streamed(asset_app, name, expected, content_type):
    response = asset_app["client"].get(
        f"/v2/assets/{name}", headers=asset_app["auth"]
    )
    assert response.status_code == 200
    assert response.data == expected
    assert response.content_type.startswith(content_type)
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "payload",
    [
        SINGLE_PARENT_PAYLOAD,
        DOUBLE_PARENT_PAYLOAD,
        SIBLING_PAYLOAD,
        "..\\outside-secret.txt",
        "nested\\..\\..\\outside-secret.txt",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "//server/share/secret",
        "file.txt:stream",
        "NUL",
        "app.js\x00.txt",
        "%2e%2e%2foutside-secret.txt",
        "%252e%252e%252foutside-secret.txt",
    ],
)
def test_resolver_rejects_cross_platform_escape_syntax(asset_app, payload):
    module = asset_app["module"]
    assert module._resolve_confined_regular_file(asset_app["assets"], payload) is None


@pytest.mark.parametrize(
    "payload",
    [
        SINGLE_PARENT_PAYLOAD,
        DOUBLE_PARENT_PAYLOAD,
        SIBLING_PAYLOAD,
        "..\\outside-secret.txt",
        "nested\\..\\..\\outside-secret.txt",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "//server/share/secret",
        "file.txt:stream",
        "NUL",
        "app.js\x00.txt",
        "%2e%2e%2foutside-secret.txt",
        "%252e%252e%252foutside-secret.txt",
    ],
)
def test_pure_resolver_rejects_cross_platform_escape_syntax(
    pure_resolver, boundary_tree, payload
):
    assert pure_resolver(boundary_tree["assets"], payload) is None


@pytest.mark.parametrize(
    "encoded",
    [
        "%2e%2e%2foutside-secret.txt",
        "sub%2f..%2f..%2foutside-secret.txt",
        "..%5coutside-secret.txt",
        "%2fetc%2fpasswd",
        "C:%5cWindows%5cwin.ini",
    ],
)
def test_percent_decoded_input_is_still_rejected(
    pure_resolver, boundary_tree, encoded
):
    assert pure_resolver(boundary_tree["assets"], unquote(encoded)) is None


@pytest.mark.parametrize(
    "request_path",
    [
        "/v2/assets/%2e%2e%2foutside-secret.txt",
        "/v2/assets/sub%2f..%2f..%2foutside-secret.txt",
        "/v2/assets/..%5coutside-secret.txt",
        "/v2/assets/%2fetc%2fpasswd",
        "/v2/assets/C:%5cWindows%5cwin.ini",
        "/v2/assets/%252e%252e%252foutside-secret.txt",
        "/v2/assets/app.js%00.txt",
    ],
)
def test_encoded_traversal_is_rejected_without_disclosure(asset_app, request_path):
    response = asset_app["client"].get(
        request_path, headers=asset_app["auth"], follow_redirects=True
    )
    assert response.status_code in {400, 404}
    assert SENTINEL not in response.data
    assert str(asset_app["outside"]).encode() not in response.data


def test_sibling_prefix_escape_is_rejected(asset_app):
    # SEC-01-B: dist/assets-evil/secret.txt is now planted by boundary_tree
    # itself (SENTINEL_SIBLING) -- do not re-create it here.
    module = asset_app["module"]
    assert (
        module._resolve_confined_regular_file(asset_app["assets"], SIBLING_PAYLOAD)
        is None
    )


def test_pure_resolver_blocks_sibling_prefix_escape(
    pure_resolver, boundary_tree
):
    assert pure_resolver(boundary_tree["assets"], SIBLING_PAYLOAD) is None


def _symlink_or_skip(link, target, *, target_is_directory=False):
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"symlink creation unavailable on this host: {exc}")


def test_final_and_intermediate_symlink_escape_are_rejected(asset_app):
    assets = asset_app["assets"]
    outside_dir = asset_app["outside"].parent / "outside-dir"
    outside_dir.mkdir()
    (outside_dir / "secret.txt").write_bytes(SENTINEL)

    final_link = assets / "final-link.txt"
    directory_link = assets / "directory-link"
    _symlink_or_skip(final_link, asset_app["outside"])
    _symlink_or_skip(directory_link, outside_dir, target_is_directory=True)

    module = asset_app["module"]
    for payload in ("final-link.txt", "directory-link/secret.txt"):
        assert module._resolve_confined_regular_file(assets, payload) is None
        response = asset_app["client"].get(
            f"/v2/assets/{payload}", headers=asset_app["auth"]
        )
        assert response.status_code == 404
        assert SENTINEL not in response.data


def test_pure_resolver_rejects_final_and_intermediate_symlink_escape(
    pure_resolver, boundary_tree
):
    assets = boundary_tree["assets"]
    outside_dir = boundary_tree["outside"].parent / "outside-dir"
    outside_dir.mkdir()
    (outside_dir / "secret.txt").write_bytes(SENTINEL)
    final_link = assets / "final-link.txt"
    directory_link = assets / "directory-link"
    _symlink_or_skip(final_link, boundary_tree["outside"])
    _symlink_or_skip(directory_link, outside_dir, target_is_directory=True)
    assert pure_resolver(assets, "final-link.txt") is None
    assert pure_resolver(assets, "directory-link/secret.txt") is None


def test_symlink_loop_is_uniform_404(asset_app):
    first = asset_app["assets"] / "loop-a"
    second = asset_app["assets"] / "loop-b"
    _symlink_or_skip(first, second)
    _symlink_or_skip(second, first)
    response = asset_app["client"].get(
        "/v2/assets/loop-a", headers=asset_app["auth"]
    )
    assert response.status_code == 404
    assert SENTINEL not in response.data


def test_pure_resolver_rejects_symlink_loop(pure_resolver, boundary_tree):
    first = boundary_tree["assets"] / "loop-a"
    second = boundary_tree["assets"] / "loop-b"
    _symlink_or_skip(first, second)
    _symlink_or_skip(second, first)
    assert pure_resolver(boundary_tree["assets"], "loop-a") is None


def test_canonical_escape_is_rejected_without_host_symlink_privilege(
    pure_resolver, boundary_tree, monkeypatch
):
    """Deterministically exercise relative_to even on locked-down Windows."""
    path_type = type(boundary_tree["assets"])
    real_resolve = path_type.resolve
    base = real_resolve(boundary_tree["assets"], strict=True)
    candidate = base / "synthetic-link" / "outside-secret.txt"
    outside = real_resolve(boundary_tree["outside"], strict=True)

    def simulated_resolve(self, strict=False):
        if self == candidate:
            return outside
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(path_type, "resolve", simulated_resolve)
    assert (
        pure_resolver(
            boundary_tree["assets"], "synthetic-link/outside-secret.txt"
        )
        is None
    )


def test_resolve_loop_error_is_rejected_without_disclosure(
    pure_resolver, boundary_tree, monkeypatch
):
    path_type = type(boundary_tree["assets"])
    real_resolve = path_type.resolve
    base = real_resolve(boundary_tree["assets"], strict=True)
    candidate = base / "synthetic-loop"

    def simulated_resolve(self, strict=False):
        if self == candidate:
            raise RuntimeError("synthetic symlink loop with private path")
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(path_type, "resolve", simulated_resolve)
    assert pure_resolver(boundary_tree["assets"], "synthetic-loop") is None


def test_directory_and_missing_target_are_not_served(asset_app):
    for payload in ("chunks", "missing.js"):
        response = asset_app["client"].get(
            f"/v2/assets/{payload}", headers=asset_app["auth"]
        )
        assert response.status_code == 404


def test_pure_resolver_rejects_directory_and_missing_target(
    pure_resolver, boundary_tree
):
    assert pure_resolver(boundary_tree["assets"], "chunks") is None
    assert pure_resolver(boundary_tree["assets"], "missing.js") is None


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO unsupported on this OS")
def test_fifo_is_not_opened(asset_app):
    fifo = asset_app["assets"] / "blocked.fifo"
    os.mkfifo(fifo)
    response = asset_app["client"].get(
        "/v2/assets/blocked.fifo", headers=asset_app["auth"]
    )
    assert response.status_code == 404


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO unsupported on this OS")
def test_pure_resolver_rejects_fifo(pure_resolver, boundary_tree):
    fifo = boundary_tree["assets"] / "blocked.fifo"
    os.mkfifo(fifo)
    assert pure_resolver(boundary_tree["assets"], "blocked.fifo") is None


def test_spa_handler_only_serves_fixed_index(asset_app):
    client = asset_app["client"]
    response = client.get("/v2/client/route", headers=asset_app["auth"])
    assert response.status_code == 200
    assert response.data == b"<html>SEC01 INDEX</html>"

    # Exercise the overlapping generic view directly. It must never treat an
    # assets-prefixed value as a filesystem path or SPA fallback.
    with asset_app["module"].app.test_request_context("/v2/assets/escape"):
        result = asset_app["module"].react_dashboard(
            "assets/../../outside-secret.txt"
        )
    assert result[1] == 404
    assert SENTINEL.decode("ascii") not in result[0]


def test_asset_boundary_is_independent_of_auth(asset_app, monkeypatch):
    monkeypatch.setenv("DASHBOARD_SECURITY_ENABLED", "0")
    monkeypatch.setenv("DASHBOARD_BIND_HOST", "127.0.0.1")
    response = asset_app["client"].get(
        "/v2/assets/%2e%2e%2foutside-secret.txt"
    )
    assert response.status_code == 404
    assert SENTINEL not in response.data


def test_asset_route_remains_authenticated(asset_app):
    client = asset_app["client"]
    assert client.get("/v2/assets/app.js").status_code == 401
    assert (
        client.get(
            "/v2/assets/app.js", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )
    assert client.get("/v2/assets/app.js", headers=asset_app["auth"]).status_code == 200


def test_resolution_error_does_not_disclose_path_or_exception(
    asset_app, monkeypatch
):
    marker = "SEC01_EXCEPTION_MARKER"

    def denied(*_args, **_kwargs):
        raise PermissionError(f"{marker}: {asset_app['outside']}")

    monkeypatch.setattr(
        asset_app["module"], "_resolve_confined_regular_file", denied
    )
    response = asset_app["client"].get(
        "/v2/assets/app.js", headers=asset_app["auth"]
    )
    body = response.get_data(as_text=True)
    assert response.status_code == 404
    assert marker not in body
    assert str(asset_app["outside"]) not in body


def test_head_does_not_broaden_asset_access(asset_app):
    valid = asset_app["client"].head(
        "/v2/assets/app.js", headers=asset_app["auth"]
    )
    blocked = asset_app["client"].head(
        "/v2/assets/%2e%2e%2foutside-secret.txt", headers=asset_app["auth"]
    )
    assert valid.status_code == 200 and valid.data == b""
    assert blocked.status_code == 404 and blocked.data == b""


def test_dashboard_client_errors_do_not_embed_exception_strings():
    source = Path("src/services/dashboard_web.py").read_text(encoding="utf-8")
    assert '"error": str(e)' not in source
    assert "print(f\"[REACT_DASHBOARD] path=" not in source


def test_spa_source_never_resolves_the_request_path():
    source = Path("src/services/dashboard_web.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "react_dashboard"
    )
    segment = ast.get_source_segment(source, function)
    assert '_resolve_confined_regular_file(dist_dir, "index.html")' in segment
    assert "_resolve_confined_regular_file(dist_dir, path)" not in segment


class _FakeResponse:
    def __init__(self, data, mimetype):
        self.data = data
        self.status_code = 200
        self.content_type = mimetype
        self.headers = {}


class _NamespaceProxy:
    """monkeypatch-friendly view onto an exec() globals dict.

    Found while investigating a broken test harness (SEC-01 evidence-closure
    delta session, terminology corrected 2026-08-19): the original
    `direct_routes` fixture returned
    `types.SimpleNamespace(**{name: namespace[name] for name in wanted_functions})`
    -- a COPY of the selected names into a fresh object. `monkeypatch.setattr`
    on that object only ever mutated the SimpleNamespace's own __dict__; the
    AST-extracted functions' actual global lookups still read from the
    original `namespace` dict (their __globals__), which the patch never
    touched. `react_assets("app.js")` therefore kept calling the REAL
    `_resolve_confined_regular_file` even after
    test_direct_route_hides_resolution_exception tried to replace it with a
    raising stub -- a false-negative in the strict sense that the test could
    never have caught a regression in the exception-hiding behavior it
    claimed to cover, NOT a proven case of vulnerable code passing as green
    (`_resolve_confined_regular_file` itself was never broken; only this
    ONE test's ability to detect a future regression in it was). Call this a
    false-negative / broken test harness, not "false-green", unless a
    concrete instance of the latter is separately demonstrated. This proxy
    reads/writes directly against the backing `namespace` dict instead, so a
    monkeypatch on any selected function name is actually visible to the
    exec'd code that calls it.
    """

    def __init__(self, backing_dict):
        object.__setattr__(self, "_backing", backing_dict)

    def __getattr__(self, name):
        try:
            return self._backing[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        self._backing[name] = value


@pytest.fixture
def direct_routes(boundary_tree):
    """Execute exact route/helper AST without importing application modules."""
    def fake_send_file(path, *, mimetype, conditional):
        assert conditional is True
        return _FakeResponse(Path(path).read_bytes(), mimetype)

    source_path = Path("src/services/dashboard_web.py")
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(source_path))
    wanted_functions = {
        "_first_existing_directory",
        "_resolve_confined_subdirectory",
        "_resolve_confined_regular_file",
        "_send_dashboard_file",
        "react_dashboard",
        "react_assets",
    }
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name)
            and target.id == "_WINDOWS_RESERVED_BASENAMES"
            for target in node.targets
        ):
            selected.append(copy.deepcopy(node))
        if isinstance(node, ast.FunctionDef) and node.name in wanted_functions:
            function = copy.deepcopy(node)
            function.decorator_list = []
            selected.append(function)
    assert len(selected) == len(wanted_functions) + 1
    namespace = {
        "Path": Path,
        "PurePosixPath": PurePosixPath,
        "PureWindowsPath": PureWindowsPath,
        "send_file": fake_send_file,
    }
    exec(
        compile(ast.Module(body=selected, type_ignores=[]), str(source_path), "exec"),
        namespace,
    )
    namespace["_dashboard_dist_directories"] = lambda: (boundary_tree["dist"],)
    namespace["_dashboard_asset_directories"] = lambda: (
        boundary_tree["assets"],
    )
    # SEC-01 test-quality fix: use a proxy backed by the exec() globals dict
    # itself (see _NamespaceProxy) instead of copying values into a
    # SimpleNamespace -- a copy silently defeats monkeypatch.setattr for any
    # test that tries to replace one of these functions (see
    # test_direct_route_hides_resolution_exception).
    return _NamespaceProxy(namespace)


@pytest.mark.parametrize(
    ("name", "expected", "content_type"),
    [
        ("app.js", b"console.log('safe');", "application/javascript"),
        ("app.css", b"body { color: white; }", "text/css"),
        ("blob.bin", b"\x00\x01\x02", "application/octet-stream"),
        ("chunks/app.abc.js", b"nested-safe", "application/javascript"),
        ("app..js", b"valid-double-dot-filename", "application/javascript"),
    ],
)
def test_direct_asset_route_streams_only_valid_files(
    direct_routes, name, expected, content_type
):
    response = direct_routes.react_assets(name)
    assert response.status_code == 200
    assert response.data == expected
    assert response.content_type.startswith(content_type)
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "payload",
    [
        SINGLE_PARENT_PAYLOAD,   # B4/B5: dist/outside-secret.txt (SENTINEL_SINGLE_PARENT)
        DOUBLE_PARENT_PAYLOAD,   # B4/B5: tmp/outside-secret.txt (SENTINEL)
        SIBLING_PAYLOAD,         # B4/B5: dist/assets-evil/secret.txt (SENTINEL_SIBLING)
        "..\\outside-secret.txt",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "//server/share/secret",
        "app.js\x00.txt",
        "%252e%252e%252foutside-secret.txt",
    ],
)
def test_direct_asset_route_returns_uniform_404(direct_routes, payload):
    """B5: the AST-extracted route itself (not just the isolated resolver)
    rejects each canary payload. The first three parametrize entries now
    target files that genuinely exist (SEC-01-B fixture fix) -- the 404 is
    a real containment result, not a coincidental missing-file 404."""
    body, status = direct_routes.react_assets(payload)
    assert status == 404
    assert body == ""


@pytest.mark.parametrize(
    "payload",
    [
        SINGLE_PARENT_PAYLOAD,
        DOUBLE_PARENT_PAYLOAD,
        SIBLING_PAYLOAD,
    ],
)
def test_direct_asset_route_response_never_contains_any_sentinel(
    direct_routes, payload
):
    """No response body -- for any of the three distinct canary escape
    shapes -- may ever contain ANY of the three sentinels, not just the one
    that specific payload targets (defense against a mixed-up confinement
    base serving the wrong-but-still-secret file)."""
    body, status = direct_routes.react_assets(payload)
    assert status == 404
    for forbidden in (SENTINEL, SENTINEL_SINGLE_PARENT, SENTINEL_SIBLING):
        assert forbidden not in body.encode() if isinstance(body, str) else forbidden not in body


@pytest.mark.parametrize(
    "encoded",
    [
        "%2e%2e%2foutside-secret.txt",
        "sub%2f..%2f..%2foutside-secret.txt",
        "..%5coutside-secret.txt",
        "%2fetc%2fpasswd",
        "C:%5cWindows%5cwin.ini",
    ],
)
def test_direct_asset_route_rejects_wsgi_decoded_payload(direct_routes, encoded):
    body, status = direct_routes.react_assets(unquote(encoded))
    assert status == 404
    assert body == ""


def test_direct_spa_route_serves_only_fixed_index(direct_routes):
    response = direct_routes.react_dashboard("client/route")
    assert response.status_code == 200
    assert response.data == b"<html>SEC01 INDEX</html>"
    assert direct_routes.react_dashboard("assets/../../outside-secret.txt") == (
        "",
        404,
    )


def test_direct_route_hides_resolution_exception(
    direct_routes, boundary_tree, monkeypatch
):
    marker = "SEC01_EXCEPTION_MARKER"

    def denied(*_args, **_kwargs):
        raise PermissionError(f"{marker}: {boundary_tree['outside']}")

    monkeypatch.setattr(direct_routes, "_resolve_confined_regular_file", denied)
    assert direct_routes.react_assets("app.js") == ("", 404)


def test_direct_route_rejects_external_symlink(
    direct_routes, boundary_tree
):
    link = boundary_tree["assets"] / "external-link.txt"
    _symlink_or_skip(link, boundary_tree["outside"])
    assert direct_routes.react_assets("external-link.txt") == ("", 404)


# ── SEC-01-A: assets ROOT symlink escaping dist ─────────────────────────────
#
# Every fixture above monkeypatches _dashboard_asset_directories (or its
# equivalent) to point directly at a real, non-symlink assets directory --
# none of them exercise the scenario where `dist/assets` itself is a symlink
# pointing outside `dist`. Confirmed via code reading (not just the audit
# document's claim) that the pre-fix code resolved `dist` and `assets`
# independently via two separate _first_existing_directory() calls, with no
# check that the resolved `assets` directory was actually inside the
# resolved `dist` directory -- see _resolve_confined_subdirectory()'s
# docstring in dashboard_web.py for the full writeup.


@pytest.fixture
def pure_subdirectory_resolver():
    """Load _resolve_confined_subdirectory in isolation, no Flask/app import."""
    source_path = Path("src/services/dashboard_web.py")
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    selected = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "_resolve_confined_subdirectory"
    ]
    assert len(selected) == 1, "SEC-01-A resolver is missing from dashboard_web.py"
    namespace = {"Path": Path}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace["_resolve_confined_subdirectory"]


def test_sec01a_assets_root_symlink_escaping_dist_is_rejected(
    pure_subdirectory_resolver, tmp_path
):
    """SEC-01-A regression guard: if `dist/assets` itself is a symlink
    pointing outside the trusted `dist` root, the confinement helper must
    reject it. Accepting it would make every subsequent per-file check
    correctly confine requests to the WRONG (attacker-controlled) root --
    the per-file resolver was never the gap; the root derivation was."""
    dist = tmp_path / "dist"
    dist.mkdir()
    outside = tmp_path / "outside-assets"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(SENTINEL)

    assets_link = dist / "assets"
    _symlink_or_skip(assets_link, outside, target_is_directory=True)

    canonical_dist = dist.resolve(strict=True)
    result = pure_subdirectory_resolver(canonical_dist, "assets")
    assert result is None, (
        "SEC-01-A regression: a symlinked assets root escaping dist was "
        "accepted as the trusted asset directory"
    )


def test_sec01a_simulated_escape_rejected_without_host_symlink_privilege(
    pure_subdirectory_resolver, tmp_path, monkeypatch
):
    """Deterministically exercise the SEC-01-A containment check even on a
    host without real symlink privilege (Windows without Developer Mode/
    elevation raises WinError 1314 -- see _symlink_or_skip), using the same
    simulated-resolve technique as
    test_canonical_escape_is_rejected_without_host_symlink_privilege above.
    This is what actually proves the fix on this specific CI/dev host,
    where the real-symlink positive test is SKIPPED."""
    dist = tmp_path / "dist"
    dist.mkdir()
    outside = tmp_path / "outside-assets"
    outside.mkdir()

    path_type = type(dist)
    real_resolve = path_type.resolve
    canonical_dist = real_resolve(dist, strict=True)
    candidate = canonical_dist / "assets"
    canonical_outside = real_resolve(outside, strict=True)

    def simulated_resolve(self, strict=False):
        if self == candidate:
            # Simulate what a real symlink escape would produce: resolving
            # `dist/assets` lands OUTSIDE `dist` entirely.
            return canonical_outside
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(path_type, "resolve", simulated_resolve)
    result = pure_subdirectory_resolver(canonical_dist, "assets")
    assert result is None, (
        "SEC-01-A regression: a simulated assets-root escape (resolve() "
        "landing outside dist) was accepted as the trusted asset directory"
    )


def test_sec01a_valid_assets_subdirectory_is_still_accepted(
    pure_subdirectory_resolver, boundary_tree
):
    """Negative control: a REAL (non-symlink) assets subdirectory of dist
    must still resolve correctly -- the SEC-01-A fix must not break the
    legitimate deployment layout used by every other test in this file."""
    canonical_dist = boundary_tree["dist"].resolve(strict=True)
    result = pure_subdirectory_resolver(canonical_dist, "assets")
    assert result == boundary_tree["assets"].resolve(strict=True)


def test_sec01a_end_to_end_route_rejects_symlinked_assets_root(tmp_path):
    """End-to-end (Flask-independent, same AST-extraction technique as
    direct_routes): the /v2/assets/<file> route itself must return a
    uniform 404 when the assets root is a symlink escaping dist, not just
    the isolated helper function in the tests above."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>SEC01 INDEX</html>", encoding="utf-8")
    outside = tmp_path / "outside-assets"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(SENTINEL)
    assets_link = dist / "assets"
    _symlink_or_skip(assets_link, outside, target_is_directory=True)

    def fake_send_file(path, *, mimetype, conditional):
        return _FakeResponse(Path(path).read_bytes(), mimetype)

    source_path = Path("src/services/dashboard_web.py")
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(source_path))
    wanted_functions = {
        "_first_existing_directory",
        "_resolve_confined_subdirectory",
        "_resolve_confined_regular_file",
        "_send_dashboard_file",
        "react_assets",
    }
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name)
            and target.id == "_WINDOWS_RESERVED_BASENAMES"
            for target in node.targets
        ):
            selected.append(copy.deepcopy(node))
        if isinstance(node, ast.FunctionDef) and node.name in wanted_functions:
            function = copy.deepcopy(node)
            function.decorator_list = []
            selected.append(function)
    assert len(selected) == len(wanted_functions) + 1
    namespace = {
        "Path": Path,
        "PurePosixPath": PurePosixPath,
        "PureWindowsPath": PureWindowsPath,
        "send_file": fake_send_file,
    }
    exec(
        compile(ast.Module(body=selected, type_ignores=[]), str(source_path), "exec"),
        namespace,
    )
    namespace["_dashboard_dist_directories"] = lambda: (dist,)
    result = namespace["react_assets"]("secret.txt")
    assert result == ("", 404), (
        "SEC-01-A regression: /v2/assets/secret.txt was served through a "
        "symlinked assets root that escapes dist"
    )
    assert SENTINEL not in (result[0].encode() if isinstance(result[0], str) else result[0])
