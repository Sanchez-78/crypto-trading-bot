APPROVE_TO_DEPLOY

1. Blokující nález z kola 1 je vyřešen. Po `_accept_prediction` je výzkumný blok chráněn `try/except Exception`. Chybějící `signal_id` vrátí přes `getattr` hodnotu `None` a zápis do `_research_receipt` se přeskočí.
2. Regresní test nejprve uloží platný pár, potom zavolá `on_prediction` s objektem `PLASTIC` bez `signal_id` a ověří identitu původního `_research_receipt`. Výjimka z callbacku by test shodila.
3. Automatická fixture `isolate_trade_outbox` přesměruje připojení k `v5_trade_outbox.sqlite` do `tmp_path`. Zadání uvádí 91 úspěšných testů v pěti souborech a shodný hash lokálního outboxu před a po běhu (`53509699`). V tomto kole jsem provedl statické review.