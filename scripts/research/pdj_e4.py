"""E4 read-only checks of the server state (design rev. 16 §E4; Codex phase-3c protocol, item 2). Linux, root.

Nothing here writes outside a private mktemp directory under /tmp (the consistent DB copies), which is
removed at the end. Every item is PASS, FAIL or NOT_VERIFIED; the overall verdict is E4_PASS only when
every item is PASS (a missing proof blocks E4 and therefore E2).

  python3 -I pdj_e4.py --root /opt/cryptomaster [--artifact <dir with the approved postimage>] [--unit cryptomaster]
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # works under python3 -I

import ast           # noqa: E402
import json          # noqa: E402
import shutil        # noqa: E402
import stat          # noqa: E402
import subprocess    # noqa: E402
import tempfile      # noqa: E402
from typing import Dict, List, Optional, Tuple   # noqa: E402

import pdj_dbwatch as dw       # noqa: E402
import pdj_linux_copy as lc    # noqa: E402

RDE = "P0_8_PLUS_EVIDENCE_COLLECTION"
SKIP_DIRS = {".git", "venv", ".venv", "__pycache__", "node_modules", "tests", "_workspace"}
ATOMIC = ("ENABLE_ATOMIC_WRITE", "ENABLE_BATCH_ATOMIC_WRITE")
DB_MARKERS = ("cache.sqlite", "closes.sqlite", "LOCAL_DB_PATH", "_paper_close_journal", "PaperCloseJournal")


class Report:
    def __init__(self):
        self.items: Dict[str, dict] = {}

    def add(self, name: str, status: str, **evidence) -> None:
        assert status in ("PASS", "FAIL", "NOT_VERIFIED")
        self.items[name] = {"status": status, **evidence}

    def verdict(self) -> str:
        return "E4_PASS" if self.items and all(v["status"] == "PASS" for v in self.items.values()) else "E4_FAIL"


LOADED_DIRS = ("src", "bot2")      # what start.py (cwd /opt/cryptomaster) can import; release copies are not


def py_files(root: str) -> List[str]:
    """Python files the running bot can load: top-level modules plus src/ and bot2/ (no hidden dirs such as
    the old .release-* copies, no tests, no virtualenvs)."""
    out = [os.path.join(root, f) for f in os.listdir(root) if f.endswith(".py")]
    for top in LOADED_DIRS:
        for dirpath, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            out += [os.path.join(dirpath, f) for f in files if f.endswith(".py")]
    return sorted(out)


def parse(path: str) -> Optional[ast.AST]:
    try:
        with open(path, "rb") as fh:
            return ast.parse(fh.read(), filename=path)
    except (SyntaxError, ValueError, OSError):
        return None


def enclosing_functions(tree: ast.AST) -> Dict[int, str]:
    """id(node) -> dotted chain of enclosing functions (outermost first), e.g. 'start_live_pipeline_thread._loop'."""
    owner: Dict[int, str] = {}

    def visit(node, chain):
        for child in ast.iter_child_nodes(node):
            sub = chain + [child.name] if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else chain
            owner[id(child)] = ".".join(sub) if sub else None
            visit(child, sub)
    visit(tree, [])
    return owner


# ── E4.1 / E4.2 / E4.3: code paths ──────────────────────────────────────────────────────────────────────
def unloadable(path: str) -> Optional[str]:
    """Compile error of a file the interpreter could never import (so it cannot run at all), else None."""
    try:
        with open(path, "rb") as fh:
            compile(fh.read(), path, "exec", dont_inherit=True)
        return None
    except SyntaxError as exc:
        return "SyntaxError line %s: %s" % (exc.lineno, exc.msg)


def call_name(node: ast.Call) -> Optional[str]:
    return node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)


def check_code(rep: Report, root: str, artifact: Optional[str], artifact_sha: Optional[str]) -> None:
    opens, rde_literals, refs, threads, starters, not_loadable = [], [], [], [], [], {}
    pipe = os.path.join("src", "services", "p0_8_plus_live_pipeline.py")
    pipe_tree = None
    for path in py_files(root):
        rel = os.path.relpath(path, root)
        tree = parse(path)
        if tree is None:
            err = unloadable(path)
            not_loadable[rel] = err or "unreadable"
            continue
        if rel == pipe:
            pipe_tree = tree
        owner = enclosing_functions(tree)
        consts = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
                  and isinstance(n.value, ast.Constant) for t in n.targets if isinstance(t, ast.Name)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == RDE:
                rde_literals.append((rel, node.lineno, owner.get(id(node))))
            if isinstance(node, ast.Call):
                name = call_name(node)
                if name == "open_paper_position":
                    reason = next((kw.value for kw in node.keywords if kw.arg == "reason"), None)
                    if reason is None and len(node.args) >= 4:
                        reason = node.args[3]                 # open_paper_position(signal, price, ts, reason, ...)
                    opens.append((rel, node.lineno, owner.get(id(node)), resolve_reason(reason, consts)))
                if name == "Thread":
                    threads.append((rel, node.lineno, owner.get(id(node)), ast.unparse(node)[:200]))
                if name == "start_live_pipeline_thread":
                    starters.append((rel, node.lineno, owner.get(id(node))))
            if isinstance(node, (ast.Name, ast.Attribute)):
                if (node.id if isinstance(node, ast.Name) else node.attr) == "run_live_tick":
                    refs.append((rel, node.lineno, owner.get(id(node))))
    # E4.1: the only call carrying the RDE reason is open_paper_position in run_live_tick, with a literal reason;
    # every other open_paper_position call must not pass that reason
    rde_opens = [o for o in opens if o[3] == RDE]
    unresolved = [o for o in opens if o[3] == UNRESOLVED]
    ok_open = (len(rde_opens) == 1 and rde_opens[0][0] == pipe and rde_opens[0][2] == "run_live_tick"
               and not unresolved and not not_loadable_problem(not_loadable))
    rep.add("E4.1_single_pipeline_open", "PASS" if ok_open else "FAIL", rde_opens=rde_opens,
            all_open_calls=opens, unresolved_reasons=unresolved, rde_literals=rde_literals,
            unloadable_files=not_loadable,
            note="unloadable files cannot be imported by the interpreter (compile error recorded)")
    # E4.2: one start, one Thread(target=_loop) inside start_live_pipeline_thread, _loop drives run_live_tick
    ok_thread, why = thread_linkage(pipe_tree) if pipe_tree is not None else (False, "pipeline_unparsable")
    allowed = {"_run_neural_scheduler", "start_live_pipeline_thread", "start_live_pipeline_thread._loop", None}
    ok_refs = bool(refs) and all(r[0] == pipe and r[2] in allowed for r in refs)
    pipe_threads = [t for t in threads if t[0] == pipe]
    ok = ok_thread and ok_refs and len(starters) == 1 and len(pipe_threads) == 1
    rep.add("E4.2_single_pipeline_thread", "PASS" if ok else "FAIL", linkage=why, run_live_tick_refs=refs,
            pipeline_threads=pipe_threads, thread_starters=starters)
    # E4.3: approved postimage bound to its manifest hash, strict AST shape of the first operation
    if artifact is None or artifact_sha is None:
        rep.add("E4.3_first_statement_marker_postimage", "NOT_VERIFIED", reason="no --artifact/--artifact-sha256")
    else:
        post = os.path.join(artifact, "p0_8_plus_live_pipeline.py")
        import hashlib
        with open(post, "rb") as fh:
            got = hashlib.sha256(fh.read()).hexdigest()
        if got != artifact_sha:
            rep.add("E4.3_first_statement_marker_postimage", "FAIL", reason="postimage hash mismatch", sha256=got)
        else:
            status, ev = first_statement_marker(post)
            rep.add("E4.3_first_statement_marker_postimage", status, sha256=got, **ev)
    installed = os.path.join(root, pipe)
    with open(installed, encoding="utf-8", errors="replace") as fh:
        hooks_installed = "_pdj" in fh.read()
    if hooks_installed:
        status, ev = first_statement_marker(installed)
        rep.add("E4.3b_first_statement_marker_installed", status, **ev)
    else:
        rep.add("E4.3b_first_statement_marker_installed", "PASS", note="hooks not installed yet (phase 4 re-check)")


UNRESOLVED = "<unresolved>"


def resolve_reason(node, consts: dict):
    """Literal reason, a module-level constant of the same file, None when absent; anything else unresolved."""
    if node is None:
        return None
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in consts:
        return consts[node.id]
    return UNRESOLVED


def not_loadable_problem(files: dict) -> bool:
    """Only files with a real compile error are acceptable as 'never loaded'; unreadable ones are not."""
    return any(v == "unreadable" for v in files.values())


def thread_linkage(tree: ast.AST) -> Tuple[bool, str]:
    """One Thread(target=_loop) in start_live_pipeline_thread; _loop's two branches call run_live_tick(...)
    directly and _run_neural_scheduler(...) without overriding run_tick, whose keyword-only default is the
    name run_live_tick, never reassigned, and actually called inside the scheduler."""
    start = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and n.name == "start_live_pipeline_thread"), None)
    if start is None:
        return False, "start_live_pipeline_thread missing"
    loops = [n for n in ast.walk(start) if isinstance(n, ast.FunctionDef) and n.name == "_loop"]
    threads = [n for n in ast.walk(start) if isinstance(n, ast.Call) and call_name(n) == "Thread"]
    if len(loops) != 1 or len(threads) != 1:
        return False, "expected one nested _loop and one Thread"
    target = next((kw.value for kw in threads[0].keywords if kw.arg == "target"), None)
    if not (isinstance(target, ast.Name) and target.id == "_loop"):
        return False, "Thread target is not _loop"
    calls = [n for n in ast.walk(loops[0]) if isinstance(n, ast.Call)]
    direct = [c for c in calls if isinstance(c.func, ast.Name) and c.func.id == "run_live_tick"]
    sched_calls = [c for c in calls if isinstance(c.func, ast.Name) and c.func.id == "_run_neural_scheduler"]
    if len(direct) != 1 or len(sched_calls) != 1:
        return False, "expected one run_live_tick(...) and one _run_neural_scheduler(...) call in _loop"
    sc = sched_calls[0]
    if any(kw.arg in ("run_tick", None) for kw in sc.keywords) or len(sc.args) > 2 \
            or any(isinstance(a, ast.Starred) for a in sc.args):
        return False, "scheduler call overrides run_tick (keyword, **kwargs or *args)"
    ifs = [st for st in loops[0].body if isinstance(st, ast.If)]
    whiles = [st for st in loops[0].body if isinstance(st, ast.While)]
    in_if = any(sc in list(ast.walk(i)) for i in ifs)
    in_while = any(direct[0] in list(ast.walk(w)) for w in whiles)
    in_both = any(direct[0] in list(ast.walk(i)) for i in ifs) or any(sc in list(ast.walk(w)) for w in whiles)
    if not (in_if and in_while) or in_both:
        return False, "the two calls are not in their own branches (scheduler in the if, tick loop in the while)"
    sched = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_run_neural_scheduler"),
                 None)
    if sched is None:
        return False, "scheduler missing"
    kw_names = [a.arg for a in sched.args.kwonlyargs]
    if "run_tick" not in kw_names:
        return False, "run_tick is not a keyword-only parameter"
    default = sched.args.kw_defaults[kw_names.index("run_tick")]
    if not (isinstance(default, ast.Name) and default.id == "run_live_tick"):
        return False, "run_tick default is not run_live_tick"
    reassigned = [n for n in ast.walk(sched) if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign))
                  and any(isinstance(t, ast.Name) and t.id == "run_tick"
                          for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))]
    used = [n for n in ast.walk(sched) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id == "run_tick"]
    if reassigned or not used:
        return False, "run_tick reassigned or never called in the scheduler"
    return True, ("Thread(target=_loop); _loop branch 1 run_live_tick(...), branch 2 _run_neural_scheduler(...) "
                  "with run_tick=run_live_tick default, called %d time(s)" % len(used))


def first_statement_marker(path: str) -> Tuple[str, dict]:
    """First operation of run_live_tick (after the docstring) is `if _pdj is not None:` whose first body
    statement is a try whose first statement is the call `_pdj.note_pipeline_tick()`."""
    tree = parse(path)
    if tree is None:
        return "FAIL", {"reason": "unparsable", "path": path}
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_live_tick"), None)
    if fn is None:
        return "FAIL", {"reason": "run_live_tick missing"}
    body = [st for st in fn.body if not (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant)
                                         and isinstance(st.value.value, str))]
    first = body[0] if body else None
    ok = False
    if isinstance(first, ast.If) and ast.unparse(first.test) == "_pdj is not None" and first.body \
            and isinstance(first.body[0], ast.Try) and first.body[0].body:
        call = first.body[0].body[0]
        ok = (isinstance(call, ast.Expr) and isinstance(call.value, ast.Call)
              and ast.unparse(call.value.func) == "_pdj.note_pipeline_tick" and not call.value.args
              and not call.value.keywords)
    return ("PASS" if ok else "FAIL"), {"first_statement": ast.unparse(first)[:300] if first is not None else ""}


# ── E4.4: settings of the operating connections ─────────────────────────────────────────────────────────
SETTING_TOKENS = ("vfs", "mmap_size", "journal_mode", "attach")


def module_strings(tree: ast.AST) -> Dict[str, str]:
    """Module-level names bound to resolvable strings (literals, f-strings / joins of resolvable parts)."""
    env: Dict[str, str] = {}
    for _ in range(3):                                # a few passes resolve names defined from other names
        for n in getattr(tree, "body", []):
            if isinstance(n, ast.Assign):
                v = resolve_str(n.value, env)
                if v is not None:
                    for t in n.targets:
                        if isinstance(t, ast.Name):
                            env[t.id] = v
    return env


def resolve_str(node, env: Dict[str, str]) -> Optional[str]:
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return env.get(node.id)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
            elif isinstance(v, ast.FormattedValue):
                r = resolve_str(v.value, env)
                if r is None:
                    return None
                parts.append(r)
        return "".join(parts)
    if isinstance(node, ast.Call) and call_name(node) in ("join", "Path", "str") and node.args:
        parts = [resolve_str(a, env) for a in node.args]
        return None if None in parts else "/".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
        l, r = resolve_str(node.left, env), resolve_str(node.right, env)
        return None if l is None or r is None else (l + ("/" if isinstance(node.op, ast.Div) else "") + r)
    return None


def touches_db(value: str) -> bool:
    base = os.path.basename(value.replace("\\", "/").split("?", 1)[0])
    return base in ("cache.sqlite", "paper_open_positions.closes.sqlite")


ANY_DIR = "<dir>/"                                    # a directory the static view cannot fix; the file name is


def module_bindings(tree: ast.AST) -> Dict[str, list]:
    """name -> [(kind, value node)] for every module-scope binding, also inside if/for/while/try/with blocks
    (never inside functions or classes). A for-loop variable is bound to its iterable ('for')."""
    out: Dict[str, list] = {}

    def walk(stmts):
        for n in stmts:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        out.setdefault(t.id, []).append(("assign", n.value))
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
                out.setdefault(n.target.id, []).append(("assign", n.value))
            elif isinstance(n, (ast.For, ast.AsyncFor)) and isinstance(n.target, ast.Name):
                out.setdefault(n.target.id, []).append(("for", n.iter))
            for field in ("body", "orelse", "finalbody"):
                walk(getattr(n, field, []) or [])
            for h in getattr(n, "handlers", []) or []:
                walk(h.body)
    walk(getattr(tree, "body", []))
    return out


class Resolver:
    """Candidate path strings of an expression in the loaded tree (bounded): literals, module constants,
    f-strings, Path()/str()/os.path.join, '/', 'a or b', os.getenv/os.environ.get with the bot process's real
    environment, return values of module functions, and self.<attr> through the class's assignments, the
    method parameter defaults and the arguments at every instantiation site. None = not resolvable."""

    def __init__(self, trees: Dict[str, ast.AST], environ: Dict[str, str]):
        self.trees, self.environ = trees, environ
        self.env = {rel: {} for rel in trees}         # names are resolved through every binding (below)
        self.local: Dict[str, set] = {}               # function-local bindings while resolving a return
        self.assigns = {rel: module_bindings(t) for rel, t in trees.items()}
        self.funcs = {(rel, n.name): n for rel, t in trees.items() for n in getattr(t, "body", [])
                      if isinstance(n, ast.FunctionDef)}
        self.classes = {n.name: (rel, n) for rel, t in trees.items() for n in getattr(t, "body", [])
                        if isinstance(n, ast.ClassDef)}

    def values(self, node, rel: str, fn: Optional[ast.FunctionDef] = None, depth: int = 0) -> Optional[set]:
        if depth > 12 or node is None:
            return None
        env = self.env[rel]
        if isinstance(node, ast.Constant):
            return {node.value} if isinstance(node.value, str) else (set() if node.value is None else None)
        if isinstance(node, ast.Name):
            if node.id in self.local:
                return self.local[node.id]
            if node.id in env:
                return {env[node.id]}
            if fn is not None and node.id in [a.arg for a in fn.args.args + fn.args.kwonlyargs]:
                return self.param_values(node.id, rel, fn, depth)
            if node.id in self.assigns.get(rel, {}):
                out = set()
                for kind, val in self.assigns[rel][node.id]:
                    got = self.values(val, rel, None, depth + 1)
                    if got is None:
                        return None
                    if kind == "for":                 # loop variable: each element of the iterable
                        out |= got
                    else:
                        out |= got
                return out
            return None
        if isinstance(node, ast.IfExp):
            a, b = self.values(node.body, rel, fn, depth + 1), self.values(node.orelse, rel, fn, depth + 1)
            return None if a is None or b is None else a | b
        if isinstance(node, (ast.List, ast.Tuple)):
            out = set()
            for el in node.elts:
                got = self.values(el, rel, fn, depth + 1)
                if got is None:
                    return None
                out |= got
            return out
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            out = set()
            for v in node.values:
                got = self.values(v, rel, fn, depth + 1)
                if got is None:
                    return None
                out |= got
            return out
        if isinstance(node, ast.JoinedStr):
            r = resolve_str(node, env)
            return {r} if r is not None else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
            right = self.values(node.right, rel, fn, depth + 1)
            left = self.values(node.left, rel, fn, depth + 1)
            if right is None:
                return None
            if not left:
                left = {ANY_DIR.rstrip("/")}             # unknown or late-bound directory: keep the file name
            sep = "/" if isinstance(node.op, ast.Div) else ""
            return {l + sep + r for l in left for r in right}
        if isinstance(node, ast.Call):
            name = call_name(node)
            if name in ("Path", "str") and len(node.args) == 1:
                return self.values(node.args[0], rel, fn, depth + 1)
            if name == "join" and node.args:
                parts = [self.values(a, rel, fn, depth + 1) for a in node.args]
                if any(p is None for p in parts):
                    return None
                out = {""}
                for p in parts:
                    out = {(o + "/" + x) if o else x for o in out for x in p}
                return out
            if name in ("getenv", "get") and node.args and isinstance(node.args[0], ast.Constant):
                var = node.args[0].value
                if var in self.environ and self.environ[var].strip():
                    return {self.environ[var].strip()}
                if len(node.args) > 1:
                    return self.values(node.args[1], rel, fn, depth + 1)
                return set()
            if name == "strip" and isinstance(node.func, ast.Attribute):
                return self.values(node.func.value, rel, fn, depth + 1)
            if isinstance(node.func, ast.Name) and (rel, node.func.id) in self.funcs:
                return self.returns(self.funcs[(rel, node.func.id)], rel, depth + 1)
            return None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            return self.attr_values(node.attr, rel, depth + 1)
        return None

    def returns(self, fn: ast.FunctionDef, rel: str, depth: int) -> Optional[set]:
        out = set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Return):
                got = self.local_assign(fn, n.value, rel, depth)      # locals bound first, then the expression
                if got is None:
                    return None
                out |= got
        return out

    def local_assign(self, fn, node, rel, depth) -> Optional[set]:
        """Return expression with the function's local variables bound to the union of all their resolvable
        assigned values (a variable with an unresolvable assignment stays unbound)."""
        assigns = [(t.id, n.value) for n in ast.walk(fn) if isinstance(n, ast.Assign)
                   for t in n.targets if isinstance(t, ast.Name)]
        saved = self.local
        local: Dict[str, set] = {}
        try:
            for _ in range(3):                        # transitive: a local built from other locals
                self.local = {**saved, **local}
                nxt: Dict[str, set] = {}
                bad = set()
                for name, value in assigns:
                    got = self.values(value, rel, None, depth + 1)
                    if got is None or any(v.startswith("<dir>") for v in got):
                        bad.add(name)
                    else:
                        nxt.setdefault(name, set()).update(got)
                local = {k: v for k, v in nxt.items() if k not in bad}
            self.local = {**saved, **local}
            return self.values(node, rel, None, depth + 1)
        finally:
            self.local = saved

    def param_values(self, name: str, rel: str, fn: ast.FunctionDef, depth: int) -> Optional[set]:
        args = fn.args.args + fn.args.kwonlyargs
        names = [a.arg for a in args]
        if name not in names:
            return None
        out = set()
        defaults = dict(zip([a.arg for a in fn.args.args][::-1], fn.args.defaults[::-1]))
        defaults.update({a.arg: d for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is not None})
        if name in defaults:
            got = self.values(defaults[name], rel, None, depth + 1)
            if got is None:
                return None
            out |= got
        if fn.name == "__init__":                     # arguments at every instantiation site
            cls = next((c for c, (r, n) in self.classes.items() if r == rel and fn in n.body), None)
            if cls is None:
                return None
            pos = [a.arg for a in fn.args.args][1:]
            for crel, tree in self.trees.items():
                for call in ast.walk(tree):
                    if isinstance(call, ast.Call) and call_name(call) == cls:
                        val = next((k.value for k in call.keywords if k.arg == name), None)
                        if val is None and name in pos and pos.index(name) < len(call.args):
                            val = call.args[pos.index(name)]
                        if val is None:
                            continue                  # the default applies (already included)
                        got = self.values(val, crel, None, depth + 1)
                        if got is None:
                            return None
                        out |= got
        return out

    def attr_values(self, attr: str, rel: str, depth: int) -> Optional[set]:
        out, found = set(), False
        for cname, (crel, cnode) in self.classes.items():
            if crel != rel:
                continue
            for meth in [n for n in cnode.body if isinstance(n, ast.FunctionDef)]:
                for n in ast.walk(meth):
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr == attr
                                                         and getattr(t.value, "id", None) == "self"
                                                         for t in n.targets):
                        found = True
                        got = self.values(n.value, rel, meth, depth + 1)
                        if got is None:
                            return None
                        out |= got
        return out if found else None


def check_connects_static(rep: Report, root: str, environ: Optional[Dict[str, str]] = None,
                          cwd: str = "/opt/cryptomaster", db_idents=frozenset()) -> None:
    """Every sqlite connection in the loaded tree. A connection in a file without any VFS / mmap_size /
    journal_mode / ATTACH statement can only use SQLite's defaults (rollback DELETE, no mmap, default VFS),
    whatever it opens. A connection in a file WITH such a statement must resolve (Resolver) to candidate
    paths that are neither DB: by name, and on disk no candidate is a link or has a DB's inode. Unresolved
    there = NOT_VERIFIED."""
    trees, srcs = {}, {}
    for path in py_files(root):
        rel = os.path.relpath(path, root)
        tree = parse(path)
        if tree is not None:
            trees[rel] = tree
            with open(path, encoding="utf-8", errors="replace") as fh:
                srcs[rel] = fh.read()
    res = Resolver(trees, environ or {})
    rows, settings_files, unresolved, conflicts = [], {}, [], []
    for rel, tree in trees.items():
        toks = sorted({t for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                       for t in SETTING_TOKENS if t in n.value.lower()}
                      | {"vfs" for n in ast.walk(tree) if isinstance(n, ast.keyword) and n.arg == "vfs"})
        if toks:
            settings_files[rel] = toks
        owner_fn = {}
        for f in ast.walk(tree):
            if isinstance(f, ast.FunctionDef):
                for n in ast.walk(f):
                    owner_fn.setdefault(id(n), f)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "connect" and getattr(node.func.value, "id", None) == "sqlite3"):
                continue
            arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "database"), None)
            cands = res.values(arg, rel, owner_fn.get(id(node)))
            text = (ast.get_source_segment(srcs[rel], node) or "")[:160]
            rows.append({"file": rel, "line": node.lineno, "call": text,
                         "candidates": sorted(cands) if cands is not None else None})
            if not toks:
                continue
            if cands is None:
                unresolved.append((rel, node.lineno, text))
                continue
            for c in cands:
                if touches_db(c):
                    conflicts.append((rel, node.lineno, c, toks))
                    continue
                if c.startswith("<dir>"):
                    unresolved.append((rel, node.lineno, "directory not determined: " + c))
                    continue
                full = c if os.path.isabs(c) else os.path.join(cwd, c)
                hits = [full] if os.path.lexists(full) else []
                for h in hits:
                    st = os.lstat(h)
                    if stat.S_ISLNK(st.st_mode) or (st.st_dev, st.st_ino) in db_idents:
                        conflicts.append((rel, node.lineno, h, "link_or_db_inode"))
    status = "FAIL" if conflicts else ("NOT_VERIFIED" if unresolved else "PASS")
    rep.add("E4.4a_settings_static", status, conflicts=conflicts, unresolved_in_settings_files=unresolved,
            settings_files=settings_files,
            settings_file_connections=[r for r in rows if r["file"] in settings_files],
            connections_without_settings=len([r for r in rows if r["file"] not in settings_files]))


def name_on_disk(cwd: str, base: str) -> List[str]:
    """Every file with that name under the bot's working tree (no hidden dirs, no release copies)."""
    out = []
    for dirpath, dirs, files in os.walk(cwd):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        if base in files:
            out.append(os.path.join(dirpath, base))
    return out


FAN_REPORT_DIR_FID, FAN_REPORT_NAME = 0x00000400, 0x00000800
FAN_CREATE, FAN_DELETE, FAN_EVENT_ON_CHILD = 0x00000100, 0x00000200, 0x08000000
FAN_EVENT_INFO_TYPE_DFID_NAME = 2
INFO_HDR = __import__("struct").Struct("BBH")


class OrderedFan:
    """One fanotify queue in FAN_REPORT_DFID_NAME mode on both DB directories: journal create, DB modify and
    journal delete arrive in one queue, in order, each with the writer's PID and the entry name."""

    def __init__(self, dirs: List[str]):
        import ctypes
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.lib.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
        self.lib.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p]
        flags = dw.FAN_CLASS_NOTIF | dw.FAN_CLOEXEC | dw.FAN_NONBLOCK | FAN_REPORT_DIR_FID | FAN_REPORT_NAME
        self.fd = self.lib.fanotify_init(flags, os.O_RDONLY)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "fanotify_init(DFID_NAME)")
        self.handles = {}
        mask = FAN_CREATE | FAN_DELETE | dw.FAN_MODIFY | FAN_EVENT_ON_CHILD
        for d in dirs:
            if self.lib.fanotify_mark(self.fd, dw.FAN_MARK_ADD, mask, -100, d.encode()) != 0:
                raise OSError(ctypes.get_errno(), "fanotify_mark " + d)
            self.handles[self._handle(d)] = d

    def _handle(self, path: str) -> bytes:
        import ctypes
        buf = ctypes.create_string_buffer(8 + 128)
        ctypes.c_uint32.from_buffer(buf, 0).value = 128
        mount_id = ctypes.c_int()
        f = self.lib.name_to_handle_at
        f.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int]
        if f(-100, path.encode(), buf, ctypes.byref(mount_id), 0) != 0:
            raise OSError(ctypes.get_errno(), "name_to_handle_at " + path)
        n = ctypes.c_uint32.from_buffer(buf, 0).value
        return bytes(buf.raw[4:8 + n])              # handle_type + f_handle bytes

    def drain(self) -> List[Tuple[int, int, Optional[str], Optional[str]]]:
        """(mask, pid, directory, entry name) in queue order until EAGAIN."""
        out = []
        while True:
            try:
                buf = os.read(self.fd, 65536)
            except BlockingIOError:
                return out
            if not buf:
                return out
            off = 0
            while off + dw.META.size <= len(buf):
                ln, _v, _r, mlen, mask, fd, pid = dw.META.unpack_from(buf, off)
                if fd >= 0:
                    os.close(fd)
                d = name = None
                p = off + mlen
                while p + INFO_HDR.size <= off + ln:
                    itype, _pad, ilen = INFO_HDR.unpack_from(buf, p)
                    if ilen == 0:
                        break
                    if itype == FAN_EVENT_INFO_TYPE_DFID_NAME:
                        q = p + INFO_HDR.size + 8                     # skip fsid
                        hbytes = int.from_bytes(buf[q:q + 4], "little")
                        handle = bytes(buf[q + 4:q + 8 + hbytes])
                        d = self.handles.get(handle)
                        raw = buf[q + 8 + hbytes:p + ilen]
                        name = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
                    p += ilen
                out.append((mask, pid, d, name))
                off += ln if ln else dw.META.size


def new_journal_state() -> dict:
    return {"open": False, "write": False, "confirmed": 0, "ambiguous": 0, "out_of_order": 0,
            "journal_by_other_pid": 0}


def process_batch(state: dict, batch: list, names: dict, main_pid: int, writers: dict, foreign: list,
                  problems: list) -> None:
    """One drained batch (merged order is lost inside it). Every MainPID FAN_MODIFY of a DB is a single token
    used by at most one journal deletion of that DB: first the write recorded while the journal was open,
    then this batch's pool. A deletion with no token left is ambiguous."""
    pool = {k: 0 for k in state}
    for mask, pid, d, name in batch:
        if d is None or name is None or mask & dw.FAN_Q_OVERFLOW:
            continue
        key = names.get((d, name))
        if key is not None and mask & dw.FAN_MODIFY:
            writers[pid] = writers.get(pid, 0) + 1
            if pid != main_pid:
                foreign.append({"pid": pid, "db": key, "mask": hex(mask), "comm": dw.comm_of(pid)})
            else:
                pool[key] += 1
    for mask, pid, d, name in batch:
        if mask & dw.FAN_Q_OVERFLOW:
            problems.append("fanotify_overflow")
            continue
        if d is None or name is None:
            continue
        if name.endswith("-wal") or name.endswith("-shm"):
            if names.get((d, name[:-4])):
                problems.append("%s_wal_activity" % names[(d, name[:-4])])
            continue
        jkey = names.get((d, name[:-len("-journal")])) if name.endswith("-journal") else None
        if jkey is None:
            continue
        st = state[jkey]
        if pid != main_pid:
            st["journal_by_other_pid"] += 1
        if mask & FAN_CREATE:
            if st["open"] and not mask & FAN_DELETE:
                st["out_of_order"] += 1
            st["open"] = True
        if mask & FAN_DELETE:
            if not st["open"]:
                st["out_of_order"] += 1
                continue
            token = False
            if st["write"]:
                st["write"], token = False, True
            elif pool[jkey] > 0:
                pool[jkey] -= 1
                token = True
            st["confirmed" if (token and pid == main_pid) else "ambiguous"] += 1
            st["open"] = False
    for key, st in state.items():                    # a write while the journal stays open is its token
        if st["open"] and pool[key] > 0 and not st["write"]:
            st["write"] = True


def check_connects_dynamic(rep: Report, main_pid: int, paths: Dict[str, str], window_s: int) -> None:
    """Effective settings of every connection of the running bot over the whole window, from ONE fanotify
    queue (FAN_REPORT_DFID_NAME). The kernel merges queued events of the same name and PID into one event at
    the position of the first (measured: a commit arrives as journal 0x302 = CREATE|MODIFY|DELETE, then DB
    0x2), so the order inside a cycle is not observable. What is observable and proves DELETE mode:
    - per DB, journal events by MainPID that carry the DELETE bit (PERSIST never deletes the journal, TRUNCATE
      only shrinks it, WAL uses -wal), each matched by a MainPID FAN_MODIFY of that DB in the same batch or
      while the journal was open; a journal deletion without such a write is ambiguous (NOT_VERIFIED);
      a deletion without a creation, or a journal still present at the end, FAILs;
    - every FAN_MODIFY of either DB comes from MainPID (Codex rule (b)); a bare FAN_CLOSE_WRITE is not
      watched here (no write);
    - /proc/<MainPID>/maps sampled every second: never a mapping of either DB; never a -wal / -shm."""
    import select
    import time
    problems, ev = [], {"window_s": window_s}
    names = {}
    for key in ("closes", "cache"):
        d, name = os.path.split(paths[key])
        names[(d, name)] = key
    try:
        fan = OrderedFan(sorted({d for d, _n in names}))
    except OSError as exc:
        rep.add("E4.4b_settings_effective", "NOT_VERIFIED", reason="fanotify DFID_NAME: %s" % exc)
        return
    state = {k: new_journal_state() for k in ("closes", "cache")}
    writers, foreign, samples = {}, [], 0
    last_sample = 0.0
    deadline = time.monotonic() + window_s
    try:
        while time.monotonic() < deadline:
            select.select([fan.fd], [], [], 0.2)
            process_batch(state, fan.drain(), names, main_pid, writers, foreign, problems)
            now = time.monotonic()
            if now - last_sample >= 1.0:
                last_sample = now
                with open("/proc/%d/maps" % main_pid, encoding="utf-8", errors="replace") as fh:
                    maps = fh.read()
                samples += 1
                for key in ("closes", "cache"):
                    if paths[key] in maps:
                        problems.append("%s_mapped" % key)
                    for side in ("-wal", "-shm"):
                        if os.path.exists(paths[key] + side):
                            problems.append("%s%s_present" % (key, side))
    finally:
        os.close(fan.fd)
    if foreign:
        problems.append("foreign_modify:%s" % sorted({f["pid"] for f in foreign}))
    for key, st in state.items():
        if st["out_of_order"]:
            problems.append("%s_journal_out_of_order" % key)
        if os.path.lexists(paths[key] + "-journal"):            # end state on disk, whatever the events say
            problems.append("%s_journal_present_at_end" % key)
        elif st["open"]:
            st["unfinished"] = True
    ev.update(journal=state, modify_writers=writers, foreign_modify=foreign[:50], maps_samples=samples)
    problems = sorted(set(problems))
    if problems:
        rep.add("E4.4b_settings_effective", "FAIL", problems=problems, **ev)
    elif any(st["ambiguous"] or not st["confirmed"] or st.get("unfinished") for st in state.values()):
        rep.add("E4.4b_settings_effective", "NOT_VERIFIED", reason="ambiguous or no confirmed cycle", **ev)
    else:
        rep.add("E4.4b_settings_effective", "PASS", **ev)


# ── E4.5 / E4.6: interpreter and SQLite library of the running bot ──────────────────────────────────────
LIB_PROBE = r"""
import ctypes, json, sqlite3, sys
lib = ctypes.CDLL(sys.argv[1])
lib.sqlite3_open_v2.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_char_p]
lib.sqlite3_file_control.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]
lib.sqlite3_close.argtypes = [ctypes.c_void_p]
def vfsname(path):
    db = ctypes.c_void_p()
    if lib.sqlite3_open_v2(path.encode(), ctypes.byref(db), 1, None) != 0:   # SQLITE_OPEN_READONLY
        return None
    out = ctypes.c_char_p()
    rc = lib.sqlite3_file_control(db, b"main", 12, ctypes.byref(out))         # SQLITE_FCNTL_VFSNAME
    name = out.value.decode() if rc == 0 and out.value else None
    lib.sqlite3_close(db)
    return name
class VFS(ctypes.Structure):
    _fields_ = [("iVersion", ctypes.c_int), ("szOsFile", ctypes.c_int), ("mxPathname", ctypes.c_int),
                ("pNext", ctypes.c_void_p), ("zName", ctypes.c_char_p)]
lib.sqlite3_vfs_find.restype = ctypes.POINTER(VFS)
lib.sqlite3_vfs_find.argtypes = [ctypes.c_char_p]
lib.sqlite3_libversion.restype = ctypes.c_char_p
c = sqlite3.connect(":memory:")
opts = [r[0] for r in c.execute("PRAGMA compile_options")]
out = {"python": sys.version.split()[0], "sqlite_version": sqlite3.sqlite_version,
       "lib_version": lib.sqlite3_libversion().decode(), "compile_options": opts,
       "default_vfs": lib.sqlite3_vfs_find(None).contents.zName.decode()}
if len(sys.argv) > 2:
    f = sqlite3.connect(sys.argv[2])
    out["mmap_size_new_connection"] = f.execute("PRAGMA mmap_size").fetchone()[0]
    out["journal_mode_copy"] = f.execute("PRAGMA journal_mode").fetchone()[0]
    f.close()
    out["vfsname_main"] = vfsname(sys.argv[2])
print(json.dumps(out))
"""


EXE_RE = r"^/usr/bin/python3\.[0-9]+$"
LIB_RE = r"^/usr/lib/x86_64-linux-gnu/libsqlite3\.so\.0(\.[0-9]+)*$"


def trusted_system_file(path: str, pattern: str) -> Tuple[bool, str]:
    """Allowlisted path, root-owned regular file, not writable by group or others (also its directory)."""
    import re
    real = os.path.realpath(path)
    if not re.match(pattern, real):
        return False, "not_allowlisted:" + real
    for p in (real, os.path.dirname(real)):
        st = os.lstat(p)
        if st.st_uid != 0 or st.st_mode & 0o022:
            return False, "not_root_only:" + p
    if not stat.S_ISREG(os.lstat(real).st_mode):
        return False, "not_regular:" + real
    return True, real


def check_runtime(rep: Report, main_pid: int, copies: Dict[str, str]) -> None:
    exe = os.readlink("/proc/%d/exe" % main_pid)
    with open("/proc/%d/maps" % main_pid, encoding="utf-8", errors="replace") as fh:
        libs = sorted({line.split()[-1] for line in fh if "libsqlite3" in line})
    ok_exe, exe_real = trusted_system_file(exe, EXE_RE)
    ok_lib, lib_real = trusted_system_file(libs[0], LIB_RE) if len(libs) == 1 else (False, "library not unique")
    rep.add("E4.5_bot_interpreter_and_library", "PASS" if ok_exe and ok_lib else "FAIL", exe=exe_real,
            libsqlite3=lib_real, mapped=libs)
    if not (ok_exe and ok_lib):
        rep.add("E4.6_sqlite_library", "NOT_VERIFIED", reason="interpreter or library not trusted; not executed")
        return
    exe, libs = exe_real, [lib_real]
    results = {}
    for name, copy in (copies.items() or [("none", None)]):
        args = [exe, "-I", "-c", LIB_PROBE, libs[0]] + ([copy] if copy else [])
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            rep.add("E4.6_sqlite_library", "FAIL", reason="probe failed", stderr=r.stderr[-400:])
            return
        results[name] = json.loads(r.stdout)
    first = next(iter(results.values()))
    atomic = [o for o in first["compile_options"] if any(a in o for a in ATOMIC)]
    problems = []
    if atomic:
        problems.append("atomic_write_options:%s" % atomic)
    if first["default_vfs"] != "unix":
        problems.append("default_vfs:%s" % first["default_vfs"])
    if first["sqlite_version"] != first["lib_version"]:
        problems.append("python_module_and_mapped_library_differ")
    for name, res in results.items():
        if name == "none":
            continue
        if res.get("mmap_size_new_connection") != 0:
            problems.append("mmap_size:%s:%s" % (name, res.get("mmap_size_new_connection")))
        if res.get("journal_mode_copy") != "delete":
            problems.append("journal_mode:%s:%s" % (name, res.get("journal_mode_copy")))
        if res.get("vfsname_main") != "unix":
            problems.append("vfsname:%s:%s" % (name, res.get("vfsname_main")))
    status = "PASS" if not problems and copies else ("NOT_VERIFIED" if not copies else "FAIL")
    rep.add("E4.6_sqlite_library", status, results=results, problems=problems)


# ── E4.7 / E4.8 / E4.9 / E4.10: files, consistent copies, /proc, fanotify ──────────────────────────────
def check_files(rep: Report, paths: Dict[str, str], cwd: str) -> None:
    problems, ev = [], {}
    if os.path.realpath(cwd) != cwd:
        problems.append("working_directory_not_canonical")
    for key in ("closes", "cache"):
        p = paths[key]
        try:
            lc.canonical(p)
        except lc.Fail as exc:
            problems.append("%s:%s" % (key, exc))
        st = os.lstat(p)
        fs = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", p], capture_output=True, text=True,
                            timeout=30).stdout.strip()
        ev[key] = {"path": p, "fstype": fs, "regular": stat.S_ISREG(st.st_mode), "nlink": st.st_nlink}
        if fs != "ext4" or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            problems.append("%s:fs_or_file" % key)
    rep.add("E4.7_db_files_canonical_ext4", "PASS" if not problems else "FAIL", files=ev, problems=problems)


def consistent_copies(rep: Report, paths: Dict[str, str], main_pid: int, work: str) -> Dict[str, str]:
    copies, ev = {}, {}
    import time
    for key in ("closes", "cache"):
        p = paths[key]
        st = os.stat(p)
        dst = os.path.join(work, key + ".sqlite")
        reasons = []
        for attempt in range(1, 31):                  # the exporter's retry budget (30 x 1 s)
            if os.path.lexists(dst):
                os.remove(dst)
            fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            try:
                res = lc.copy_once(p, fd, {main_pid}, (st.st_dev, st.st_ino))
            finally:
                os.close(fd)
            if res.ok:
                copies[key] = dst
                break
            if res.reason.startswith("foreign_holder"):
                try:
                    who = sorted(lc.holders((st.st_dev, st.st_ino)))
                    reasons.append("%s:%s" % (res.reason, [(p, dw.comm_of(p)) for p in who]))
                except lc.Fail as exc:
                    reasons.append("%s:scan_failed:%s" % (res.reason, exc))
            else:
                reasons.append(res.reason)
            time.sleep(1.0)
        ev[key] = {"ok": key in copies, "attempts": len(reasons) + (1 if key in copies else 0),
                   "discarded": reasons}
        try:
            ev[key + "_holders"] = sorted(lc.holders((st.st_dev, st.st_ino)))
        except lc.Fail as exc:
            ev[key + "_holders"] = "scan_failed:%s" % exc
    status = "PASS" if len(copies) == 2 else "NOT_VERIFIED"
    rep.add("E4.8_consistent_copies", status, attempts=ev, main_pid=main_pid)
    return copies


def check_proc_and_fanotify(rep: Report, paths: Dict[str, str], selftest_wall: float) -> None:
    try:
        lc.holders((0, 0))
        rep.add("E4.9_proc_fd_access", "PASS")
    except lc.Fail as exc:
        rep.add("E4.9_proc_fd_access", "FAIL", reason=str(exc))
    rel = os.uname().release
    cfg = "/boot/config-%s" % rel
    try:
        with open(cfg, encoding="utf-8") as fh:
            enabled = any(line.strip() == "CONFIG_FANOTIFY=y" for line in fh)
    except OSError:
        enabled = None
    try:
        fan = dw.Fanotify()
        os.close(fan.fd)
        init_ok = True
    except Exception as exc:                      # noqa: BLE001
        init_ok = "%s" % exc
    devs = {"tmp": os.stat("/tmp").st_dev, "cache": os.stat(paths["cache"]).st_dev,
            "closes": os.stat(paths["closes"]).st_dev}               # the 3b self-test ran under /tmp
    same_fs = len(set(devs.values())) == 1
    with open("/proc/uptime", encoding="ascii") as fh:
        uptime = float(fh.read().split()[0])
    import time
    same_boot = time.time() - uptime < selftest_wall
    ok = enabled is True and init_ok is True and same_fs and same_boot
    rep.add("E4.10_fanotify", "PASS" if ok else ("NOT_VERIFIED" if enabled is None else "FAIL"),
            kernel=rel, config_fanotify=enabled, fanotify_init=init_ok, st_dev=devs, db_fs_equals_selftest_fs=same_fs,
            booted_before_selftest=same_boot,
            selftest_cases=["test_dbwatch_foreign_write (FAN_MODIFY pid = writer, not watcher)",
                            "test_dbwatch_real_mainpid_change (FAN_MODIFY pid = declared MainPID)",
                            "test_dbwatch_writer_crash_under_alias (inode mark, alias name)"],
            selftest="_workspace/2026-12-07_pdj_phase3b_server_selftest.md")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="E4 read-only checks")
    ap.add_argument("--root", default="/opt/cryptomaster")
    ap.add_argument("--artifact")
    ap.add_argument("--artifact-sha256", help="postimage hash from artifact/MANIFEST.sha256")
    ap.add_argument("--journal-window", type=int, default=2700, help="seconds to observe journal cycles")
    ap.add_argument("--selftest-wall", type=float, required=True, help="unix time of the 3b self-test run")
    ap.add_argument("--unit", default="cryptomaster")
    args = ap.parse_args(argv)
    rep = Report()
    svc = lc.systemctl_show(args.unit)
    main_pid = svc["MainPID"]
    cwd = os.readlink("/proc/%d/cwd" % main_pid)
    paths = lc.live_paths(main_pid)
    work = tempfile.mkdtemp(prefix="pdj_e4_", dir="/tmp")
    try:
        check_code(rep, args.root, args.artifact, args.artifact_sha256)
        with open("/proc/%d/environ" % main_pid, "rb") as fh:
            environ = dict(kv.split("=", 1) for kv in fh.read().decode("utf-8", "replace").split("\0") if "=" in kv)
        db_idents = frozenset((os.stat(paths[k]).st_dev, os.stat(paths[k]).st_ino) for k in ("closes", "cache"))
        check_connects_static(rep, args.root, environ, cwd, db_idents)
        check_files(rep, paths, cwd)
        copies = consistent_copies(rep, paths, main_pid, work)
        check_runtime(rep, main_pid, copies)
        check_proc_and_fanotify(rep, paths, args.selftest_wall)
        check_connects_dynamic(rep, main_pid, paths, args.journal_window)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    after = lc.systemctl_show(args.unit)
    rep.add("E4.0_service_unchanged", "PASS" if after == svc else "FAIL", before=svc, after=after)
    print(json.dumps({"verdict": rep.verdict(), "items": rep.items}, sort_keys=True, indent=1, default=str))
    return 0 if rep.verdict() == "E4_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
