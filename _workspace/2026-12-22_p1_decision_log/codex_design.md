**DESIGN_READY**

## Diff v `p0_8_plus_live_pipeline.py`

Přidat `json` a číst `PAPER_P0_DECISION_LOG_ENABLED=1` jednou na začátku `run_live_tick`. Při zapnutí uložit pro každou iteraci `for r in results` původního kandidáta a konečný stav do seznamu ticku. Jediný `finally` uvnitř této smyčky přidá položku i při `continue`. Po všech pokusech o otevření emitovat položky v původním pořadí přes `log.info("[P0_DECISION_RECORD] %s", payload)`. Zachovat stávající řádky pro provozní analýzy i návratovou hodnotu `opened`. [Smyčka kandidátů](/C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:306)

| Místo v existující smyčce | `executor_state` a `executor_reason` |
|---|---|
| Router zamítl | `blocked`, `router_rejected` |
| Kotace je syntetická | `blocked`, `synthetic_quote` |
| Druhé načtení kotace vrátí `None` | `stale_quote`, `live_quote_unavailable` |
| Exekutor vrátil výsledek | Převzít `status` a `reason`. U `opened` převzít také `trade_id` a `entry_price`. |
| Výjimka při revalidaci, mapování nebo volání exekutoru | `exception`, název třídy výjimky a samostatné pole `executor_stage` |

Výsledek exekutoru zachytit ihned po návratu. Výjimka při následném logování tak nemůže přepsat už známý stav. Sestavení JSON i volání loggeru obalit pro každý záznam vlastním `try/except Exception`. Při chybě pokračovat další položkou bez opakovaného zápisu. [Vstupní větve](/C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:321) · [Návrat exekutoru](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:2560)

**Přesné mapování polí**

- **Identita.** `experiment_id="p0_8_plus_live"`, `decision_id=signal_id=r.signal.signal_id`, `strategy_id`, `symbol`, `side` a `regime` z kandidáta, `strategy_version` ze signálu. `model_version=learning_metadata.get("policy_version")`. Opakované `signal_id` zachovat jako Samostatné pokusy.
- **Časy.** `event_time_ms=signal.generated_event_time_ms`, `candle_time_ms=signal.market_data_event_time_ms`, `evaluated_at_ms=evaluation.evaluated_at_ms`, `data_age_ms=evaluated_at_ms-candle_time_ms`. `processing_time_ms` je čas sestavení logu. `quote_age_ms` odvodit z `received_at_s` druhé kotace a už existujícího času před revalidací. Kde tato dvojice chybí, zapsat `null`. `quote_source` převzít z kandidáta.
- **Router.** `decision=decision_code`, `first_reason` je první `decision_reasons` nebo `null`. Z původního `SignalEvaluation` převzít hrubý pohyb, celkový náklad, čistou hranu a rezervu nejistoty do požadovaných polí v bps. Pro přednákladová odmítnutí a `REJECT_COST_UNAVAILABLE` převést zástupné nuly nákladu a čisté hrany na `null`, podle explicitní sady kódů z routerového `_reject`. Rozklad router v návratové hodnotě neposkytuje.
- **Finální kontrola probe.** Do `_revalidate_paper_probe` přidat volitelný výstupní seznam, do kterého se při zapnutém logu předá už spočítaný `edge`, i když nákladová kontrola probe zamítne. Návratový typ zůstává stejný. Z něj vyplnit `final_cost` s celkem, čistou hranou, součty vstupní a výstupní fee, spreadu, slippage a položkou latence. Funding je `null`, protože tato kontrola nedostává funding data. Bez spočteného `edge` je `final_cost=null`. [Kontrakty](/C:/Projects/CryptoMaster_srv/src/services/strategy_contracts.py:105) · [Router `_reject`](/C:/Projects/CryptoMaster_srv/src/services/signal_router.py:177) · [Finální kontrola](/C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:239)

## Testy v `test_p0_8_plus_live_pipeline.py`

Rozšířit existující fixture o pevné hodiny a zachytit zprávy přes `caplog`. Smíšený tick ověří všech pět větví tabulky, jeden parsovatelný JSON na kandidáta, zachování opakovaného ID, pořadí volání exekutoru a stejný seznam otevřených pozic při vypnutém i zapnutém příznaku. Ověřit i výjimku revalidace a selhání serializace či loggeru u první položky. Druhá položka se musí stále emitovat. Pro replay dvakrát přehrát stejné kandidáty, kotace, rozhodovací hodiny a odpovědi exekutoru. Změnit pouze hodiny emise a po odstranění `processing_time_ms` porovnat JSON. Použít stabilní pořadí klíčů a `allow_nan=False`, s převodem neplatných čísel na `null`. [Existující testy ticku](/C:/Projects/CryptoMaster_srv/tests/test_p0_8_plus_live_pipeline.py:185)

## Objem a rizika

Stávající rotovaný syslog má 24hodinovou základnu **2 327 kandidátů / 1 674 ticků**. Při 0,8–1,2 kB na řádek přibude asi **1,9–2,8 MB/den**, přibližně **0,2–0,3 %** z 1 GB/den. Analýza může streamovat aktivní i rotované soubory pod stávajícím omezeným `systemd-run` a parsovat jen zvolený prefix. Firestore má nulový přírůstek. [Základna](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/deploy.md:18) · [Rotace](/C:/Projects/CryptoMaster_srv/docs/OPERATING_STATE.md:436)

Emise je až po exekuci kandidátů. Odhad režie je řádově desítky mikrosekund CPU na řádek. Koncové p99 ticku je `NEOVĚŘENO`, protože synchronní logovací stream se může zpozdit. Syslog může při přetížení nebo pádu procesu některé záznamy ztratit. Úplnost okna proto ověřit počtem proti zachovaným rozhodovacím řádkům. Jde o návrh bez provedených změn nebo testů.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-22 · Codex · `DESIGN_READY` pro P1 krok 1. Jeden JSON záznam na kandidáta do rotovaného syslogu po exekuci, odhad 1,9–2,8 MB/den.