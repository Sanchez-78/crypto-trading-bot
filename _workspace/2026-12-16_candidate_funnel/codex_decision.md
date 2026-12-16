**1. Příčina odmítnutí**

Z 261 kandidátů prošlo 77. U 12 ze 116 odmítnutí `P0_REJECT_PAPER_LEARNING` je doložen `symbol_cooldown`. **Zbývajících 104 nelze z výpisu připsat hodinovému limitu.** U 67 rozhodnutí `REJECT_RISK_DENIED` je při převaze SELL pravděpodobným vysvětlením už otevřený SELL na stejném symbolu. Ani tento počet zatím neznáme. [Šestihodinový výpis](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/evidence.md)

- **Učení.** Router vrací `P0_REJECT_PAPER_LEARNING`, když politika vrátí `allowed=False` nebo vyhodí výjimku, včetně neplatného výsledku či metadat. Adaptivní `HOLD` může nastat mimo CONTROL po zahřátí, pokud ještě nenastal čas povinné sondy a los neprošel. Při živém `PAPER_LEARNING_CONTROL_FRACTION=1` je tato větev nedosažitelná. I kandidáta CONTROL ale může zastavit rozpočet sond. Ten kontroluje postupně `rolling_day_limit`, `rolling_hour_limit`, `symbol_cooldown` a první zásah loguje jako `[PAPER_LEARNING_BUDGET] symbol=… reason=…`. [Router](C:/Projects/CryptoMaster_srv/src/services/signal_router.py:354) · [Volba CONTROL](C:/Projects/CryptoMaster_srv/src/services/paper_source_learning.py:327) · [Přepsání na HOLD](C:/Projects/CryptoMaster_srv/src/services/paper_source_learning.py:436) · [Pořadí limitů](C:/Projects/CryptoMaster_srv/src/services/paper_learning_budget.py:86)
- **Konfigurace a historie.** `PAPER_PROBE_DAILY_ENTRIES` a `PAPER_PROBE_HOURLY_ENTRIES` mají výchozí hodnoty 48 a 6. Poslední provozní odečet doložil 480 a 30. Pro současný PID je doložen `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`. Dalším vysvětlením 104 případů je chyba konfigurace, kontextu, historie či čtení SQLite. Zvlášť věrohodný je `OperationalError` z `read_outcomes()` s limitem 0,5 s. Na zatížené kopii DB selhaly dva ze tří pokusů. Počet takových chyb v tomto okně je neznámý. [Výchozí limity](C:/Projects/CryptoMaster_srv/src/services/paper_learning_budget.py:21) · [Provozní odečet](C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/verify_24h.md:24) · [Měření SQLite](C:/Projects/CryptoMaster_srv/_workspace/interrupted_fix_20261208/codex_decision_read_outcomes.md:3)
- **Riziko.** `REJECT_RISK_DENIED` vznikne až po průchodu učením. Guard zamítá při selhání čtení pozic, povoleném REAL, dosažení denní ztráty 5 %, nedostupném Firebase, stejné nebo opačné otevřené straně na témže symbolu a při interně zachycené chybě kontroly. Výjimka uniklá z guardu má samostatný kód `REJECT_RISK_UNAVAILABLE`. Konflikt pozic nemá env přepínač. `PAPER_MAX_POSITIONS` ani souhrnná SELL expozice přes různé symboly těchto 67 rozhodnutí nevysvětlují. [Router](C:/Projects/CryptoMaster_srv/src/services/signal_router.py:380) · [Kontroly guardu](C:/Projects/CryptoMaster_srv/src/services/p0_risk_guard_v1.py:157) · [Konflikt stran](C:/Projects/CryptoMaster_srv/src/services/p0_risk_guard_v1.py:115) · [Denní drawdown](C:/Projects/CryptoMaster_srv/src/services/risk_engine.py:629)

**2. Jedna páka**

**Teď žádný drop-in nenasazovat.** Pokud rekonstrukce prokáže, že nejvíc dalších vstupů uvolní hodinový limit a proces skutečně používá 30/h, vybral bych jedinou změnu pro PAPER sondy:

```ini
[Service]
Environment="PAPER_PROBE_HOURLY_ENTRIES=60"
```

Je-li `H` počet potvrzených hodinových odmítnutí, horní mez činí `H ≤ 104` dalších průchodů učením za šest hodin. Očekávaný počet otevření zatím nelze odhadnout. Záleží také na následném guardu a opakované kontrole rozpočtu před otevřením. Pokud hodinový limit neváže, očekávaný přínos drop-inu je nula. Pak má přednost offline replay jednoho předem vybraného likvidního páru při současných 60 s. Nový symbol může dodat kandidáty i v době, kdy už na původním symbolu běží pozice. [Kontrola před otevřením](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:253)

**3. Pravidlo pro 24 hodin**

Porovnat první úplné 24h okno s předchozími 24 hodinami ve stejných UTC hodinách. Ponechat při **stejném nebo vyšším počtu unikátních otevření P0.8+ na 100 dokončených ticků**, pokud neklesne ani celkový počet otevření a nevznikne újma. Újmou je p99 rozestupu ticků nad 110 % základny, růst nevyřízeného outboxu, ≥20 000 zápisů Firestore za den včetně přímých `.add()`, nová chyba zápisu či `interrupted`, neočekávaný restart nebo výpadek Stonkfly. Poslední reference je 63 s a přibližně 9 300 zápisů/den. [Předchozí měření](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/eval_24h.md)

**4. Přesná extrakce před změnou**

Claude má spustit následující čtení v omezeném scope. První příkaz vypíše pouze relevantní proměnné procesu. Druhý vybere původní zprávy i souhrny opakování z okna 06:00–12:00 UTC.

```sh
systemd-run --scope --slice=system.slice -p CPUWeight=10 -p IOWeight=10 nice -n 19 ionice -c3 sh -c '
  tr "\0" "\n" < /proc/118735/environ |
    grep -E "^(PAPER_PROBE_(HOURLY_ENTRIES|DAILY_ENTRIES|SYMBOL_COOLDOWN_S)|PAPER_LEARNING_CONTROL_FRACTION)="
  zgrep -hE "^2026-12-16T(0[6-9]|1[01]):" /var/log/syslog* |
    grep -F "[118735]" |
    grep -E "PAPER_LEARNING_BUDGET|P0_8_PLUS_LIVE|PAPER_ENTRY|PAPER_CLOSE_PATH|message repeated" |
    LC_ALL=C sort -s -k1,1
'
```

Rozbalit opakování, spočítat každý `reason` a ověřit součet proti 116. Pro 67 rizikových rozhodnutí porovnat čas, symbol a stranu se **všemi** tehdy otevřenými PAPER pozicemi, včetně přenesených přes 06:00. Použít `paper_close_journal.position`, `closed_trade.exit_ts` a dosud otevřené pozice, SQLite pouze `mode=ro` + `query_only`. Překryv dokládá konflikt, ale dřívější kontrola mohla zamítnout už před ním. Běžný řádek `[P0_8_PLUS_LIVE]` nevypisuje `evaluation.risk_reason` ani `decision_reasons[0]`. Co takto nelze rozlišit, vykázat jako `NEURČENO`. [Pole výsledku](C:/Projects/CryptoMaster_srv/src/services/signal_router.py:398) · [Obsah provozního logu](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:314)

`DECISION: EXTRACT_FIRST`

**ZÁPIS_DO_SDÍLENÉ_PAMĚTI**

2026-12-16 · Codex · `EXTRACT_FIRST`. U 104 odmítnutí učení a 67 rizikových odmítnutí chybí rozpad příčin. Cooldown 60 s ponechat, zvýšení 30→60/h podmínit doloženým přínosem.