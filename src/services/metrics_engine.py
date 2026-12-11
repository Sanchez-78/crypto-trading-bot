import numpy as np

from src.core.trade_metrics_contract import (
    compute_profit_factor, compute_win_rate, extract_trade_profit,
    classify_trade_outcome,
)

class MetricsEngine:

    _trade_profit = staticmethod(extract_trade_profit)

    def compute(self, trades):
        if not trades:
            return {}

        profits = [self._trade_profit(t) for t in trades]
        outcomes = [self._classify_outcome(t, p) for t, p in zip(trades, profits)]

        # -------------------------
        # Performance
        # -------------------------
        winrate = compute_win_rate(outcomes)
        avg_profit = np.mean(profits)
        profit_factor = compute_profit_factor(profits)
        # Flat trades contribute zero, not the mean loss. The sample mean
        # already weights wins, losses and flats by their actual counts.
        expectancy = avg_profit

        # -------------------------
        # Risk
        # -------------------------
        equity = np.concatenate(([0.0], np.cumsum(profits)))
        peak = np.maximum.accumulate(equity)
        drawdown = equity - peak
        max_dd = np.min(drawdown)

        # -------------------------
        # Learning trend
        # -------------------------
        mid = len(profits)//2
        improvement = np.mean(profits[mid:]) - np.mean(profits[:mid]) if mid else 0.0
        if improvement > 0.001:
            trend = "IMPROVING"
        elif improvement < -0.001:
            trend = "WORSENING"
        else:
            trend = "STABLE"

        # -------------------------
        # Strategy & Regime
        # -------------------------
        strategy_perf = {}
        for t in trades:
            s = t.get("strategy","UNKNOWN")
            strategy_perf.setdefault(s, []).append(t)
        strategy_stats = {s: {"winrate":compute_win_rate([self._classify_outcome(t, self._trade_profit(t)) for t in v]),
                              "avg_profit":np.mean([self._trade_profit(t) for t in v]),
                              "trades":len(v)} for s,v in strategy_perf.items()}

        regime_perf = {}
        for t in trades:
            r = t.get("regime","UNKNOWN")
            regime_perf.setdefault(r, []).append(t)
        regime_stats = {r: {"winrate":compute_win_rate([self._classify_outcome(t, self._trade_profit(t)) for t in v]),
                            "avg_profit":np.mean([self._trade_profit(t) for t in v]),
                            "trades":len(v)} for r,v in regime_perf.items()}

        # -------------------------
        # Confidence calibration
        # -------------------------
        conf_bins = {"low":[],"mid":[],"high":[]}
        for t in trades:
            c = t.get("confidence_used",0)
            p = self._trade_profit(t)
            if c<0.4: conf_bins["low"].append(p)
            elif c<0.7: conf_bins["mid"].append(p)
            else: conf_bins["high"].append(p)
        conf_stats = {k: np.mean(v) if v else 0 for k,v in conf_bins.items()}

        return {
            "performance": {
                "winrate": winrate,
                "avg_profit": avg_profit,
                "profit_factor": profit_factor,
                "expectancy": expectancy,
                "trades": len(trades)
            },
            "risk": {
                "max_drawdown": max_dd,
                "max_loss_streak": self.max_loss_streak(profits)
            },
            "learning": {
                "improvement": improvement,
                "trend": trend
            },
            "strategy": strategy_stats,
            "regime": regime_stats,
            "confidence": conf_stats
        }

    def max_loss_streak(self, profits):
        max_streak = 0
        current = 0
        for p in profits:
            if p<=0:
                current +=1
                max_streak = max(max_streak,current)
            else:
                current = 0
        return max_streak

    _classify_outcome = staticmethod(classify_trade_outcome)

    def compute_canonical_trade_stats(self, trades):
        """Single canonical source of truth for all dashboard metrics.

        Uses the shared paper outcome contract, with legacy-row compatibility.
        Returns comprehensive stats with reconciliation validation.
        """
        if not trades:
            return {
                'trades_total': 0, 'wins': 0, 'losses': 0, 'flats': 0,
                'winrate': 0.0, 'net_pnl': 0.0, 'gross_pnl': 0.0,
                'avg_profit': 0.0, 'profit_factor': 0.0, 'expectancy': 0.0,
                'best_trade': 0.0, 'worst_trade': 0.0,
                'per_symbol': {}, 'per_regime': {}, 'per_exit_type': {},
                'reconciliation': {'verified': True, 'alerts': []},
            }

        profits = []
        outcomes = []   # parallel list — same index as trades/profits

        for trade in trades:
            p = self._trade_profit(trade)
            profits.append(p)
            outcomes.append(self._classify_outcome(trade, p))

        wins   = outcomes.count("WIN")
        losses = outcomes.count("LOSS")
        flats  = outcomes.count("FLAT")

        net_pnl      = sum(profits)
        gross_pnl    = sum(p for p in profits if p > 0)
        trades_total = len(trades)
        avg_profit   = np.mean(profits) if profits else 0.0
        best_trade   = max(profits) if profits else 0.0
        worst_trade  = min(profits) if profits else 0.0

        winrate = compute_win_rate(outcomes)

        profit_factor = compute_profit_factor(profits)
        expectancy = avg_profit

        per_symbol = {}
        per_regime = {}
        per_exit_type = {}

        _okey = {"WIN": "wins", "LOSS": "losses", "FLAT": "flats"}

        for i, trade in enumerate(trades):
            p       = profits[i]
            outcome = outcomes[i]
            ok      = _okey[outcome]

            sym = trade.get("symbol", "UNKNOWN")
            if sym not in per_symbol:
                per_symbol[sym] = {"count": 0, "wins": 0, "losses": 0, "flats": 0, "net_pnl": 0.0}
            per_symbol[sym]["count"]   += 1
            per_symbol[sym]["net_pnl"] += p
            per_symbol[sym][ok]        += 1

            reg = trade.get("regime", "UNKNOWN")
            if reg not in per_regime:
                per_regime[reg] = {"count": 0, "wins": 0, "losses": 0, "flats": 0, "net_pnl": 0.0}
            per_regime[reg]["count"]   += 1
            per_regime[reg]["net_pnl"] += p
            per_regime[reg][ok]        += 1

            et = trade.get("exit_reason") or trade.get("close_reason", "UNKNOWN")
            if et not in per_exit_type:
                per_exit_type[et] = {"count": 0, "wins": 0, "losses": 0, "flats": 0,
                                     "net_pnl": 0.0, "avg_pnl": 0.0,
                                     "pct_of_total": 0.0, "pct_of_total_pnl": 0.0}
            per_exit_type[et]["count"]   += 1
            per_exit_type[et]["net_pnl"] += p
            per_exit_type[et][ok] += 1

        abs_net = abs(net_pnl) or 1.0
        for et, s in per_exit_type.items():
            c = s["count"]
            s["avg_pnl"]          = s["net_pnl"] / c if c > 0 else 0.0
            s["pct_of_total"]     = c / trades_total * 100 if trades_total > 0 else 0.0
            s["pct_of_total_pnl"] = abs(s["net_pnl"]) / abs_net * 100

        # Reconciliation
        alerts = []
        sym_sum  = sum(s["net_pnl"] for s in per_symbol.values())
        reg_sum  = sum(r["net_pnl"] for r in per_regime.values())
        sym_cnt  = sum(s["count"]   for s in per_symbol.values())
        reg_cnt  = sum(r["count"]   for r in per_regime.values())
        exit_cnt = sum(s["count"]   for s in per_exit_type.values())

        if abs(sym_sum - net_pnl) > 1e-9:
            alerts.append(f"symbol_pnl_mismatch:{sym_sum:.8f} vs {net_pnl:.8f}")
        if abs(reg_sum - net_pnl) > 1e-9:
            alerts.append(f"regime_pnl_mismatch:{reg_sum:.8f} vs {net_pnl:.8f}")
        if sym_cnt  != trades_total:
            alerts.append(f"symbol_count_mismatch:{sym_cnt} vs {trades_total}")
        if reg_cnt  != trades_total:
            alerts.append(f"regime_count_mismatch:{reg_cnt} vs {trades_total}")
        if exit_cnt != trades_total:
            alerts.append(f"exit_count_mismatch:{exit_cnt} vs {trades_total}")
        if wins + losses + flats != trades_total:
            alerts.append(f"outcome_sum_mismatch:{wins+losses+flats} vs {trades_total}")

        return {
            "trades_total": trades_total,
            "wins": wins, "losses": losses, "flats": flats,
            "winrate": winrate,
            "net_pnl": net_pnl, "gross_pnl": gross_pnl,
            "avg_profit": avg_profit,
            "best_trade": best_trade, "worst_trade": worst_trade,
            "profit_factor": profit_factor, "expectancy": expectancy,
            "per_symbol": per_symbol, "per_regime": per_regime,
            "per_exit_type": per_exit_type,
            "reconciliation": {"verified": not alerts, "alerts": alerts},
        }

    def compute_recent_window_stats(self, closed_trades, window=24):
        """Recent closed-trade WR using the same denominator as full history."""
        recent = closed_trades[-window:] if window > 0 else []
        if not recent:
            return {"known": False, "window": 0, "wr": None, "avg_ev": None}
        outcomes = [self._classify_outcome(t, self._trade_profit(t)) for t in recent]
        return {
            "known": True, "window": len(recent),
            "wr": compute_win_rate(outcomes),
            "avg_ev": sum(float(t.get("ev") or 0.0) for t in recent) / len(recent),
        }
