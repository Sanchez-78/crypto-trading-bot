# Claude — autonomní audit status (2026-09-03)

## Aktuální verdikt

- Engineering: `PARTIAL`; REAL trading: `ABSOLUTE NO-GO`.
- Production remediation: neuzavřena; deployment/restart/cleanup: `NOT_RUN`.
- Live identity a runtime content: `NOT_VERIFIED`.
- SSH audit proběhl pouze read-only proti `root@78.47.2.198`.

## Provedeno

- Read-only SSH reconciliation hostu, systemd, síťových listenerů, diskové kapacity
  a deployment driftu.
- Cílené paper/test auditní sady; po odstranění dočasné fixture úpravy byl P0.3
  integrační běh zopakován: `3 passed, 5 failed`.
- Opraven testový UTF-8 read, fail-closed agregace STATE-02 harnessu a jeden
  minimální fail-closed loader hunk v `paper_trade_executor.py`.

Aktualizace: vznikl production-linked RED test pro malformed JSON loader. RED byl
reprodukován (`1 failed`), následně byl proveden minimální fail-closed hunk v
`paper_trade_executor.py`; GREEN ověření `2 passed` a regresní wrapper `8 passed`.
Tato změna je pouze v pracovním stromu, bez commitu nebo deploymentu.

Následně byl doplněn první-in-function READY guard pro přímé otevření pozice.
Cílená STATE-02 sada nyní prochází `3 passed`; audit P0 correctness prochází
`16 passed`. Další caller paths, subscription race a close-writer atomicita
zůstávají otevřené a vyžadují samostatné RED testy.

Další krok: čtyři close/timeout/removal call-site nyní kontrolují save
acknowledgement. Při selhání se close nepotvrdí; poslední removal cesta obnoví
pozici v paměti. RED AST kontrakt přešel z `1 failed` na `1 passed`; close
regrese zůstává `8 passed`. Concurrency a subscription boundary nejsou dosud
uzavřeny.

Aktualizace: subscription boundary má nyní explicitní `SUBSCRIBING` stav;
`READY` se publikuje až po úspěšném `subscribe_once()`, chyba přechází do
`FAILED`. Ordering RED/green prošel (`1 failed` → `1 passed`), kombinovaná
STATE-02 sada nyní `5 passed`. Concurrent/partial-registration testy zůstávají.

Subscription runtime sada byla rozšířena o failure, open během `SUBSCRIBING`
a souběžné initializery: `3 passed`. Přidán lock kolem registrace handleru;
partial-registration rollback v event busu a ostatní caller paths jsou stále
otevřené.

P0.8/exploration/regression sada po ROUTE úpravách: `25 passed`, 1 warning.
P0.8 pipeline i `paper_exploration.py` měly výsledky již zpracované, takže zde
nebyla nutná další změna. Release gate je zapsán v
`CLAUDE_RELEASE_GATE_STATUS_2026-09-03.md` jako `NOT_READY_FOR_DEPLOYMENT`.

Konsolidovaná paper-only regression všech STATE-02/ROUTE/P0.8 změn: `42 passed`,
1 deprecation warning. WR/P&L tuning nebyl proveden, protože chybí čistý
post-fix kohort a ověřená live evidence.

Read-only lokální metriková baseline: 472 close, přibližně 230 WIN (WR 48,7 %)
a součet `pnl_pct` přibližně +91,8 p.b. Jde o smíšený lokální snapshot s NULL
bucket řádky, nikoli o live nebo čistý post-fix kohort; threshold tuning by byl
neopodstatněný.

Canonical-source sanity subset (`rde_take` + `training_sampler`) má lokálně
229/412 WIN (WR 55,58 %) a `pnl_pct` +214,37 p.b.; evidence-only source má 0/42.
To není live důkaz ani potvrzení cíle, ale ukazuje, že denominator musí být
striktně oddělen podle admission source.

Dashboard discrepancy reconciled: host `/api/dashboard/metrics` reports valid
recent-100 all-source WR `25.0%`, denominator `100`, and `net_pnl_window=-1.133127`.
Local dashboard contract now exposes explicit basis/scope/denominator fields;
host deployment remains pending an immutable artifact.

API kompatibilita: lokální dashboard nyní mapuje i `/api/metrics` na stejný
handler jako `/api/dashboard/metrics`, bez obcházení auth. Contract test: `2 passed`.

Recent canonical kohort (100 posledních close): 48 WIN, WR 48,0 %,
`pnl_pct` +25,50 p.b. Historické WR 55,58 % proto není stabilní důkaz cíle.

ROUTE-01: tři RDE přímé call-site nyní zpracovávají návrat `open_paper_position()`
a logují blokaci. RED AST kontrakt přešel `1 failed` → `1 passed`; routing/config
regrese `23 passed`. Zbývají caller paths v `trade_executor`, P0.8 a exploration.

Trade-executor exploration caller je nyní opraven: výsledek open se kontroluje a
`_explored` se nastavuje jen po úspěšném otevření. RED `2 failed` → `2 passed`.
Navazující P0 integrační běh: `14 passed, 5 failed`; failures zůstávají známým
READY/segment-gate a `.env.example` nesouladem.

## Blokátory

1. STATE-02 loader stále pohlcuje chyby; přímé admission a persistence kontrakty
   nejsou production-linked ověřeny.
2. Host běží s dashboardem na `0.0.0.0:5001` jako root bez efektivní auth konfigurace
   a s veřejným `http.server` na `0.0.0.0:8080`.
3. Host/local SHA drift, dirty deployment tree, disk 96 % a syslog přibližně 19 GB.
4. P0.3 testy odhalují chybějící `closed_trades` schema a nesoulad `.env.example`;
   gate nebyl obejit.

## Další bezpečný krok

Nejdříve připravit production-linked RED testy v hermetickém paper-only harnessu,
poté minimální rollbackovatelný fix STATE-02. Následně provést samostatný schválený
containment/deployment change dashboardu. Do té doby žádné restartování, mazání,
nasazení ani REAL orders.

### 2026-09-03 – aktuální ověření dashboardu a release gate

Po doplnění canonical metrik proběhly cílené kontraktní testy:

- `tests/test_dashboard_metrics_contract.py`: 3 passed.
- STATE/ROUTE/dashboard contract subset: 14 passed.
- AST syntax kontrola čtyř dotčených Python souborů: PASS.
- `git diff --check` pro dotčené cesty: PASS.

Lokální dashboard API nyní poskytuje alias `/api/metrics` a oddělené
`canonical_*` hodnoty s explicitním základem, rozsahem a denominatorem.
Headline metrika zůstává nezměněna; host stále vrací recent-all-source WR
25 % (100 obchodů), což je validní live snapshot, nikoli důkaz cíle WR >50.

Release gate zůstává `ready=false` z důvodů `protected_paths_dirty`,
`immutable_artifact_not_created` a `paper_smoke_evidence_not_attached`.
Nasazení ani restart proto nebyly provedeny.

Read-only SSH ověření: přihlášení a `hostname` proběhly (Hetzner host
`ubuntu-4gb-nbg1-1`); následné vzdálené service/HTTP příkazy v tomto běhu
vrátily `exit 1`, proto jejich aktuální stav označuji jako
`NOT_VERIFIED` a neodvozuji z něj žádnou provozní změnu.

### 2026-09-14 – pokračování

Dashboard/caller kontraktní sada: `6 passed`. Lokální snapshot zůstal
beze změny: canonical recent-100 WR `48,0 %` (48/100), P&L `+25,5001`
procentního bodu; tato hodnota není live evidence.

Release gate znovu vrátil `ready=false` (`protected_paths_dirty`,
`immutable_artifact_not_created`, `paper_smoke_evidence_not_attached`).
`git status` současně ukazuje změny runtime SQLite/outbox a mnoho dirty nebo
untracked auditních souborů. Bez prokázaného vlastníka, zálohy a čistého
immutable artefaktu se nic nemaže, neobnovuje ani nenasazuje.

## Evidence

Podrobný report: `EXTERNAL_AUDIT_CODE_SSH_REPORT_2026-09-02.md`.
