# CryptoMaster — průběžný code + SSH audit

**Datum:** 2026-09-03 (aktualizováno)
**Stav:** `PARTIAL` — audit pokračuje; STATE-02 loader má nyní minimální
fail-closed working-tree opravu, deployment nebyl proveden.
**REAL trading:** `ABSOLUTE NO-GO`
**Deployment/restart/cleanup:** `NOT_RUN`

Nejnovější uživatelsky hlášená WR hodnota je přibližně **18 %**. Je vedena jako
`REPORTED` (bez přímého live-metric ověření v této relaci) a potvrzuje, že cíl
`WR > 50 % AND positive paper P&L` není splněn.

## 1. Rozsah a evidence

Lokální analýza probíhá read-only nad pracovním stromem. SSH audit proběhl na
`root@78.47.2.198` přes explicitně dodaný klíč a pouze read-only příkazy.
Citlivé soubory, credentials, `.env`, databázový obsah a runtime payloady nebyly
čteny.

Lokální pracovní strom je dirty; obsahuje mimo jiné změny produkčních zdrojů,
runtime SQLite/WAL/SHM artefakty a necommitované auditní soubory. Nebyl proveden
reset ani cleanup.

## 2. Potvrzené SSH nálezy

### P0/P1 — veřejná expozice dashboardu

- Host: `ubuntu-4gb-nbg1-1`, Linux 6.8.0-110-generic.
- `cryptomaster-dashboard.service`: `active`, `MainPID=659285`.
- Unit běží jako implicitní `root` (`User=` prázdné).
- Naslouchá na `0.0.0.0:5001`.
- Environment obsahuje `DASHBOARD_BIND_HOST=0.0.0.0`, `TRADING_MODE=paper_train`,
  ale neobsahuje `DASHBOARD_SECURITY_ENABLED=1`.
- `ufw` je `inactive`; iptables policy `INPUT ACCEPT`.
- Tracked unit na hostu uvádí opt-in auth/hardening, ale efektivní běžící unit je
  stále otevřená konfigurace. Lokální hardened unit se na hostu neprojevuje.

Klasifikace: `CONFIRMED`, severity `P0/P1`, remediation `NOT_FIXED`,
deployment evidence `CURRENT_OBSERVED`.

### P1 — neznámý veřejný HTTP server

Proces `python3 -m http.server 8080 --bind 0.0.0.0 --directory .` běží jako
PID 271303 z `/opt/cryptomaster`; `0.0.0.0:8080` je veřejně naslouchající.
Účel a přesný obsah directory nebyly čteny. Proces může vystavovat zdrojový
strom nebo reporty.

Klasifikace: `CONFIRMED`, severity `P1`, remediation `NOT_FIXED`.
Bez explicitního containment příkazu nebyl proces zastaven.

### P1 — kapacita a selhané služby

- `/` byl v prvním snapshotu zaplněn na 95 % a v posledním na 96 %; volno kleslo
  přibližně na 1,8 GB; swap 0.
- `/opt/cryptomaster/local_learning_storage` cca 8,4 GB.
- `/var/log` cca 19 GB.
- Z toho `/var/log/syslog` cca 19 GB; journald pouze cca 95,5 MB.
- Failed units: `apt-daily-upgrade.service`, `apt-daily.service`,
  `daily-log-fix-prompt-bot.service`, `logrotate.service`,
  `unattended-upgrades.service`.

Klasifikace: `CONFIRMED`, severity `P1`, remediation `NOT_FIXED`.
Nebyl proveden cleanup, restart ani logrotate.

### P1 — deployment drift

- Lokální HEAD: `c901d24f866def13ef83ade311dc1eaf05981acb2`.
- Host `/opt/cryptomaster` HEAD: `f3967fe8701e683347d34fe6accd511e055e1414`.
- Host repo je dirty a obsahuje řadu runtime, backup a necommitovaných souborů.
- Oba hlavní procesy (`cryptomaster.service`, dashboard) jsou aktivní, ale jejich
  source/deployment identity neodpovídá lokálnímu HEAD.

Klasifikace: `CONFIRMED`, severity `P1`, remediation `NOT_FIXED`.

## 3. Lokální P0/P1 code nálezy

- `STATE-02-A loader swallow`: `_load_paper_state()` nyní propaguje JSON/I/O,
  reconcile pending/error a migration-save failure do init boundary. Ověřeno
  cíleným production-linked testem; širší integrace zůstává `PARTIAL`.
- `STATE-02-B direct admission`: `open_paper_position()` nyní jako první
  kontroluje composite status a při jiném než `READY` vrací přesně
  `paper_state_not_ready`; ověřeno cíleným testem. Subscription/concurrency
  a všechny ostatní caller paths zůstávají neuzavřené.
- `STATE-02-C/D close acknowledgement`: čtyři dříve nekontrolované save
  call-site nyní fail-closed; při chybě se close nepotvrdí a při selhání
  odstranění se pozice obnoví v paměti. AST acknowledgement kontrakt `1 passed`;
  close persistence regresní sada `8 passed`. Concurrency/single-writer
  linearizace a ostatní writer paths zůstávají neověřené.
- `STATE-02-E subscription boundary`: před opravou RED kontrola selhala,
  protože `READY` nebyl oddělen od registrace handleru. Nyní je stav během
  registrace `SUBSCRIBING`, při chybě `FAILED` a `READY` se publikuje až po
  úspěšném `subscribe_once()`. Cílený ordering test prochází; concurrency
  barrier a partial-registration retry stále nejsou ověřeny.
- Subscription runtime fault/concurrency: selhání registrace, open během
  `SUBSCRIBING` a dva souběžné initializery byly ověřeny `3 passed`; registrační
  lock zajišťuje jediný subscription pokus v testovaném scénáři. Event-bus
  partial-registration rollback a širší caller idempotence zůstávají otevřené.
- `ROUTE-01` RDE caller handling: tři přímé call-site v
  `realtime_decision_engine.py` nyní zachycují výsledek open a logují blokaci
  místo jeho zahození. RED AST kontrakt `1 failed` → `1 passed`; routing/config
  regrese `23 passed`. Další caller paths mimo RDE zůstávají k auditu.
- `ROUTE-01` exploration caller: `trade_executor.py` nyní zachycuje výsledek
  paper open a nastavuje `_explored` pouze po `status="opened"`. RED kontrakt
  `2 failed` → `2 passed`. Kombinovaný P0 běh zůstal `14 passed, 5 failed`;
  failures odpovídají READY/segment gate chování a `.env.example` contractu,
  nikoli obnovení starého fail-open chování.
- P0.8/exploration regression po všech ROUTE úpravách: `25 passed`, 1
  deprecation warning. P0.8 pipeline a `paper_exploration.py` již výsledky
  zpracovávaly; další source změna nebyla nutná.
- Konsolidovaná paper-only regression všech STATE-02/ROUTE/P0.8 změn:
  `42 passed`, 1 deprecation warning. WR/P&L tuning nebyl proveden; live
  evidence a čistý post-fix kohort stále chybí.
- Dashboard contract: lokální `dashboard_web.py` nyní vrací explicitní
  `win_rate_basis`, `win_rate_scope` a `win_rate_denominator`, aby hodnota 25 %
  byla interpretována jako recent-100 all-source metrika. Host endpoint
  `/api/dashboard/metrics` read-only potvrdil `25.0`, window `100` a
  `net_pnl_window=-1.133127`. Host nebyl touto změnou nasazen.
- API compatibility: přidán lokální alias `/api/metrics` na stejný handler jako
  `/api/dashboard/metrics`; route je pod společným auth middleware. Statický
  dashboard contract `2 passed`. Host endpoint zůstává nezměněn do release
  deploymentu.
- Dashboard metrics enhancement: přidány oddělené canonical recent fields
  (`canonical_win_rate_pct`, window, P&L, scope) bez změny all-source headline.
  Contract test nyní `3 passed`; host deployment stále `NOT_RUN`.
- Release manifest se SHA-256 byl vytvořen jako
  `CLAUDE_RELEASE_MANIFEST_2026-09-03.md`. Host read-only: `/healthz` vrací 200,
  `/api/dashboard/metrics` validní JSON s WR 25 %, zatímco nový alias
  `/api/metrics` vrací 404, protože lokální oprava nebyla nasazena.
- Implementován read-only `tools/release_gate.py`; aktuální pracovní strom
  správně odmítá (`RELEASE_READY=NO`) kvůli dirty protected paths, chybějícímu
  immutable artifactu a nepřipojenému PAPER smoke důkazu. Deployment wrapper
  proto nemůže omylem pokračovat.
- `STATE-02-C/D`: close persistence a šest writerů nemají společnou
  acknowledgement/atomicity hranici; některé návraty `_save_paper_state()` se
  ignorují. `CONFIRMED / NOT_FIXED`.
- `BUCKET-01`: `bucket`, `training_bucket`, `explore_bucket` mají rozdílné
  fallbacky; unbucketed admission může obejít exposure cap. `CONFIRMED / NOT_FIXED`.
- `EXIT-01`: TIMEOUT, TIMEOUT_NO_PRICE a TIMEOUT_{PROFIT,FLAT,LOSS} se agregují
  nejednotně. `CONFIRMED / PARTIAL`.
- `ROUTE-01`: více direct admission callerů nekontroluje návratovou hodnotu
  `open_paper_position()`. `CONFIRMED / PARTIAL CONTROL ONLY`.
- `REAL-01`: centrální REAL guard existuje, ale fallbacky a flags nejsou zcela
  sjednocené; paper executor při live indikaci přepisuje env místo okamžitého
  ukončení. `P1 / PARTIAL`.

Lokální AST syntax kontrola sedmi klíčových modulů prošla. V této relaci byl
editován pouze fail-closed loader hunk v `src/services/paper_trade_executor.py`;
deployment/live source identity nebyly ověřeny.

## 4. Runtime indikace

Dashboard journal v posledních minutách opakovaně hlásí
`METRICS_COLLECTION_ERROR`. Nebyl čten obsah databází ani environment procesu.

Read-only lokální agregace `local_learning_storage/cache.sqlite` nalezla 472
closed rows: 204 s `bucket=NULL`, 262 `C_WEAK_EV_TRAIN`, 1 `A_STRICT_TAKE`,
4 `C_WEAK_EV`, 1 `D_NEG_EV_CONTROL`. Tento store není live host snapshot a jeho
WR/P&L nelze použít jako důkaz cíle; slouží pouze jako attribution sanity check.
V tomto snapshotu je celkem přibližně 230 WIN z 472 (WR 48,7 %) a součet
`pnl_pct` přibližně +91,8 p.b.; směs obsahuje 204 NULL bucket řádky a 42
`paper_evidence_collection` ztrátových řádků, proto není vhodná pro threshold
tuning ani pro tvrzení o splnění cíle.
Po oddělení canonical sources (`rde_take` + `training_sampler`) vychází pouze
lokálně 229 WIN z 412 (WR 55,58 %) a součet `pnl_pct` +214,37 p.b.;
`paper_evidence_collection` má 0/42 WIN. Tento výsledek je použitelný jen jako
sanity baseline, nikoli jako live nebo post-fix profitability důkaz.
Posledních 100 canonical close však vychází 48 WIN (WR 48,0 %) se součtem
`pnl_pct` +25,50 p.b.; historický subset tedy cíl WR stabilně nepotvrzuje.

## 5. Dynamická validace

- `tests/test_dashboard_auth.py`: `82 passed` v izolovaném auditním pytest
  prostředí.
- `tests/test_hotfix_paper_state_wrapper.py`: `8 passed`.
- `tests/test_audit_p0_correctness.py` + dynamic-trend suites: `62 passed` po
  opravě Windows UTF-8 test-read; šest varování bez failure.
- `tests/test_learning_hook_evidence_collection.py` +
  `tests/test_observe_gate_choke.py`: `11 passed`.
- `tests/test_bot2_main_persists_paper_closes.py` +
  `tests/test_market_stream_persists_paper_closes.py`: `8 passed`.
- P0 integration: původní kombinovaný běh `14 passed, 5 failed`; po vrácení
  dočasné fixture úpravy byl cílený běh `tests/test_p0_3_paper_integration.py`
  zopakován a skončil `3 passed, 5 failed`. Selhání ukazují blokaci otevření
  pozice segmentovým gatem při chybějící tabulce `closed_trades` (4 testy) a
  samostatný nesoulad očekávání `.env.example` (`TRADING_MODE=paper_live`).
  Produkční gate nebyl kvůli těmto výsledkům uvolněn ani obejit.
- STATE-02 harness `self-test`: controller self-tests prošly, ale obsahují
  opravený fail-closed test `empty_list_fails_closed`; to stále není
  production acceptance důkaz.
- STATE-02 `run-all`: fail-closed na Windows `PermissionError` při temp ACL.
  Po přesměrování na workspace temp je agregace fail-closed kvůli PTE manifest
  failure; harness acceptance je stále `PARTIAL/NOT_RUN`, nikoli PASS.
- STATE-02 loader RED/GREEN: před opravou `1 failed` (malformed JSON nebyl
  propagován), po opravě loader/init/direct-open `3 passed`; hotfix wrapper
  regresní sada `8 passed` a audit P0 correctness `16 passed`.
- Save-ack RED: před opravou AST kontrakt `1 failed` se čtyřmi bare call-site;
  po opravě `1 passed`; close persistence `8 passed`.
- Subscription RED/green: `1 failed` před opravou, po opravě kombinovaná
  STATE-02 sada `5 passed`.

## 6. Bezpečné doporučení

1. Okamžitě rozhodnout o containmentu veřejného portu 8080; nekillovat proces bez
   schválené rollback procedury.
2. Nasadit dashboard auth/bind/hardening jako samostatný schválený deployment;
   neprovádět blind restart.
3. Připravit retenční plán pro `/var/log` a `local_learning_storage`; mazání či
   migrace vyžaduje explicitní autorizaci a zálohu.
4. Reconcile host dirty tree proti kanonickému release artefaktu.
5. Opravit loader, close acknowledgement, bucket attribution a timeout taxonomy
   až po production-linked RED testech.
6. Teprve poté pokračovat paper-only validačním oknem; cíl WR/P&L se nesmí
   vyhodnocovat z blended exploratory směsi bez oddělených denominatorů.

## 7. Aktuální dashboard/API ověření

Po doplnění canonical metrik proběhly cílené kontraktní testy:

- `tests/test_dashboard_metrics_contract.py`: 3 passed.
- STATE/ROUTE/dashboard contract subset: 14 passed.
- AST syntax kontrola čtyř dotčených Python souborů: PASS.
- `git diff --check` pro dotčené cesty: PASS.

Lokální dashboard API poskytuje alias `/api/metrics` a oddělené
`canonical_*` hodnoty s explicitním základem, rozsahem a denominatorem.
Headline all-source recent metrika zůstává nezměněna. Host endpoint stále
hlásí WR 25 % / window 100 / net P&L -1.133127; jde o validní snapshot,
nikoli o důkaz cíle WR >50.

Release gate je `ready=false`: `protected_paths_dirty`,
`immutable_artifact_not_created`, `paper_smoke_evidence_not_attached`.
Deploy ani restart nebyly provedeny.

## 8. Counters

```text
real orders initiated by this session = 0
external production writes initiated by this session = 0
deployment/restart/kill actions = 0
SSH read-only commands = 30+
local source edits = 1 logical STATE-02 unit (loader + direct-open guard); test-only audit edits:
UTF-8 read assertion, fail-closed harness aggregation a production-linked
STATE-02 regression test.
runtime/data/SQLite/WAL/SHM writes = 0
live identity = NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

Audit pokračuje. Tento dokument není potvrzení production safety ani GO pro
REAL trading.
