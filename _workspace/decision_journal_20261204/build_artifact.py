"""Build the phase-2a hook artifact from verified server bytes (design rev. 16, §A0-§A4, §E4).

Input : server_copy/<file> (sha256 pinned in server_copy/SHA256SUMS.server)
Output: artifact/src/services/<file> + artifact/MANIFEST.sha256 (pre- and post-image hashes)

Every patch is an exact, unique anchor; the replacement inherits the anchor's line endings (the server files
mix CRLF and LF). Outside the anchors the bytes are unchanged. Run: python build_artifact.py
"""
import hashlib
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "server_copy"
OUT = HERE / "artifact" / "src" / "services"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def patch(data: bytes, anchor: str, replacement: str, name: str) -> bytes:
    """Each newline of the anchor matches CRLF or LF; the replacement takes the first matched line ending."""
    pattern = rb"\r?\n".join(re.escape(part.encode("utf-8")) for part in anchor.split("\n"))
    hits = list(re.finditer(pattern, data))
    if len(hits) != 1:
        sys.exit(f"{name}: anchor found {len(hits)} times: {anchor[:60]!r}")
    m = hits[0]
    eol_m = re.search(rb"\r?\n", m.group(0))
    eol = eol_m.group(0).decode() if eol_m else "\n"
    return data[:m.start()] + replacement.replace("\n", eol).encode("utf-8") + data[m.end():]


# ── market_stream.py ─────────────────────────────────────────────────────────────────────────────────────
MS = [
("""_symbol_prices: dict[str, float] = {}
""", """_symbol_prices: dict[str, float] = {}

# ── Decision journal (PAPER research, design rev. 16 §A0) — bound at activation; None = disabled ──────────
_J = None          # pre-bound paper_decision_journal_v1 ingest
_J_FAULT = None    # pre-bound paper_decision_journal_v1.hook_fault
"""),
("""def _dispatch(sym: str, bid: float, ask: float, bid_qty: float = 0.0, ask_qty: float = 0.0) -> None:
    \"\"\"Compute OBI, publish price_tick, push into SignalEngine.\"\"\"
    if not sym or bid <= 0 or ask <= 0:
        return
""", """def _dispatch(sym: str, bid: float, ask: float, bid_qty: float = 0.0, ask_qty: float = 0.0,
              src: str = "unknown", qty_present=None) -> None:
    \"\"\"Compute OBI, publish price_tick, push into SignalEngine.\"\"\"
    if not sym or bid <= 0 or ask <= 0:
        return
    _jr = _J
    if _jr is not None:
        try:
            _jr(sym, bid, ask, bid_qty, ask_qty, qty_present, src)
        except Exception:
            try:
                _J_FAULT()
            except Exception:
                pass
"""),
("""            bid_qty = float(data.get("B", 0)),
            ask_qty = float(data.get("A", 0)),
        )""", """            bid_qty = float(data.get("B", 0)),
            ask_qty = float(data.get("A", 0)),
            src     = "binance_ws",
            qty_present = ("B" in data and "A" in data),
        )"""),
("""                        bid_qty = float(t.get("bidQty", 0)),
                        ask_qty = float(t.get("askQty", 0)),
                    )""", """                        bid_qty = float(t.get("bidQty", 0)),
                        ask_qty = float(t.get("askQty", 0)),
                        src     = "binance_rest",
                        qty_present = ("bidQty" in t and "askQty" in t),
                    )"""),
("""                        _dispatch(sym=sym, bid=p * 0.9999, ask=p * 1.0001)""",
 """                        _dispatch(sym=sym, bid=p * 0.9999, ask=p * 1.0001, src="coingecko", qty_present=False)"""),
]

# ── p0_8_plus_live_pipeline.py ───────────────────────────────────────────────────────────────────────────
PL = [
("""log = logging.getLogger(__name__)
""", """log = logging.getLogger(__name__)

# Decision journal (PAPER research, design rev. 16 §A2/§A3). Import has no side effects and a failed import
# leaves _pdj = None (no hook acts); every hook below is wrapped and only acts while the journal is enabled.
# _PDJ_SEQ = [run_id, attempt_seq] of this process.
try:
    from src.services import paper_decision_journal_v1 as _pdj
except Exception:
    _pdj = None
_PDJ_SEQ = [0, 0]


def _pdj_fault() -> None:
    try:
        _pdj.hook_fault()
    except Exception:
        pass
"""),
("""    discipline (§8.1 spirit).\"\"\"
    from src.services.paper_trade_executor import open_paper_position
""", """    discipline (§8.1 spirit).\"\"\"
    if _pdj is not None:
        try:
            _pdj.note_pipeline_tick()
            _PDJ_SEQ[0] += 1
        except Exception:
            pass
    from src.services.paper_trade_executor import open_paper_position
"""),
("""                signal_dict, extra = _map_to_legacy_signal(r, price)
                result = open_paper_position(
                    signal_dict, price, time.time(),
                    reason="P0_8_PLUS_EVIDENCE_COLLECTION",
                    extra=extra,
                )""", """                signal_dict, extra = _map_to_legacy_signal(r, price)
                _pdj_att = None
                try:
                    if _pdj is not None and _pdj._ENABLED:
                        _PDJ_SEQ[1] += 1
                        _sg = r.signal
                        try:  # same identity rule as the executor; invalid identity -> executor blocks
                            from src.services.paper_trade_executor import _paper_decision_identity
                            _pdj_ident = _paper_decision_identity(signal_dict, extra) or {}
                        except ValueError:
                            _pdj_ident = {}
                        _pdj_att = {"run_id": _PDJ_SEQ[0], "attempt_seq": _PDJ_SEQ[1],
                                    "decision_id": _pdj_ident.get("decision_id"),
                                    "decision_namespace": _pdj_ident.get("decision_namespace"),
                                    "decision_trade_id": _pdj_ident.get("trade_id"),
                                    "side_sign": 1 if _normalize_side(r.side) == "BUY" else -1,
                                    "reference_price": getattr(_sg, "reference_price", None),
                                    "signal_id": getattr(_sg, "signal_id", None),
                                    "learning_source": getattr(_sg, "learning_source", None),
                                    "regime": r.regime,
                                    "gross_expected_move_bps": getattr(_sg, "gross_expected_move_bps", None),
                                    "uncertainty_buffer_bps": getattr(_sg, "uncertainty_buffer_bps", None)}
                        _pdj_rref = _pdj.boundary(r.symbol, _pdj_att)
                        if _pdj_rref is not None:
                            extra["research_ref"] = _pdj_rref
                except Exception:
                    _pdj_fault()
                _pdj_m0 = _pdj_m1 = None
                try:
                    _pdj_m0 = time.monotonic_ns() if _pdj_att is not None else None
                except Exception:
                    _pdj_fault()
                _entry_wall = time.time()
                try:
                    _pdj_m1 = time.monotonic_ns() if _pdj_att is not None else None
                except Exception:
                    _pdj_fault()
                result = open_paper_position(
                    signal_dict, price, _entry_wall,
                    reason="P0_8_PLUS_EVIDENCE_COLLECTION",
                    extra=extra,
                )
                try:
                    if _pdj_att is not None:
                        _pdj.put_attempt({"attempt_seq": _pdj_att["attempt_seq"], "run_id": _pdj_att["run_id"],
                                          "symbol": r.symbol, "strategy_id": r.strategy_id,
                                          "decision_id": _pdj_att["decision_id"],
                                          "decision_namespace": _pdj_att["decision_namespace"],
                                          "decision_trade_id": _pdj_att["decision_trade_id"],
                                          "status": result.get("status"), "reason": result.get("reason"),
                                          "trade_id": result.get("trade_id"),
                                          "anchor": {"m0": _pdj_m0, "m1": _pdj_m1, "entry_wall": _entry_wall}})
                except Exception:
                    _pdj_fault()"""),
("""    enabled = os.getenv("PAPER_P0_8_PLUS_LIVE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        log.info("[P0_8_PLUS_LIVE] pipeline thread disabled (default) via PAPER_P0_8_PLUS_LIVE_ENABLED")
        return None
""", """    enabled = os.getenv("PAPER_P0_8_PLUS_LIVE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        log.info("[P0_8_PLUS_LIVE] pipeline thread disabled (default) via PAPER_P0_8_PLUS_LIVE_ENABLED")
        return None
    if _pdj is not None:
        try:
            if _pdj.flag_enabled():
                _pdj.activate_runtime()
        except Exception:
            _pdj_fault()
"""),
]

# ── paper_trade_executor.py ──────────────────────────────────────────────────────────────────────────────
EX = [
("""_STATE_FILE = "data/paper_open_positions.json"
""", """_STATE_FILE = "data/paper_open_positions.json"

# ── Decision journal research fields (design rev. 16 §A3), fixed at process start ──────────────────────
# Flag off (or a failed import/identity): _PDJ_ON is False and nothing below changes behaviour or bytes,
# except that a "research" key left in loaded state by an earlier flag-on process is kept out of every
# operational copy (getters, closed_trade, prepare) regardless of the flag.
_PDJ_ON = False
_PDJ_BOOT_ID = None
_PDJ_NONCE = None
try:
    from src.services import paper_decision_journal_v1 as _pdj
    if _pdj.flag_enabled():
        try:
            with open("/proc/sys/kernel/random/boot_id", "r", encoding="ascii") as _pdj_fh:
                _PDJ_BOOT_ID = _pdj_fh.read().strip() or None
        except Exception:
            _PDJ_BOOT_ID = None
        _PDJ_NONCE = os.urandom(16).hex()
        _PDJ_ON = True
except Exception:
    _pdj = None
    _PDJ_ON = False
_OPEN_SEQ = 0
_FOREIGN_JSON_WRITES = 0
_RESEARCH_WRITE_ERRORS = 0
_PDJ_LAST_STATE_INO = None
_PDJ_REF_INT = ("run_id", "attempt_seq", "boundary_mono_ns")


def _pdj_fault() -> None:
    try:
        _pdj.hook_fault()
    except Exception:
        pass


def _pdj_counters():
    \"\"\"Read-only counter snapshot for the journal watchdog (A0 bod 6); no lock, no I/O.
    _OPEN_SEQ only counts opens whose state save succeeded.\"\"\"
    return (_OPEN_SEQ, _FOREIGN_JSON_WRITES, _RESEARCH_WRITE_ERRORS, os.getpid(), _PDJ_NONCE)


def _pdj_strip(pos: dict) -> dict:
    \"\"\"Shallow copy without the research key: operational readers see flag-off keys.\"\"\"
    return {k: v for k, v in pos.items() if k != "research"}


def _pdj_ref(extra) -> Optional[dict]:
    \"\"\"research_ref reduced to its four expected scalars, each read once: counters and the monotonic stamp
    must be plain ints in [0, 2**63); anything else stores None, so the state save can never fail on it.\"\"\"
    try:
        ref = (extra or {}).get("research_ref")
        if not isinstance(ref, dict):
            return None
        out = {k: ref.get(k) for k in _PDJ_REF_INT + ("collecting",)}
        if type(out["collecting"]) is not bool:
            return None
        if any(type(out[k]) is not int or not 0 <= out[k] < 2 ** 63 for k in _PDJ_REF_INT):
            return None
        return out
    except Exception:
        return None


def _pdj_check_foreign_json(tmp_path: str):
    \"\"\"Before os.replace: the current state file must be the inode this process wrote last (rev. 12).
    Returns the temp file's inode; it becomes 'ours' only after the replace succeeded (_pdj_note_ino).\"\"\"
    global _FOREIGN_JSON_WRITES
    try:
        new_ino = os.stat(tmp_path).st_ino
        try:
            cur_ino = os.stat(_STATE_FILE).st_ino
        except FileNotFoundError:
            cur_ino = None
        if _PDJ_LAST_STATE_INO is not None and cur_ino != _PDJ_LAST_STATE_INO:
            _FOREIGN_JSON_WRITES += 1
        return new_ino
    except Exception:
        _pdj_fault()
        return None


def _pdj_note_ino(ino) -> None:
    global _PDJ_LAST_STATE_INO
    if ino is not None:
        _PDJ_LAST_STATE_INO = ino


def _pdj_after_prepare(entry: dict, research, delivery: str) -> None:
    \"\"\"After a committed prepare (A3 rev. 16, A4): close event + research_close via put_nowait only.\"\"\"
    global _RESEARCH_WRITE_ERRORS
    try:
        mono = time.monotonic_ns()
        ct = entry.get("closed_trade") or {}
        _pdj.put_close({"trade_id": entry.get("trade_id"), "close_mono_ns": mono, "delivery": delivery,
                        "exit_ts": ct.get("exit_ts"), "exit_price": ct.get("exit_price"),
                        "exit_reason": ct.get("exit_reason"), "net_pnl_pct": ct.get("net_pnl_pct"),
                        "stage": entry.get("stage")})
        if research is not None:
            ok = _pdj.put_research_close(entry.get("trade_id"), research, {
                "boot_id": _PDJ_BOOT_ID, "pid": os.getpid(), "proc_nonce": _PDJ_NONCE, "mono_ns": mono})
            if not ok:
                _RESEARCH_WRITE_ERRORS += 1
    except Exception:
        _RESEARCH_WRITE_ERRORS += 1
        _pdj_fault()
"""),
("""            os.replace(tmp_file, _STATE_FILE)
            tmp_file = None
        return True""", """            _pdj_ino = _pdj_check_foreign_json(tmp_file) if _PDJ_ON else None
            os.replace(tmp_file, _STATE_FILE)
            tmp_file = None
            if _pdj_ino is not None:
                _pdj_note_ino(_pdj_ino)
        return True"""),
("""        dict: {"trade_id": ..., "status": "opened", "symbol": ..., ...}
    \"\"\"
""", """        dict: {"trade_id": ..., "status": "opened", "symbol": ..., ...}
    \"\"\"
    global _OPEN_SEQ
    _pdj_open_mono = None
    if _PDJ_ON:
        try:
            _pdj_open_mono = time.monotonic_ns()
        except Exception:
            _pdj_fault()
"""),
("""    if decision_identity is not None:
        position.update(decision_identity)
""", """    if decision_identity is not None:
        position.update(decision_identity)

    _pdj_open_copy = None
    if _PDJ_ON:
        try:
            position["research"] = {"boot_id": _PDJ_BOOT_ID, "pid": os.getpid(), "proc_nonce": _PDJ_NONCE,
                                    "open_mono_ns": _pdj_open_mono, "open_seq": None,
                                    "ref": _pdj_ref(extra)}
        except Exception:
            _pdj_fault()
"""),
("""        _POSITIONS[trade_id] = position
        try:
            _require_paper_state_save()
        except OSError:
            _POSITIONS.pop(trade_id, None)
            return {"status": "blocked", "reason": "paper_state_save_failed"}
""", """        _POSITIONS[trade_id] = position
        _pdj_seq_taken = False
        if _PDJ_ON and isinstance(position.get("research"), dict):
            # candidate number under the lock; the watchdog-visible counter moves only after a saved open
            position["research"]["open_seq"] = _OPEN_SEQ + 1
            _pdj_seq_taken = True
        try:
            _require_paper_state_save()
        except OSError:
            _POSITIONS.pop(trade_id, None)
            return {"status": "blocked", "reason": "paper_state_save_failed"}
        if _pdj_seq_taken:
            _OPEN_SEQ += 1
            try:
                _pdj_open_copy = {k: position.get(k) for k in (
                    "trade_id", "symbol", "side", "learning_source", "entry_price", "entry_ts", "tp", "sl",
                    "tp_sl_profile", "size_usd", "paper_cost_contract_version", "paper_fee_round_trip_fraction",
                    "paper_slippage_round_trip_fraction", "training_bucket", "bucket", "explore_bucket",
                    "paper_source", "mode", "max_hold_s", "timeout_s")}
            except Exception:
                _pdj_fault()
"""),
("""    log.warning(
        "[PAPER_ENTRY] symbol=%s side=%s price=%.8f size_usd=%.2f ev=%.4f score=%.3f reason=%s",""",
 """    if _pdj_open_copy is not None:
        try:
            _pdj_open_copy["effective_hold_s"] = _effective_paper_hold_s(dict(_pdj_open_copy))
            _pdj.put_open(_pdj_open_copy)
        except Exception:
            _pdj_fault()

    log.warning(
        "[PAPER_ENTRY] symbol=%s side=%s price=%.8f size_usd=%.2f ev=%.4f score=%.3f reason=%s","""),
("""                pos = dict(_POSITIONS[trade_id])
            with _CLOSED_TRADES_LOCK:
                if trade_id in _CLOSED_TRADES_THIS_SESSION:
                    continue
                _CLOSED_TRADES_THIS_SESSION.add(trade_id)""", """                pos = dict(_POSITIONS[trade_id])
            _pdj_research = pos.pop("research", None)   # always: no research key in closed_trade/prepare
            with _CLOSED_TRADES_LOCK:
                if trade_id in _CLOSED_TRADES_THIS_SESSION:
                    continue
                _CLOSED_TRADES_THIS_SESSION.add(trade_id)"""),
("""            _commit_paper_close_result(closed_trade, pos, {
                "gross_pnl_pct": 0.0, "net_pnl_pct": 0.0, "outcome": "FLAT",
            })""", """            _commit_paper_close_result(closed_trade, pos, {
                "gross_pnl_pct": 0.0, "net_pnl_pct": 0.0, "outcome": "FLAT",
            }, research=_pdj_research)"""),
("""    for entry in journal.pending():
        try:
            _finalize_journal_close(journal, entry)""", """    for entry in journal.pending():
        try:
            if _PDJ_ON:
                _pdj_after_prepare(entry, None, "recovery")
            _finalize_journal_close(journal, entry)"""),
("""def _commit_paper_close_result(closed_trade: dict, pos: dict, pnl_data: dict) -> None:
    position_id = closed_trade["trade_id"]
    try:
        journal = _paper_close_journal()
        entry = journal.prepare(closed_trade, pos, pnl_data)
        _finalize_journal_close(journal, entry)""", """def _commit_paper_close_result(closed_trade: dict, pos: dict, pnl_data: dict, research=None) -> None:
    position_id = closed_trade["trade_id"]
    try:
        journal = _paper_close_journal()
        entry = journal.prepare(closed_trade, pos, pnl_data)
        if _PDJ_ON:
            _pdj_after_prepare(entry, research, "normal")
        _finalize_journal_close(journal, entry)"""),
("""        if position_id not in _POSITIONS:
            return None
        pos = dict(_POSITIONS[position_id])
""", """        if position_id not in _POSITIONS:
            return None
        pos = dict(_POSITIONS[position_id])
    _pdj_research = pos.pop("research", None)   # always: no research key in closed_trade/prepare
"""),
("""    _commit_paper_close_result(closed_trade, pos, pnl_data)
    return closed_trade""", """    _commit_paper_close_result(closed_trade, pos, pnl_data, research=_pdj_research)
    return closed_trade"""),
("""    with _POSITION_LOCK:
        return [dict(pos) for pos in _POSITIONS.values()]""", """    with _POSITION_LOCK:
        return [_pdj_strip(pos) for pos in _POSITIONS.values()]"""),
("""    with _POSITION_LOCK:
        if trade_id in _POSITIONS:
            return dict(_POSITIONS[trade_id])
    return None""", """    with _POSITION_LOCK:
        if trade_id in _POSITIONS:
            return _pdj_strip(_POSITIONS[trade_id])
    return None"""),
("""    with _POSITION_LOCK:
        return dict(_POSITIONS)
""", """    with _POSITION_LOCK:
        return {tid: (_pdj_strip(pos) if "research" in pos else pos) for tid, pos in _POSITIONS.items()}
"""),
]

FILES = {"market_stream.py": MS, "p0_8_plus_live_pipeline.py": PL, "paper_trade_executor.py": EX}


def main() -> None:
    pins = {}
    for line in (SRC / "SHA256SUMS.server").read_text().splitlines():
        if line.strip():
            digest, fname = line.split()
            pins[fname] = digest
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, patches in FILES.items():
        pre = (SRC / name).read_bytes()
        if sha(pre) != pins[name]:
            sys.exit(f"{name}: server copy does not match the pinned hash")
        post = pre
        for anchor, repl in patches:
            post = patch(post, anchor, repl, name)
        (OUT / name).write_bytes(post)
        manifest.append(f"{name} pre={sha(pre)} post={sha(post)}")
    journal = (HERE.parent.parent / "src" / "services" / "paper_decision_journal_v1.py").read_bytes()
    (OUT / "paper_decision_journal_v1.py").write_bytes(journal)
    manifest.append(f"paper_decision_journal_v1.py pre=ABSENT post={sha(journal)}")
    (HERE / "artifact" / "MANIFEST.sha256").write_text("\n".join(manifest) + "\n")
    print("\n".join(manifest))


if __name__ == "__main__":
    main()
