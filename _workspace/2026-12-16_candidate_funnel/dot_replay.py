import json, sys, urllib.request, collections, os
sys.path.insert(0, r"C:/Projects/CryptoMaster_srv")
os.environ.setdefault("PAPER_LEARNING_CONTROL_FRACTION", "1.0")
from src.services import p0_8_plus_shadow_evaluator as ev, regime_classifier_v1 as rc
def kl(sym):
    u=f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1m&limit=1000"
    d=json.load(urllib.request.urlopen(u, timeout=20))
    return [{"open_time":int(c[0]),"open":float(c[1]),"high":float(c[2]),"low":float(c[3]),"close":float(c[4]),"volume":float(c[5])} for c in d][:-1]
for sym in ("DOTUSDT","ETHUSDT","ADAUSDT"):
    cs=kl(sym); cnt=collections.Counter(); reg=collections.Counter(); errs=collections.Counter()
    for end in range(260, len(cs)+1):
        w=cs[end-260:end]; r,conf=rc.classify_regime(w); reg[r]+=1
        bid,ask=ev._synthetic_best_bid_ask(w)
        for mod in ev._STRATEGY_MODULES:
            try:
                s=mod.generate_candidates(candles=w,symbol=sym,regime=r,regime_confidence=conf,best_bid=bid,best_ask=ask,signal_id_factory=ev._signal_id_factory,now_ms=w[-1]["open_time"]+60000)
                cnt[mod.__name__.split(".")[-1]]+=len(s)
                try:
                    s2=mod.generate_candidates(candles=w,symbol=sym,regime=r,regime_confidence=conf,best_bid=bid,best_ask=ask,signal_id_factory=ev._signal_id_factory,now_ms=w[-1]["open_time"]+60000,include_cost_rejected=True)
                    cnt[mod.__name__.split(".")[-1]+"+cost_rejected"]+=len(s2)
                except TypeError: pass
            except Exception as e: errs[type(e).__name__+":"+str(e)[:60]]+=1
    print(sym, "windows", len(cs)-259, "regimes", dict(reg), "candidates", dict(cnt), "errors", dict(errs))
