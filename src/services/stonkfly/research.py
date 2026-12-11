"""Pure offline controls and accounting; never an execution/admission source.

Costs are supplied by CryptoMaster's CostBreakdown, not Stonkfly defaults.
First-crossing outcomes reuse the existing shadow counterfactual evaluator.
These summaries describe hypothetical independent trades, not a sized portfolio.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
import math
import random
import statistics
from types import MappingProxyType
from typing import Mapping, Protocol, Sequence

from src.core.trade_metrics_contract import classify_outcome, compute_profit_factor, compute_win_rate
from src.services.cost_model import CostBreakdown
from src.services.exit_pnl import canonical_close_pnl

from .config import canonical_hash

LABELS = ("BUY", "SELL", "HOLD")
VARIANTS = ("stonkfly_frozen_v1", "stonkfly_plastic_v1")
DIRECTIONAL_VARIANTS = ("stonkfly_frozen_directional_offline_v1", "stonkfly_plastic_directional_offline_v1")


class ShadowPath(Protocol):
    """Read-only shape supplied by the existing shadow counterfactual loader."""
    oid: str
    symbol: str
    side: str
    regime: str
    signal_ts_ms: int
    first_cross: Mapping[tuple[str, int], int]
    final_close_bps: float
    data_quality: str
    horizon_ms: int | None


def _finite(value: float, *, positive: bool = False, nonnegative: bool = False) -> None:
    if isinstance(value, bool) or not math.isfinite(value):
        raise ValueError("nonfinite_research_value")
    if (positive and value <= 0) or (nonnegative and value < 0):
        raise ValueError("invalid_research_value")


def _timestamp(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("invalid_research_timestamp")


@dataclass(frozen=True)
class RewardDecision:
    decision_id: str
    strategy_id: str
    symbol: str
    side: str
    entry_timestamp_ms: int

    def __post_init__(self) -> None:
        if not all((self.decision_id, self.strategy_id, self.symbol)):
            raise ValueError("missing_reward_identity")
        if self.side not in ("BUY", "SELL", "LONG", "SHORT"):
            raise ValueError("invalid_reward_side")
        _timestamp(self.entry_timestamp_ms)


@dataclass(frozen=True)
class TradeOutcome:
    """One attributable close. Money and notional are USD; time is UTC ms.

    Positive funding means a cost; negative funding is an actual credit.
    Entry fees, spread and slippage must not already be included in gross_pnl.
    """
    decision_id: str
    strategy_id: str
    symbol: str
    side: str
    entry_timestamp_ms: int
    exit_timestamp_ms: int
    exit_reason: str
    exit_profile: str
    gross_pnl: float
    fees: float
    size_usd: float
    funding: float = 0.0
    slippage: float = 0.0
    spread_cost: float = 0.0
    latency_cost: float = 0.0
    regime: str = "UNKNOWN"
    observation_id: str = ""
    input_sha256: str = ""
    cost_signature: str = ""

    def __post_init__(self) -> None:
        RewardDecision(self.decision_id, self.strategy_id, self.symbol,
                       self.side, self.entry_timestamp_ms)
        _timestamp(self.exit_timestamp_ms)
        if self.exit_timestamp_ms < self.entry_timestamp_ms or not self.exit_reason or not self.exit_profile:
            raise ValueError("invalid_close_attribution")
        _finite(self.size_usd, positive=True)
        for value in (self.gross_pnl, self.funding, self.post_cost_pnl):
            _finite(value)
        for value in (self.fees, self.slippage, self.spread_cost, self.latency_cost):
            _finite(value, nonnegative=True)
        _finite(self.post_cost_pnl / self.size_usd * 100)

    @property
    def post_cost_pnl(self) -> float:
        return self.gross_pnl - self.fees - self.funding - self.slippage - self.spread_cost - self.latency_cost

    @property
    def holding_seconds(self) -> float:
        return (self.exit_timestamp_ms - self.entry_timestamp_ms) / 1000


@dataclass(frozen=True)
class AttributedReward:
    value: float
    reinforcement: str
    reward_type: str
    decision_id: str
    strategy_id: str
    symbol: str


def reward_for_decision(
    mode: str, decision: RewardDecision, outcomes: Sequence[TradeOutcome] = (), *,
    anchor_equity: float | None = None, current_equity: float | None = None,
    reference_strategy_id: str | None = None, reference_symbol: str | None = None,
) -> AttributedReward | None:
    """Return None for missing/ambiguous attribution. Reward never grants entry.

    Portfolio reference is explicitly a research control, not attributable alpha.
    Repeated outcomes with one decision ID are ambiguous, even if identical.
    The caller must deduplicate reward delivery itself; this function is pure.
    """
    if mode not in ("disabled", "portfolio_delta_reference", "attributable_trade_outcome"):
        raise ValueError("unsupported_reward_mode")
    if mode == "disabled" or decision.strategy_id not in (
        "stonkfly_plastic_v1", "stonkfly_plastic_directional_offline_v1",
    ):
        return None
    if mode == "portfolio_delta_reference":
        if reference_strategy_id != decision.strategy_id or reference_symbol != decision.symbol:
            return None
        if anchor_equity is None or current_equity is None:
            return None
        try:
            _finite(anchor_equity, positive=True)
            _finite(current_equity, nonnegative=True)
        except (ValueError, TypeError):
            return None
        value = current_equity - anchor_equity
    else:
        candidates = [o for o in outcomes if o.decision_id == decision.decision_id]
        if len(candidates) != 1:
            return None
        outcome = candidates[0]
        if any(getattr(outcome, key) != getattr(decision, key) for key in (
            "strategy_id", "symbol", "side", "entry_timestamp_ms",
        )):
            return None
        value = outcome.post_cost_pnl
    if not math.isfinite(value):
        return None
    return AttributedReward(value, "reward" if value > 0 else "aversive" if value < 0 else "none",
                            mode, decision.decision_id, decision.strategy_id, decision.symbol)


def mirror_returns(prices: Sequence[float]) -> tuple[float, ...]:
    """Invert log returns, keeping the initial price and strictly positive prices.

    Reciprocal trajectory avoids negative prices produced by arithmetic mirroring.
    Out-of-range floating point results fail rather than silently clipping.
    """
    if not prices:
        return ()
    for value in prices:
        _finite(value, positive=True)
    result = tuple(prices[0] * (prices[0] / value) for value in prices)
    for value in result:
        _finite(value, positive=True)
    return result


def matched_frequency_labels(labels: Sequence[str], *, seed: int) -> tuple[str, ...]:
    if any(label not in LABELS for label in labels):
        raise ValueError("invalid_prediction_label")
    result = list(labels)
    random.Random(seed).shuffle(result)
    return tuple(result)


def shuffled_rewards(rewards: Sequence[float | None], *, seed: int) -> tuple[float | None, ...]:
    """Offline negative control only; preserves the entire reward multiset."""
    for value in rewards:
        if value is not None:
            _finite(value)
    result = list(rewards)
    random.Random(seed).shuffle(result)
    return tuple(result)


@dataclass(frozen=True)
class OfflineDirectionalCandidate:
    strategy_id: str
    learning_source: str
    side: str
    shadow_only: bool = True
    readiness_eligible: bool = False
    execution_allowed: bool = False


def offline_directional_candidate(label: str, strategy_id: str, *, enabled: bool = False
                                  ) -> OfflineDirectionalCandidate | None:
    if label not in LABELS or strategy_id not in VARIANTS:
        raise ValueError("invalid_offline_signal")
    if not enabled or label == "HOLD":
        return None
    identity = strategy_id.removesuffix("_v1") + "_directional_offline_v1"
    return OfflineDirectionalCandidate(identity, identity, "LONG" if label == "BUY" else "SHORT")


def normalize_observation_for_offline(
    observation: ShadowPath, prediction_label: str, strategy_id: str, *,
    source: str, enabled: bool = False,
) -> tuple[OfflineDirectionalCandidate, ShadowPath] | None:
    """Explicitly reinterpret a neutral OBSERVE price path for offline research.

    Source must come from the same database row/join as the observation, not an
    inferred legacy default. No directional outcomes are generated by default.
    """
    if source != strategy_id or observation.side != "OBSERVE":
        raise ValueError("neutral_source_isolated_observation_required")
    candidate = offline_directional_candidate(prediction_label, strategy_id, enabled=enabled)
    if candidate is None:
        return None
    from scripts.e1_e4_counterfactual import Observation

    crossings = {}
    for (direction, level), timestamp in observation.first_cross.items():
        if direction not in ("fav", "adv"):
            raise ValueError("invalid_crossing_direction")
        _timestamp(level)
        _timestamp(timestamp)
        if candidate.side == "SHORT":
            direction = "adv" if direction == "fav" else "fav"
        crossings[(direction, level)] = timestamp
    _finite(observation.final_close_bps)
    normalized = Observation(observation.oid, observation.symbol, candidate.side, observation.regime,
                             observation.signal_ts_ms, crossings,
                             observation.final_close_bps * (-1 if candidate.side == "SHORT" else 1),
                             observation.data_quality, horizon_ms=getattr(observation, "horizon_ms", None))
    return candidate, normalized


@dataclass(frozen=True)
class ChronologicalSplit:
    train: tuple[TradeOutcome, ...]
    validation: tuple[TradeOutcome, ...]
    test: tuple[TradeOutcome, ...]
    purged: tuple[TradeOutcome, ...]


def chronological_split(outcomes: Sequence[TradeOutcome], *, train_until_ms: int,
                        validation_until_ms: int, test_until_ms: int, embargo_ms: int = 0
                        ) -> ChronologicalSplit:
    """Use predeclared cutoffs; purge labels that mature in another partition.

    Equal entry timestamps stay in one partition. No random shuffle or fitting.
    A label closing exactly on the next partition boundary is purged too.
    """
    for value in (train_until_ms, validation_until_ms, test_until_ms):
        _timestamp(value)
    if not train_until_ms < validation_until_ms < test_until_ms:
        raise ValueError("unordered_split_boundaries")
    if isinstance(embargo_ms, bool) or not isinstance(embargo_ms, int) or embargo_ms < 0:
        raise ValueError("invalid_embargo")
    partitions: list[list[TradeOutcome]] = [[], [], [], []]
    for outcome in sorted(outcomes, key=lambda o: (o.entry_timestamp_ms, o.decision_id)):
        entry, end = outcome.entry_timestamp_ms, outcome.exit_timestamp_ms
        index = 3
        if entry < train_until_ms and end < train_until_ms:
            index = 0
        elif train_until_ms + embargo_ms <= entry < validation_until_ms and end < validation_until_ms:
            index = 1
        elif validation_until_ms + embargo_ms <= entry < test_until_ms and end < test_until_ms:
            index = 2
        partitions[index].append(outcome)
    return ChronologicalSplit(*(tuple(partition) for partition in partitions))


def _cost_amounts(cost: CostBreakdown, size_usd: float) -> dict[str, float]:
    scale = size_usd / 10_000
    return {
        "fees": (cost.entry_fee_bps + cost.expected_exit_fee_bps) * scale,
        "funding": cost.expected_funding_bps * scale,
        "slippage": (cost.expected_entry_slippage_bps + cost.expected_exit_slippage_bps) * scale,
        "spread_cost": (cost.entry_spread_cost_bps + cost.expected_exit_spread_cost_bps) * scale,
        "latency_cost": cost.latency_adverse_move_bps * scale,
    }


def evaluate_shadow_observation(observation: ShadowPath, *, decision_id: str, strategy_id: str,
                                tp_bps: int, sl_bps: int, horizon_ms: int,
                                exit_profile: str, cost: CostBreakdown, size_usd: float,
                                input_sha256: str = "") -> TradeOutcome:
    """Evaluate one already-directional recorder path with a declared profile.

    Supports existing first-crossing TP/SL/timeout profiles, not dynamic trailing
    or partial exits. Callers must not label those profiles as supported here.
    Stonkfly SELL labels are not accepted: caller must explicitly create the
    separate offline directional experiment and a side-normalized shadow path.
    """
    from scripts.e1_e4_counterfactual import simulate

    if strategy_id not in DIRECTIONAL_VARIANTS:
        raise ValueError("explicit_offline_directional_identity_required")
    if observation.data_quality != "ok" or observation.side not in ("LONG", "SHORT"):
        raise ValueError("complete_directional_shadow_path_required")
    _finite(size_usd, positive=True)
    for value in (tp_bps, sl_bps, horizon_ms):
        _timestamp(value)
    recorded_horizon = getattr(observation, "horizon_ms", None)
    if (isinstance(recorded_horizon, bool) or not isinstance(recorded_horizon, int)
            or recorded_horizon != horizon_ms):
        raise ValueError("recorded_observation_horizon_mismatch")
    _finite(observation.final_close_bps)
    entry = observation.signal_ts_ms
    _timestamp(entry)
    end = entry + horizon_ms
    fav = observation.first_cross.get(("fav", tp_bps))
    adv = observation.first_cross.get(("adv", sl_bps))
    for crossing in (fav, adv):
        if crossing is not None:
            _timestamp(crossing)
            if not entry <= crossing < end:
                raise ValueError("crossing_outside_observation")
    if fav is not None and fav == adv:
        raise ValueError("ambiguous_simultaneous_barriers")
    if fav is not None and (adv is None or fav < adv):
        end, reason = fav, "TP"
    elif adv is not None:
        end, reason = adv, "SL"
    else:
        reason = "TIMEOUT"
    # Reuse the established first-crossing math, with explicitly supplied costs.
    net_bps = simulate(observation, tp_bps, sl_bps, cost.all_in_cost_bps)
    gross = (net_bps + cost.all_in_cost_bps) * size_usd / 10_000
    return TradeOutcome(decision_id, strategy_id, observation.symbol, observation.side,
                        entry, end, reason, exit_profile, gross, size_usd=size_usd,
                        regime=observation.regime, observation_id=observation.oid,
                        input_sha256=input_sha256, cost_signature=canonical_hash(asdict(cost)),
                        **_cost_amounts(cost, size_usd))


def evaluate_dynamic_exit_path(inputs, *, decision_id: str, strategy_id: str, symbol: str,
                               cost: CostBreakdown, size_usd: float,
                               input_sha256: str = "") -> TradeOutcome | None:
    """Replay explicit timestamped contexts through the existing dynamic exit engine.

    Callers must provide contemporaneous market/regime/flow features, never future
    extrema. This does not invent missing context from a first-crossing ladder.
    No completed exit means no outcome, rather than a fabricated zero-PnL close.
    Fill uses the current tick price, matching PAPER's dynamic close path. Costs
    remain the supplied research CostBreakdown, without PAPER percentage rounding.
    """
    from dataclasses import replace
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput, evaluate_exit

    if strategy_id not in DIRECTIONAL_VARIANTS:
        raise ValueError("explicit_offline_directional_identity_required")
    _finite(size_usd, positive=True)
    initial = None
    last_ms = 0
    stop = None
    mfe = 0.0
    for context in inputs:
        if not isinstance(context, ExitEvaluationInput) or context.now_ms <= last_ms:
            raise ValueError("chronological_exit_context_required")
        _finite(context.entry_price, positive=True)
        _finite(context.current_price, positive=True)
        if initial is None:
            initial = context
            stop = context.initial_stop_price
        if any(getattr(context, k) != getattr(initial, k) for k in
               ("side", "entry_price", "entry_time_ms", "initial_stop_price", "max_hold_seconds")):
            raise ValueError("inconsistent_exit_context")
        last_ms = context.now_ms
        direction = 1 if context.is_long else -1
        mfe = max(mfe, direction * (context.current_price / context.entry_price - 1) * 10000)
        # Derive MFE only from this prefix. Never trust a full-window MFE label.
        evaluated = replace(context, current_stop_price=stop, mfe_bps=mfe)
        result = evaluate_exit(evaluated)
        if result is None:
            continue
        if result.new_stop_price is not None:
            stop = result.new_stop_price
            continue
        if not context.data_integrity_ok or result.trigger_price is None:
            return None
        amounts = _cost_amounts(cost, size_usd)
        # trigger_price identifies the crossed stop/target. PAPER executes at the
        # observed tick price, including any gap beyond that barrier.
        pnl = canonical_close_pnl(symbol=symbol, side="BUY" if context.is_long else "SELL",
                                  entry_price=context.entry_price, exit_price=context.current_price,
                                  size=size_usd, fee_rate=0,
                                  realized_fee=amounts["fees"], realized_slippage=amounts["slippage"])
        return TradeOutcome(decision_id, strategy_id, symbol, "LONG" if context.is_long else "SHORT",
                            context.entry_time_ms, context.now_ms, result.legacy_label, "dynamic_trend_exit_v1",
                            pnl["gross_pnl"], size_usd=size_usd, regime=initial.regime,
                            input_sha256=input_sha256, cost_signature=canonical_hash(asdict(cost)), **amounts)
    return None


def buy_and_hold_baseline(*, symbol: str, entry_timestamp_ms: int, exit_timestamp_ms: int,
                          entry_price: float, exit_price: float, size_usd: float,
                          cost: CostBreakdown) -> TradeOutcome:
    """One offline buy/hold close over the same declared evaluation window."""
    for value in (entry_price, exit_price, size_usd):
        _finite(value, positive=True)
    amounts = _cost_amounts(cost, size_usd)
    pnl = canonical_close_pnl(symbol=symbol, side="BUY", entry_price=entry_price,
                              exit_price=exit_price, size=size_usd, fee_rate=0,
                              realized_fee=amounts["fees"], realized_slippage=amounts["slippage"])
    return TradeOutcome("buy_hold", "stonkfly_buy_hold_offline_v1", symbol, "LONG",
                        entry_timestamp_ms, exit_timestamp_ms, "EVALUATION_END", "buy_and_hold",
                        pnl["gross_pnl"], size_usd=size_usd,
                        cost_signature=canonical_hash(asdict(cost)), **amounts)


def summarize_outcomes(outcomes: Sequence[TradeOutcome]) -> dict:
    """Use canonical deadband/WR/PF; never merge strategy evidence implicitly."""
    if len({o.strategy_id for o in outcomes}) > 1:
        raise ValueError("mixed_strategy_evidence")
    identities = [(o.strategy_id, o.decision_id) for o in outcomes]
    if len(set(identities)) != len(identities):
        raise ValueError("duplicate_outcome")
    net = [o.post_cost_pnl for o in outcomes]
    labels = [classify_outcome(o.post_cost_pnl / o.size_usd * 100) for o in outcomes]
    counts = Counter(labels)
    settlements: dict[int, float] = defaultdict(float)
    for outcome in outcomes:
        settlements[outcome.exit_timestamp_ms] += outcome.post_cost_pnl
    balance = peak = max_drawdown = 0.0
    for _, change in sorted(settlements.items()):
        balance += change
        peak = max(peak, balance)
        max_drawdown = max(max_drawdown, peak - balance)
    n = len(outcomes)
    result = {
        "n": n, "wins": counts["WIN"], "losses": counts["LOSS"], "flats": counts["FLAT"],
        "wr": compute_win_rate(labels), "net_pnl": math.fsum(net),
        "avg_post_cost_pnl": statistics.mean(net) if n else 0.0,
        "median_pnl": statistics.median(net) if n else 0.0,
        "pf": compute_profit_factor(net),
        "profit_factor_capped": bool(net and all(value >= 0 for value in net) and any(value > 0 for value in net)),
        "max_closed_pnl_drawdown_usd": max_drawdown,
        "timeout_fraction": sum(o.exit_reason.upper().startswith("TIMEOUT") for o in outcomes) / n if n else 0.0,
        "avg_holding_seconds": statistics.mean(o.holding_seconds for o in outcomes) if n else 0.0,
        "readiness_eligible": False, "shadow_only": True,
    }
    for name in ("gross_pnl", "fees", "funding", "slippage", "spread_cost", "latency_cost"):
        result[name] = math.fsum(getattr(o, name) for o in outcomes)
    for name in ("side", "regime", "symbol", "exit_profile"):
        buckets: dict[str, list[TradeOutcome]] = defaultdict(list)
        for outcome in outcomes:
            buckets[getattr(outcome, name)].append(outcome)
        result[name + "_breakdown"] = {
            key: {"n": len(rows), "net_pnl": math.fsum(o.post_cost_pnl for o in rows),
                  "wr": compute_win_rate([classify_outcome(o.post_cost_pnl / o.size_usd * 100) for o in rows]),
                  "pf": compute_profit_factor([o.post_cost_pnl for o in rows])}
            for key, rows in sorted(buckets.items())
        }
    for value in result.values():
        if isinstance(value, float):
            _finite(value)
    return result


@dataclass(frozen=True)
class SignalSample:
    observation_id: str
    strategy_id: str
    symbol: str
    observation_timestamp_ms: int
    input_sha256: str
    label: str
    neural: Mapping[str, float] = field(default_factory=dict)
    compute_seconds: float = 0.0
    signal_age_seconds: float = 0.0
    price_move_bps: float | None = None
    cost_signature: str = ""
    exit_profile: str = ""
    outcome: TradeOutcome | None = None

    def __post_init__(self) -> None:
        if self.label not in LABELS or not all((self.observation_id, self.strategy_id, self.symbol, self.input_sha256)):
            raise ValueError("invalid_research_sample")
        _timestamp(self.observation_timestamp_ms)
        for value in self.neural.values():
            _finite(value)
        object.__setattr__(self, "neural", MappingProxyType(dict(self.neural)))
        _finite(self.compute_seconds, nonnegative=True)
        _finite(self.signal_age_seconds, nonnegative=True)
        if self.price_move_bps is not None:
            _finite(self.price_move_bps)
        if self.outcome is not None:
            if self.label == "HOLD" or any(getattr(self.outcome, name) != getattr(self, name) for name in (
                "observation_id", "strategy_id", "symbol", "input_sha256", "cost_signature", "exit_profile",
            )) or self.outcome.entry_timestamp_ms < self.observation_timestamp_ms:
                raise ValueError("sample_outcome_mismatch")
            if self.strategy_id not in DIRECTIONAL_VARIANTS:
                raise ValueError("directional_sample_outcome_required")
            allowed_sides = ("BUY", "LONG") if self.label == "BUY" else ("SELL", "SHORT")
            if self.outcome.side not in allowed_sides:
                raise ValueError("sample_outcome_direction_mismatch")


def _ordered_samples(samples: Sequence[SignalSample]) -> list[SignalSample]:
    if len({s.strategy_id for s in samples}) > 1 or len({s.symbol for s in samples}) > 1:
        raise ValueError("mixed_signal_evidence")
    if len({s.observation_id for s in samples}) != len(samples):
        raise ValueError("duplicate_observation")
    return sorted(samples, key=lambda s: (s.observation_timestamp_ms, s.observation_id))


def signal_diagnostics(samples: Sequence[SignalSample]) -> dict:
    ordered = _ordered_samples(samples)
    labels = [sample.label for sample in ordered]
    counts = Counter(labels)
    transitions = Counter(zip(labels, labels[1:]))
    n, pairs = len(labels), max(0, len(labels) - 1)
    directional_pairs = sum(count for (a, b), count in transitions.items() if a != "HOLD" and b != "HOLD")
    differences = [s.neural["difference_hz"] for s in ordered if "difference_hz" in s.neural]
    return {
        "n": n, "frequencies": {label: counts[label] / n if n else 0.0 for label in LABELS},
        "transition_counts": {a: {b: transitions[(a, b)] for b in LABELS} for a in LABELS},
        "signal_persistence": sum(transitions[(label, label)] for label in LABELS) / pairs if pairs else 0.0,
        "direction_flip_rate": (transitions[("BUY", "SELL")] + transitions[("SELL", "BUY")]) / directional_pairs if directional_pairs else 0.0,
        "hold_rate": counts["HOLD"] / n if n else 0.0,
        "mean_difference_hz": statistics.mean(differences) if differences else None,
        "difference_hz_n": len(differences), "readiness_eligible": False,
    }


def bucketed_summary(samples: Sequence[SignalSample], *, feature: str, cuts: Sequence[float]) -> dict:
    """Caller predeclares buckets; never select thresholds on test outcomes."""
    _ordered_samples(samples)
    for value in cuts:
        _finite(value)
    if list(cuts) != sorted(set(cuts)):
        raise ValueError("bucket_edges_must_increase")
    buckets: dict[str, list[TradeOutcome]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for sample in samples:
        if feature == "abs_difference_hz":
            value = abs(sample.neural["difference_hz"]) if "difference_hz" in sample.neural else None
        elif feature in ("compute_seconds", "signal_age_seconds", "price_move_bps"):
            value = getattr(sample, feature)
        else:
            value = sample.neural.get(feature)
        index = "missing" if value is None else str(sum(value >= edge for edge in cuts))
        counts[index] += 1
        if sample.outcome is not None:
            buckets[index].append(sample.outcome)
    return {"feature": feature, "cuts": list(cuts), "buckets": {
        key: {"observations": count, **summarize_outcomes(buckets[key])}
        for key, count in sorted(counts.items())
    }}


def paired_ab_report(frozen: Sequence[SignalSample], plastic: Sequence[SignalSample]) -> dict:
    """Validate aligned frozen/plastic replay inputs before comparing outcomes.

    This validates recorded runs; it does not run a connectome or prove learning.
    Checkpoint/model/config provenance remains the caller's recorded manifest.
    """
    left, right = _ordered_samples(frozen), _ordered_samples(plastic)
    if not left or len(left) != len(right):
        raise ValueError("aligned_nonempty_ab_samples_required")
    identities = {(left[0].strategy_id, right[0].strategy_id)}
    if not identities <= {VARIANTS, DIRECTIONAL_VARIANTS}:
        raise ValueError("frozen_plastic_identity_required")
    for a, b in zip(left, right):
        for name in ("observation_id", "symbol", "observation_timestamp_ms", "input_sha256", "cost_signature", "exit_profile"):
            if not getattr(a, name) or getattr(a, name) != getattr(b, name):
                raise ValueError("ab_input_or_assumption_mismatch")
        if a.outcome and b.outcome and a.outcome.size_usd != b.outcome.size_usd:
            raise ValueError("ab_notional_mismatch")
    return {
        "observations": len(left), "readiness_eligible": False,
        "frozen": {"signals": signal_diagnostics(left), "outcomes": summarize_outcomes([s.outcome for s in left if s.outcome is not None])},
        "plastic": {"signals": signal_diagnostics(right), "outcomes": summarize_outcomes([s.outcome for s in right if s.outcome is not None])},
        "always_hold": {"signals": {"n": len(left), "hold_rate": 1.0}, "outcomes": summarize_outcomes(())},
    }
