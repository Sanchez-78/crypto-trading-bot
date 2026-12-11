## PRICINA

Kontext neslo **5 ze 453 uzavřených BTC obchodů (1,1 %)**. Za sedm dní vzniklo 465 párů, průměrně jeden za 21,7 minuty. U 414 byl frozen signál při vzniku čerstvý. Desetisekundová lhůta běží **od pozorování** a inference ji zčásti spotřebuje. V uvedeném příkladu po 6,8 s zbývá nejvýše 3,2 s na dostupnost celého páru, rozhodnutí kandidáta a kontrolu před otevřením. Desetisekundová okna 414 pozorování dohromady pokryjí nejvýše 0,68 % týdne. Probuzení soustředí část rozhodnutí právě do těchto oken. [Vznik `stale`](C:/Projects/CryptoMaster_srv/src/services/stonkfly/signals.py:33) · [Kontrola kandidáta](C:/Projects/CryptoMaster_srv/src/services/paper_neural_context.py:246) · [Kontrola před otevřením](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:342)

Plánovač už vedle pravidelného 60s cyklu spouští BTC tick po potvrzení obou členů páru. Kandidát stále musí vzniknout a projít rozpočtem. Doložených 203 `symbol_cooldown` potvrzuje působení 180s omezení, podíl připadající na BTC ze souhrnu neurčíme. Z 51 zastaralých frozen signálů překročilo 50 čas a jeden pohyb ceny. `stale=True` stačí k `ValueError`, avšak denních 28 odmítnutí může zahrnovat oba členy páru i jiné validační důvody. [Start](C:/Projects/CryptoMaster_srv/bot2/main.py:1718) · [Probuzení](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:384) · [Validace páru](C:/Projects/CryptoMaster_srv/src/services/paper_neural_context.py:145)

## OPRAVA

Volím **výzkumný tag s oknem 1 800 s od pozorování**. Třicet minut přesahuje průměrný rozestup párů. Skutečné pokrytí závisí na jejich rozložení. Tag vznikne až po přijetí kandidáta, pokud byl kompletní validovaný pár dostupný už při jeho rozhodnutí. Obsahuje obě ID pro offline spojení a časy pro audit. Nový neúplný či odmítnutý pár dosavadní kontext vyřadí podle stávajících pravidel adaptéru. Cenový pohyb po inferenci je pro tento tag přípustný. Stávající rozhodovací kontext má dál vlastní cenovou i časovou kontrolu.

Aktivace sběru je `PAPER_STONKFLY_RESEARCH_TAG=1`, při měření ponechat `CONTROL=1`. Změna mezí poskytovatele není potřeba. Vstupují do podpisu konfigurace a jejich úprava by vyžadovala řešit kompatibilitu checkpointu. [Podpis](C:/Projects/CryptoMaster_srv/src/services/stonkfly/config.py:127)

## KOD

Stávající tělo `on_prediction` ponechat pod názvem `_accept_prediction` a tělo `_map_to_legacy_signal` pod `_map_entry_fields`. Pod původní názvy vložit následující celé funkce.

```python
### FUNC: src/services/paper_neural_context.py::on_prediction
def on_prediction(signal) -> None:
    global _research_receipt
    _accept_prediction(signal)
    if getattr(signal, "strategy_id", None) != PLASTIC:
        return
    with _lock:
        if (_latest is not None
                and _latest["neural_pair_id"] == signal.signal_id
                and (_research_receipt is None or _research_receipt[0] is not _latest)):
            # Use the first full millisecond strictly after local acceptance.
            _research_receipt = (_latest, int(time.time() * 1000) + 1)
```

```python
### FUNC: src/services/paper_neural_context.py::NEW
_research_receipt = None


def research_tag(signal) -> str | None:
    if (signal.symbol != "BTCUSDT" or not enabled()
            or os.environ.get("PAPER_STONKFLY_RESEARCH_TAG") != "1"):
        return None
    with _lock:
        if _research_receipt is None or _research_receipt[0] is not _latest:
            return None
        meta, available = _research_receipt
    decision = signal.generated_processing_time_ms
    observed = meta["neural_observation_ms"]
    if (type(decision) is not int
            or not meta["neural_decision_ms"] <= available <= decision <= int(time.time() * 1000)
            or not 0 <= decision - observed <= 1_800_000
            or not health_valid()):
        return None
    return (f"stonkfly_research_v1:{meta['neural_decision_id']}:{meta['neural_pair_id']}:"
            f"{observed}:{available}:{decision}")
```

```python
### FUNC: src/services/p0_8_plus_live_pipeline.py::_map_to_legacy_signal
def _map_to_legacy_signal(candidate: CandidateEvaluation, booked_price: float) -> Tuple[dict, dict]:
    signal, extra = _map_entry_fields(candidate, booked_price)
    if candidate.symbol == "BTCUSDT":
        try:
            from src.services.paper_neural_context import research_tag
            tag = research_tag(candidate.signal)
            if tag:
                extra.setdefault("tags", []).append(tag)
        except Exception as exc:
            log.warning("[STONKFLY_RESEARCH_TAG] failed type=%s", type(exc).__name__)
    return signal, extra
```

```python
### FILE: tests/test_stonkfly_research_tag.py
from dataclasses import replace
from types import SimpleNamespace

import pytest

from src.services import paper_neural_context as neural
from tests.test_paper_neural_context import NOW, candidate, pair_signals, provider


@pytest.mark.parametrize("age,expected", [
    (1000, False), (1001, True), (1_800_000, True), (1_800_001, False),
])
def test_committed_pair_window(provider, monkeypatch, age, expected):
    monkeypatch.setattr(neural, "_research_receipt", None)
    frozen, plastic = pair_signals(provider, observed=NOW - 1000)
    neural.on_prediction(frozen)
    neural.on_prediction(plastic)
    decision = NOW - 1000 + age
    monkeypatch.setattr(neural, "time", SimpleNamespace(time=lambda: decision / 1000))
    signal = replace(candidate(), generated_processing_time_ms=decision)
    monkeypatch.delenv("PAPER_STONKFLY_RESEARCH_TAG", raising=False)
    assert neural.research_tag(signal) is None
    monkeypatch.setenv("PAPER_STONKFLY_RESEARCH_TAG", "1")
    tag = neural.research_tag(signal)
    assert bool(tag) == expected
    if expected:
        assert tag.split(":")[1:3] == [frozen.signal_id, plastic.signal_id]
    assert neural.research_tag(replace(signal, symbol="ETHUSDT")) is None
```

## OVERENI

Za prvních 24 h vykázat **počet s výzkumným tagem / všechny uzavřené P0.8+ BTC obchody otevřené po aktivaci**, vedle toho původní `neural_version` a počet unikátních párů. Pracovní cíl je ≥50 % s výzkumným tagem. Ověřit obě ID v `shadow_strategy_predictions`, pořadí časů, nulový počet tagů mimo BTC, průběžné `tick complete`, PAPER, `CONTROL=1` a žádné nové chyby. Bez/frozen/plastic porovnat na totožných obchodech, stáří 0–10 a 10–30 minut vykázat zvlášť. Návrh prošel čtením kódu. Testy a nasazení `NOT_RUN`.