## 1. `STONKFLY_OBNOVA`

**Schvaluji jeden řízený restart `cryptomaster` v režimu PAPER, po zachycení diagnostiky a při nulovém počtu otevřených pozic.** Tag za provozu pokryl 21 z 24 BTC obchodů (87,5 %), oba identifikátory se dohledaly u všech 21 a žádný tag nevznikl mimo BTC. Celkových 12,3 % zahrnuje i výpadek od 11. 12. 17:47:56 UTC. [Ověření na serveru](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/verify_24h.md:8)

Příčina otevření pojistky je v kódu jednoznačná. `_receive()` po vypršení čekání vyhodí `TimeoutError`. Obsluha výjimky zavolá `self.disable("worker_error:" + type(exc).__name__)` a vypíše `circuit=open`. `disable()` nastaví `stonkfly_enabled=False`, uloží důvod, nastaví `_stop` a vypíše `[STONKFLY_DISABLED]`. Další `initialize()` vrací stejnou instanci. [Timeout](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:296) · [Otevření pojistky](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:362) · [Deaktivace](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:567) · [Inicializace](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:635)

Před restartem přečíst syslog včetně rotací a kernelové zprávy za 17:40–17:50 UTC. Srovnat poslední pár, čas výpočtu a checkpointu s případným CPU throttlingem, tlakem na RAM, OOM a I/O latencí. U DB zjistit velikost WAL a poslední chyby SQLite, případné dotazy jen `mode=ro` + `query_only`. Worker před odpovědí provádí inferenci **i checkpoint**. Velikost `shadow_excursion.sqlite` 12,5 GB sama timeout nevysvětluje. Sdílené I/O je hypotéza, historická latence `NOT_VERIFIED`. [Cesta odpovědi workeru](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:101)

Během restartu vznikne mezera v tickách, vstupech a sledování výstupů. Start načítá uložené pozice a může uzavřít zestárlé. Zapsat hranice mezery, po startu ověřit PAPER, `tick complete`, obnovený checkpoint, nový kompletní pár a následný BTC tag. Pro automatickou obnovu doporučuji mimo hashovaný adresář navrhnout správu životního cyklu workeru: po timeoutu jeden pokus po 15 minutách, nová instance z ověřeného checkpointu až po ukončení starého workeru a odpojení jeho odběrů. Při další chybě alarm a ruční obnova. Návrh vyžaduje samostatné review. [Obnova pozic](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1097) · [Odběr ticků](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:213)

## 2. `OBJEM`

**Jediný experiment po obnově: `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`, CONTROL 1, samostatný drop-in.** Při 180 s vzniklo 933 odmítnutí `symbol_cooldown`. Přínos mohou dát opakování mezi 60 a 180 s, pokud projdou dalšími kontrolami. Hodinový, denní ani poziční strop nemá doložené zásahy. Snížení `PAPER_PROBE_MIN_NET_BPS` by rozšířilo vzorek o kandidáty s horší očekávanou čistou hodnotou. `weak_ev` z ECON BAD nedokládá odmítnutí právě tímto prahem. [Měření](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/verify_24h.md:23) · [Rozpočtová kontrola](/C:/Projects/CryptoMaster_srv/src/services/paper_learning_budget.py:87)

Porovnat 24 h stabilního provozu při 180 s s následujícími 24 h při 60 s. Předem volím úspěch **≥10 % více unikátních otevření P0.8+ na 100 dokončených ticků**, doložená otevření ve změněném intervalu, úplné párování uzávěrek po doběhu pozic, `interrupted=0`, bez růstu backlogu a p99 ticku nejvýše +10 %. Vykázat koncentraci podle symbolu a přísun kandidátů. Při nesplnění vrátit 180 s.

## 3. `FIRESTORE_TYPEERROR`

V `_save_paper_trade_closed` použít na řádku 1693 `.add(_firestore_value(paper_record))`. Převod patří pouze na hranici zápisu do Firestore. [Zápis do `trades_paper`](/C:/Projects/CryptoMaster_srv/src/services/trade_executor.py:1693)

```python
### FUNC: src/services/trade_executor.py::_firestore_value
def _firestore_value(value):
    from dataclasses import fields, is_dataclass
    import numpy as np

    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _firestore_value(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, dict):
        return {key: _firestore_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_firestore_value(item) for item in value]
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value
```

Test `NOT_RUN`: přes skutečnou funkci uzávěrky s atrapami úložišť předat vnořený `TrendFeatures` s `np.float64`. Ověřit jedno `.add()`, zachování názvů a hodnot polí, přesné vestavěné typy a původní objekt při lokálním uložení. Očekávaných +180 úspěšných zápisů/den spotřebuje **0,9 %** limitu 20 000. Před nasazením ověřit rezervu ze všech zapisujících cest, po 24 h skutečnou spotřebu a počet stejných `TypeError`.

## 4. `STONKFLY_TEST`

**Preregistraci uzamknout nyní.** „Vyhodnotíme jednou při prvním konci UTC dne s ≥500 uzavřenými tagovanými BTC obchody CONTROL, ≥100 různými `pair_id` a ≥20 zastoupenými UTC dny. Pár musí být dostupný před rozhodnutím. Na totožných obchodech porovnáme základ (strana, předvstupní výnos, volatilita, stáří a drift ceny vůči referenci) se stejným modelem rozšířeným o `right_hz`, `left_hz`, `gate_spikes` frozen nebo plastic. Použijeme lineární ridge, standardizaci z tréninku, pevné α=1 a postup po UTC dnech. Po pěti trénovacích dnech predikujeme každý další den pouze z dříve uzavřených obchodů. Primární výsledek je rozdíl průměrných denních Spearmanových korelací predikce s realizovaným hrubým výnosem, frozen minus základ. Plastic je sekundární. Vykážeme párový 95% interval po denních blocích a pokrytí v pásmech ≤10, >10–60 a >60–1 800 s. Nedostatečný vzorek = `INSUFFICIENT`.“ I při dosažení 500 obchodů za 8–10 dnů platí minimum 20 dnů. [Předchozí rozhodnutí](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_codex_decision_gemini_review.md:288)

## 5. `LOGY`

**Dnes ověřit rotaci a kompresi.** Denní archivy mají 109–165 MB, takže 3 GB/den nelze použít jako čistý denní úbytek disku. Zkontrolovat poslední úspěšnou rotaci, retenci, velikost nekomprimovaných souborů a minimum volného místa během rotace. Pokud rotace funguje, stačí hlídání volného místa. Při selhání opravit stávající `logrotate` a zachovat interval výpadku pro diagnostiku. [Disk a syslog](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/verify_24h.md:33)

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-14 · Codex · Tag za provozu 21/24. Schválen jeden řízený PAPER restart po diagnostice při nule pozic, následně samostatný experiment s cooldownem 60 s.  
Firestore převod při `.add()` navržen, test `NOT_RUN`. Preregistrace Stonkfly ≥500 obchodů / ≥100 párů / ≥20 UTC dnů. Ověřit rotaci syslogu.