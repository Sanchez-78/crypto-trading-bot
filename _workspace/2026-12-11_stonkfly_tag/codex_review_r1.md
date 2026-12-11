**CHANGES_REQUIRED**

1. **Blokující vada — výjimka z `on_prediction`.** V [artifact.diff, ř. 18–26](C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/artifact.diff:18) wrapper pokračuje i po odmítnutí vstupu v `_accept_prediction`. Pokud už `_latest` existuje a přijde objekt se `strategy_id == PLASTIC` bez `signal_id`, ř. 23 vyhodí `AttributeError` z callbacku po commitu. To platí i s vypnutým tagem. Zachovejte původní volání a ošetřete výjimky v celém přidaném bloku. Regresní test má nejdřív přijmout platný pár, potom předat vadný objekt a ověřit návrat bez výjimky i zachování původního `_research_receipt`.
2. **Časování a vlákna.** Identita `_latest` se kontroluje pod zámkem. Podmínka `available <= decision` s první celou milisekundou po přijetí vylučuje označení dřívějšího rozhodnutí při běžném chodu hodin. Souběh mezi přijetím a zápisem času může tag vynechat. [artifact.diff, ř. 21–54](C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/artifact.diff:21)
3. **Pozice, učení a žurnál.** Mapování zachytí výjimku při přidávání tagu a vrátí vstupy pro otevření pozice. Podle ověření v zadání učení prefix ignoruje. Při přestavbě žurnálu použijte nový hash pipeline a ověřte společně oba hooky. [artifact.diff, ř. 73–83](C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/artifact.diff:73)

**Izolace outboxu** je samostatná oprava testu. Vložte fixture přímo do `tests/test_p0_8_plus_live_pipeline.py`. Přesměrování předpokládá volání přes `sqlite3.connect` za běhu testu. Tento detail povolené podklady nedokládají. Testy jsem nespouštěl. Účinek ověřte shodou SHA-256 skutečného outboxu před během a po něm.

```python
@pytest.fixture(autouse=True)
def isolate_trade_outbox(tmp_path, monkeypatch):
    import os
    import sqlite3
    from pathlib import Path

    connect = sqlite3.connect
    filename = "v5_trade_outbox.sqlite"

    def isolated_connect(database, *args, **kwargs):
        if Path(os.fsdecode(database)).name == filename:
            database = tmp_path / filename
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", isolated_connect)
```