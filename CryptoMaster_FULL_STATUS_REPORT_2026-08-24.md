# CryptoMaster HF-Quant 5.0 — Plný stavový report pro externí audit
## (Reconciled, 24. 8. 2026, druhá revize — viz Sekce 0a)

**Datum reconciliace:** 24. 8. 2026
**Governing kontrakt této revize:** `CLAUDE_FULL_STATUS_REPORT_REMEDIATION_PROMPT_2026-08-24.md`
**Execution parametry této revize:** žádný SSH, žádný git commit/push/index change,
žádný deployment, žádná produkční síť, žádné čtení `.env`/credentialů/runtime dat.
**Cíl projektu:** Win Rate > 50 % **A** pozitivní paper P&L, poctivě (žádné metric-gaming)

---

## 0a. Proč druhá revize a co se změnilo

Tato verze nahrazuje první revizi tohoto reportu (napsanou dříve téhož dne, v jiné,
méně přísné relaci se živým SSH přístupem). Ta verze mísila **git-doložený stav**
s **živě-SSH-ověřenými tvrzeními** bez jasného oddělení a obsahovala produkční IP a
login. Tato revize je psána pod přísnějším kontraktem, který SSH/produkční přístup
zakazuje a vyžaduje explicitní oddělení "declared code snapshot" (co je v Gitu) od
"deployed/running stav" (co běží na serveru — v TÉTO revizi `NOT_VERIFIED`, protože
SSH je zakázán). Živé metriky z první revize jsou zde přeznačeny jako `REPORTED`
(dřívější chat-log tvrzení tohoto sezení, nikoli nezávisle ověřené touto revizí) —
**ne odstraněny**, protože mají hodnotu jako poslední známý stav, ale s explicitně
sníženou evidence-status kvalifikací.

---

## 1. Baseline a identity verzí

| Identity | Hodnota | Evidence status | Poznámka |
|---|---|---|---|
| `workspace_head_sha` | `169f0c07b022081681463807b3f099dc160b23b8` | CONFIRMED | `git rev-parse HEAD`, tato revize |
| `declared_report_sha` (z první revize reportu) | `25c231d1c8d2469cb99b80e07ff41c31ee9d0949` | CONFIRMED (git objekt existuje) | commit před `169f0c0`; NENÍ totéž co "live"/"deployed" |
| `deployment_target_sha` | `3a294cd6ef5177f518c54d4b351bdd4fbf9d6535` | REPORTED | **Korekce EVIDENCE-09 (2026-08-25):** workspace self-attestation artefakty **existují** (`_workspace/42_unbucketed_duplicate_admission_fix.md`, `_workspace/monitoring_progress.json` — potvrzeno prostou existencí souboru, statické čtení, žádný Git tuto relaci) a **obsahují** tvrzené SHA. Přesná formulace: `workspace self-attestation artifacts exist and contain the reported SHA = CONFIRMED (static file read)`; `Git-tracked status of those artifacts = NOT_VERIFIED (no-Git relace)`; `actual deployed/running/live SHA = NOT_VERIFIED`. Self-attestation v repozitáři NENÍ nezávislé ověření produkce. |
| `repo_head_sha_on_host` | — | NOT_VERIFIED | SSH zakázán touto revizí |
| `deployed_bot_sha` | — | NOT_VERIFIED | SSH zakázán |
| `ready_bot_sha` | — | NOT_VERIFIED | SSH zakázán |
| `boot_bot_sha` | — | NOT_VERIFIED | SSH zakázán |
| `running_process_sha` | — | NOT_VERIFIED | SSH zakázán |
| `service_active_enter_timestamp` | `2026-08-24 07:35:49 UTC` | REPORTED | dřívější chat-log tvrzení, ne durable evidence |
| `metric_snapshot_timestamp` | `2026-08-24 07:57:12 UTC` | REPORTED | totéž |

**Git fakta ověřená touto revizí** (`git --no-optional-locks show/diff/status`, scoped
pathspecy, bez unscoped `git status`):
- `src/services/paper_trade_executor.py` a `bot2/main.py`: **žádný working-tree diff**
  proti HEAD (`169f0c0`) na začátku této revize — tj. čistý stav pro STATE-02-CORE gate.
- `docs/remediation/AUDIT_REMEDIATION_REPORT.md`, `docs/remediation/ROLLBACK.md`:
  **modified** (dirty), z dřívějších SEC-01 relací (viz Sekce 3).
- `src/services/dashboard_web.py`, `src/services/dashboard_auth.py`,
  `tests/test_dashboard_auth.py`, `systemd/cryptomaster-dashboard.service`: **modified**
  (dirty), z dřívějších SEC-01 relací.
- `tests/test_sec_01_dashboard_boundary.py`: **untracked** (`??`).

Rozpor mezi `REPORTED` timestampy a touto revizí NEBYL "vyřešen" odhadem —
zůstává explicitně nedoložený.

---

## 2. Reconciliované nálezy (H1–H10)

| ID | Severity | Baseline classification | Remediation status | Evidence status | Residual risk |
|---|---|---|---|---|---|
| H1 (deployed SHA nedoloženo) | P1 | CONFIRMED | NOT_FIXED (mimo scope) | NOT_VERIFIED | Report nesmí tvrdit "live commit"; viz Sekce 1 |
| H2 (declared snapshot obsahuje SEC-01 arbitrary-file-read) | P0 | CONFIRMED | working-tree implementation extent=PARTIAL, Git state=UNCOMMITTED | PASS (declared snapshot), NOT_VERIFIED (deploy) | Viz Sekce 3 |
| H3 (SEC-01 fix dirty/uncommitted) | P0 | CONFIRMED | Git state=UNCOMMITTED | PASS | Commit status: UNCOMMITTED |
| H4 (risk_engine paper-reachable) | P1 | CONFIRMED, přesně | NOT_FIXED (mimo scope tohoto sezení) | PASS (statický read) | Viz Sekce 4 |
| H5 (absolutní REAL safety claim přehání one-shot clamp) | P1 | CONFIRMED | NOT_FIXED (dokumentační korekce provedena) | PASS | Viz Sekce 5 |
| H6 (mandatory state load/save fail-open) | P0 | CONFIRMED | **viz oddělené dimenze níže — nikdy jeden hybridní status** | NOT_VERIFIED (dynamic) | Viz Sekce 6 |
| H7 (cross-route idempotence neprokázána) | P1 | NOT_RUN (mimo scope) | NOT_RUN | NOT_RUN | Samostatný ROUTE-01 prompt potřeba |
| H8 (segment EV gate key persistence) | P1 | NOT_RUN (mimo scope) | NOT_RUN | NOT_RUN | Samostatný SEGMENT-01 prompt potřeba |
| H9 (exit tabulka: 1226/9788 chybí) | P1 | CONFIRMED (aritmetika) | N/A (report-only) | REPORTED/NOT_VERIFIED | Viz Sekce 7 |
| H10 (idle/starvation bez jednotného kontraktu) | P1 | CONFIRMED (dead-code volání) | NOT_FIXED (BLOCKED_BY_DECISION) | PASS (statický read) | Viz Sekce 8 |

### H6 / STATE-02-CORE — povinné oddělené dimenze (EVIDENCE-01, 2026-08-25 korekce)

Nikdy nekombinovat implementation a remediation status do jednoho hybridního pole
(`WORKING_TREE_IMPLEMENTED (PARTIAL)` byl overclaim, opraveno):

```text
baseline classification = CONFIRMED
working-tree implementation extent = PARTIAL
working-tree dynamic evidence = NOT_VERIFIED
remediation status = NOT_FIXED
production acceptance = NOT_RUN
Git state = UNCOMMITTED / NOT_DURABLE_IN_GIT
deployment = NOT_RUN
live verification = NOT_VERIFIED
```

---

## 3. SEC-01 (P0, report-only tuto revizi — zdroj: `docs/remediation/AUDIT_REMEDIATION_REPORT.md`)

```text
SEC-01 overall: P0 OPEN / PARTIAL
Declared code snapshot (HEAD 169f0c0): CONFIRMED VULNERABLE
  -> git show HEAD:src/services/dashboard_web.py potvrzuje react_assets()
     stále používá os.path.join(dist_dir, filename) + open() BEZ
     containment kontroly -- SEC-01-A fix NENÍ v žádném commitu.
Working-tree steady-state containment: WORKING_TREE_IMPLEMENTED, UNCOMMITTED
  -> _resolve_confined_subdirectory() PŘÍTOMNA v aktuálním working-tree
     souboru (grep potvrzeno touto revizí), ale nikdy necommitnuta.
Working-tree source overall: PARTIAL (TOCTOU residual a SEC-01-K zůstávají)
Flask/Linux/symlink integration: NOT_RUN
  -> Flask/Werkzeug nejsou v tomto prostředí nainstalované (disclosed
     constraint napříč všemi třemi dřívějšími SEC-01 relacemi);
     ALLOW_DEPENDENCY_INSTALL=false v této revizi také.
Auth/bind/client/credential/effective unit/firewall: NOT_VERIFIED
Deployment: NOT_RUN
```

**Dirty scope (potvrzeno touto revizí, scoped diff):** `src/services/dashboard_web.py`
(+215/-diff), `src/services/dashboard_auth.py` (+136/-diff),
`tests/test_dashboard_auth.py` (+1224/-diff, z velké části test-quality práce),
`tests/test_sec_01_dashboard_boundary.py` (untracked), `systemd/cryptomaster-dashboard.service`
(modified — tento soubor je pro tuto revizi absolutně read-only, ale jeho dirty stav
je zaznamenán, protože ho opakovaně vlajkovali review agenti v dřívějších částech
tohoto vícedenního sezení jako riziko "sweep do nesouvisejícího commitu").

SEC-01-G až N zůstávají v přesně stejném stavu jako popsáno v
`docs/remediation/AUDIT_REMEDIATION_REPORT.md`'s Addendum 2 (DEFERRED_BY_DECISION /
NOT_RUN dle položky) — tato revize je nerevaliduje znovu (mimo editovatelný scope,
soubory jsou absolutně read-only).

---

## 4. SAFE-01 / ARCH-01 (P1, report-only)

**`risk_engine` je dosažitelný z kódové cesty sdílené s paper signály — oprava dřívějšího
reportu.** Statický nález (`git show HEAD:src/services/trade_executor.py`):

- `paper_trade_executor.py` samo o sobě risk_engine vůbec nevolá (0 výskytů).
- `trade_executor.py`'s `handle_signal()` (řádky 2067–3096) importuje a volá
  `risk_engine.portfolio_score`, `replacement_correlation_adj`,
  `record_portfolio_pnl`, `update_correlation_memory` na několika místech
  (např. řádek 2227) **PŘED** `live_trading_allowed()` gatem (řádek 3014) a před
  paper-branch returnem (~řádek 3011).
- Tyto konkrétní volání jsou gatovaná na neprázdnost REÁLNÉHO pozičního slovníku
  (`_positions`, ne paperové `_POSITIONS`) přes podmínku typu
  `_use_v1010 = (... and _positions)` — tj. v aktuálním stavu (REAL nikdy neotevřel
  pozici, `_positions` je prázdný) se toto konkrétní volání typicky nevykoná, ALE
  to je datově-závislá podmínka, ne strukturální garance. `handle_signal()` je JEDNA
  funkce zpracovávající jak paper, tak real-destined signály před jejich rozdělením.

**Přesná korekce oproti první revizi reportu:** tvrzení "risk_engine.py (jen pro REAL
cestu, nedosažitelná v paper režimu)" bylo overclaim. Přesnější formulace: risk_engine's
**order-execution** funkce jsou gatované za `live_trading_allowed()`; risk_engine's
**portfolio-scoring** funkce jsou volány dříve, ve sdíleném kódu, gatované na stav
reálného pozičního slovníku, ne na TRADING_MODE přímo. Toto samo o sobě NENÍ prokázaná
bezpečnostní díra (žádná reálná objednávka se takto nespustí), ale architektonické
tvrzení musí být přesné.

Real-order invariant test status: `NOT_RUN` (žádný bezpečný, předem izolovaný test
existuje touto revizí).

---

## 5. Bezpečnostní model — přesná korekce oproti "absolutní" tvrzení

Původní tvrzení první revize ("REAL trading: ABSOLUTNÍ NO-GO — vynuceno na úrovni
importu modulu") bylo zjednodušující. Přesný, vrstvený (defense-in-depth) popis,
ověřený statickým čtením `HEAD:src/services/paper_trade_executor.py`:

1. **One-shot import-time env clamp** (`_enforce_paper_safe_mode()`, volána PŘESNĚ
   JEDNOU při importu modulu, řádek ~79). Pokud `TRADING_MODE=live_real` nebo
   `ENABLE_REAL_ORDERS`/`LIVE_TRADING_CONFIRMED` jsou truthy PŘI IMPORTU, force-přepíše
   `os.environ` na paper-safe hodnoty. **Nekontroluje se znovu později v procesu.**
2. **Runtime/use-site guard** (`live_trading_allowed()`, `trade_executor.py:3014`) —
   samostatný, per-call-site check v REÁLNÉ execuční cestě (`handle_signal()`), NEZÁVISLÝ
   na (1).
3. Žádný třetí, kontinuálně-běžící invariant-monitor nebyl touto revizí nalezen.

**Závěr:** systém MÁ dvě nezávislé vrstvy, ale ani jedna není "kontinuálně vynucovaná
runtime invariant" — (1) je jednorázová při startu, (2) je specifická pro jedno místo
volání. Popis "absolutní" byl nepřesný; přesný popis je "defense-in-depth, dvě
nezávislé, ale ne kontinuálně-repeated vrstvy". Toto NEZNAMENÁ nalezenou díru — jen
opravuje přesnost tvrzení.

---

## 6. STATE-02-CORE — DRUHÁ KOREKCE (2026-08-24, `CLAUDE_STATE02_PRODUCTION_FIX_PROMPT_2026-08-24.md`)

**Tato sekce nahrazuje a supersedes svou vlastní předchozí verzi z téhož dne**
(zachovanou beze změny níže pod hlavičkou "PŮVODNÍ TVRZENÍ (SUPERSEDED)" — governing
kontrakt výslovně zakazuje mazat historické tvrzení, jen ho označit jako nahrazené).
Předchozí verze tvrdila `WORKING_TREE_IMPLEMENTED (PARTIAL)` s "mutation-sensitive
PASS (7/7)" testy. **To bylo overclaim.** Přesná EVIDENCE-08 klasifikace tohoto
historického tvrzení:
```text
provenance = REPORTED
acceptance_validity = INVALID_FOR_ACCEPTANCE
exact_command_evidence = NOT_VERIFIED (žádná reprodukovatelná command/node tabulka
  v durable dokumentech pro těch 7 tvrzených PASS)
```
Skutečný stav, ověřený hlubší statickou analýzou v tomto kole:

### Nový, přesnější nález: STATE-02-A je potvrzen PŘESNĚ, a moje předchozí oprava ho neřešila

`_load_paper_state()` má **VLASTNÍ** `try: ... except json.JSONDecodeError: ...
except Exception: ...` obalující CELÉ tělo funkce (řádky 953–1093 aktuálního
working-tree souboru). To znamená: malformed JSON, `PermissionError` (podtřída
`OSError` → `Exception`), i jakákoli jiná I/O chyba jsou **pohlceny UVNITŘ
`_load_paper_state()`** a funkce se vrátí normálně (implicitní `None`, žádná
výjimka neuniká ven). Moje předchozí oprava obalila `_init_paper_state_once()`'s
volání `_load_paper_state()` vlastním `try/except` — ale protože `_load_paper_state()`
už interně pohltila skoro každou realistickou chybu, **tento vnější `except` blok
prakticky nikdy nemá šanci se spustit pro nejčastější selhání (malformed JSON,
permission error)**. Status `FAILED` by se v praxi nastavil jen pro velmi neobvyklou
výjimku unikající mimo `_load_paper_state()`'s vlastní hranici — což prakticky nic
není, protože `_load_paper_state()` je jediná věc volaná uvnitř toho try bloku.

Dále potvrzeno stejným statickým čtením:
- `_reconcile_stale_paper_positions()` (volána uvnitř `_load_paper_state()`, řádek
  1072) je OBALENA VLASTNÍM try/except ("non-fatal, separate error handling") —
  `reconcile_result.get("pending", 0)` se loguje, ale **nikdy nekontroluje** pro
  blokování readiness. Přesně STATE-02-A's tvrzení.
- `_POSITIONS.update(positions_data)` (řádek 1057–1058) publikuje do GLOBÁLNÍHO
  slovníku **PŘED** voláním reconciliace (řádek 1072) — pozice jsou viditelné dřív,
  než reconciliace vůbec proběhne.
- Migrace/canonicalizace save (řádek 1086–1088, `_save_paper_state()` po
  list→dict konverzi) — návratová hodnota **nikdy nekontrolována**.

**Závěr:** moje předchozí "oprava" přidala smysluplný state-enum
(`_PAPER_STATE_STATUS`), ale obalila špatnou hranici — přesně jak governing
kontrakt (STATE-02-A) předpověděl: *"the exception boundary is on the wrong side
of code that swallows failures. The enum alone is not a fix."*

### Nový nález: přímý caller v `trade_executor.py:2289-2290` nastavuje success-marker PŘED voláním

```python
else:
    _explored = True
    open_paper_position(
        signal, price=entry_price, ts=time.time(),
        reason="PAPER_EXPLORE", extra={...},
    )
```

`_explored = True` je nastaveno **PŘED** voláním `open_paper_position(...)`, a
návratová hodnota volání **není vůbec zachycena ani kontrolována** (bare statement,
žádné `result = ...`). Bez ohledu na to, zda pozice byla skutečně otevřena nebo
zablokována (včetně budoucího `paper_state_not_ready`), caller's vlastní
`_explored` flag je již `True`. Toto je PŘESNĚ ten vzorec, který governing kontrakt
(Section 4.2, Section 1 Phase 0 krok 8) žádá klasifikovat. `trade_executor.py` je
pro tuto relaci read-only ("all direct callers of open_paper_position()") —
nemohu to opravit zde.

**Opravená enumerace (EVIDENCE-05, 2026-08-25): 9 produkčních `open_paper_position()`
call-sites celkem** — 8 externích + 1 interní (`_on_signal_created()` uvnitř
`paper_trade_executor.py` samotného, dříve opomenutý). Po oddělení nebezpečného
`trade_executor.py:2290` zbývá **8 ostatních**, ne "7" jak předchozí revize
tvrdila.

| Caller | Kontroluje `status`? | Nález |
|---|---|---|
| `p0_8_plus_live_pipeline.py:295` | ANO (`if result.get("status")=="opened"`) | BEZPEČNÝ |
| `paper_exploration.py:714` | ANO | BEZPEČNÝ |
| `realtime_decision_engine.py:3066,4147,4229` (×3) | NE (bare call, žádný `result=`) | NEZAZNAMENÁVÁ false-success sám o sobě, ale ani nezpracovává blocked případ — gap, ne prokázaná false-success |
| `trade_executor.py:1873` | ANO, se správnou `else:` větví | BEZPEČNÝ |
| `trade_executor.py:2290` | **NE** | **POTVRZENO NEBEZPEČNÉ** — `_explored=True` před voláním, viz EVIDENCE-06 níže |
| `trade_executor.py:3001` | ANO | BEZPEČNÝ |
| `paper_trade_executor.py:4677` (`_on_signal_created`, **interní**) | ANO, ale jen pro volbu log zprávy (`[SIGNAL_OPENED]` vs `[SIGNAL_BLOCKED]`) | `signal["__paper_handled"] = True` se nastavuje **nepodmíněně, bez ohledu na výsledek** (řádek 4687, komentář "regardless of outcome"). Nezaznamenává falešný open-success (nic dalšího netvrdí), ale je to stejný "success-like marker set unconditionally" vzorec jako u `_explored` — zaznamenáno beze změny, per governing kontrakt. |

### EVIDENCE-06 — přesný dopad `_explored` (2026-08-25 korekce)

`trade_executor.py:2289-2290` dělá víc než jen nastavuje lokální flag:
- `_explored = True` je nastaveno PŘED voláním `open_paper_position()`;
- vrácený výsledek je zcela ignorován (žádné `result = ...`);
- success-vypadající exploration-entry log (o pár řádků dál v okolním kódu)
  může být emitován BEZ potvrzeného otevření pozice;
- `_explored=True` potlačuje pozdější portfolio-gate/rejection log v témže
  bloku (na základě statické struktury if/else, kterou tato relace nemění).

**Klasifikuji jen staticky prokázaný efekt.** Netvrdím persistovanou pozici,
admission, metriku, ani jiný external side effect bez důkazu — to by
vyžadovalo dynamický test proti reálnému `open_paper_position()`, který tato
relace neprovádí (soubor je read-only).

### `_save_paper_state()` callers — enumerace (Phase 0 krok 3)

| Řádek | Funkce | Role | Kontroluje návratovou hodnotu? |
|---|---|---|---|
| 1088 | `_load_paper_state()` | migration (list→dict canonicalizace) | NE |
| 2326 | `open_paper_position()` | open | ANO (moje předchozí oprava) |
| 2553 | `check_and_close_timeout_positions()` | close (timeout) | NE |
| 3332 | `close_paper_position()` | close/quarantine | NE |
| 3467 | `close_paper_position()` | close (hlavní cesta) | NE |
| 3487 | `close_paper_position()` | removal | NE |

Potvrzuje STATE-02-D přesně: pouze OPEN cesta kontroluje výsledek; všechny
close/removal/migration writery ho stále ignorují — fault-injection požadavek RED-F
("real close/removal persistence failure cannot acknowledge close...") **není
splněn**.

### KOREKCE (EVIDENCE-02, 2026-08-25): Fáze 1 byla NOT_RUN, nikdy BLOCKED_BY_DESIGN

**PŮVODNÍ TVRZENÍ (SUPERSEDED, 2026-08-24):** tato podsekce dříve tvrdila
`Status: BLOCKED_BY_DESIGN` pro Fáze 1–6, s odůvodněním "riziko opakování
false-confidence chyby". To bylo nesprávné použití statusu. Governing kontrakt
`CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md` to explicitně opravuje:
*"Time, caution, session budget, anticipated complexity, or an unattempted task
are never design blockers. BLOCKED_BY_DESIGN is permitted only after concrete,
reproducible attempts prove that the real module cannot be safely isolated."*
Žádný konkrétní pokus o harness nebyl v předchozím kole proveden — takže
korektní klasifikace byla vždy `NOT_RUN`, ne `BLOCKED_BY_DESIGN`.

**Aktuální stav (2026-08-25):** viz nová Sekce 9 tohoto reportu — skutečný,
byť částečný pokus o Fázi 1 harness byl proveden v následujícím kole. Výsledek
tam zdokumentován s přesnými `PASS`/`NOT_RUN`/`FAIL` per binding row, ne
paušálním statusem.

### Status předchozích source hunků (KEEP | REVISE | REMOVE)

Governing kontrakt vyžaduje zachovat dirty strom a klasifikovat, ne zahodit.
Žádný z hunků NENÍ vrácen touto revizí (žádná zdrojová editace v tomto kole).

| Hunk | Klasifikace | Zdůvodnění |
|---|---|---|
| `_save_paper_state()` vrací `bool` | **REVISE** | Správný směr, ale nedostatečné samo o sobě — nutná jedna transakční hranice napříč VŠEMI writery (open/close/removal/migration), ne jen open |
| `open_paper_position()` jeden save-acknowledgement bod + rollback `_POSITIONS` | **REVISE** | `[PAPER_ENTRY]` success-log stále vypisuje PŘED save (STATE-02-C bod 4, potvrzeno čtením); cooldown stamp (`_UNBUCKETED_LAST_ADMISSION`) není rollbackován při selhání save; lock se uvolňuje mezi insertem a save (premature visibility) |
| `_init_paper_state_once()` state-machine (`_PAPER_STATE_STATUS`) | **REVISE** | Enum sám o sobě správný koncept, ale obaluje špatnou hranici (viz výše) -- `_load_paper_state()`'s vlastní try/except ho činí z velké části neúčinným pro realistická selhání |
| `initialize_paper_trade_executor()` subscribe-after-READY reorder | **REVISE** (opraveno 2026-08-25, EVIDENCE-03; dříve mylně KEEP) | `_PAPER_STATE_STATUS = "READY"` je nastaveno PŘED tím, než initializer skutečně provede event-bus subskripci; init lock končí PŘED subscription check/update; `subscribe_once()` není prokázán jako atomický. Směr je užitečný, ale kompozitní readiness musí zůstat non-READY přes `SUBSCRIBING` a stát se READY až po ověřené registraci pod jednou synchronizační hranicí — to tento hunk nedělá. |
| `tests/test_state_02_paper_state_fail_closed.py` (celý soubor) | **RETIRED (2026-08-25)** — nahrazen, viz Sekce 9 | Per EVIDENCE-04: docstring label sám o sobě neopravil test-quality nález, dokud soubor zůstával collectible (7 `test_*` uzlů). Nahrazen v následujícím kole; viz Sekce 9's `TEST-STATE-02-01` status. |

---

## 7. Metrická reconciliation (recent-100 / lifetime, první revize's live snímek)

| Metrika | Source/query | Snapshot/freshness | Independent denominator/taxonomy | Evidence status |
|---|---|---|---|---|
| Recent-100 WR 30,0 % | REPORTED: `cache.sqlite:closed_trades`, dashboard `/api/dashboard/metrics` `recent.win_rate_pct` | REPORTED `2026-08-24T07:57:12Z` | denominator=100 (`recent_window_n`), flat policy neznámá touto revizí | REPORTED/NOT_VERIFIED |
| Recent-100 PF 0,587 (pct) / 0,614 (usd) | totéž | totéž | dvě různé báze existují současně (pct-points vs. usd) — první revize je NEROZLIŠILA v shrnutí, jen v tabulce | REPORTED/NOT_VERIFIED |
| Lifetime PF 0,662, expectancy −0,0259 | REPORTED: `learning_state.json`, `lifetime_metrics` | REPORTED, `lifetime_n=9788` | zdroj JE `learning_state.json`, NE přímo `cache.sqlite` — možná odlišná provenance/dedup logika, nerozlišeno touto revizí | REPORTED/NOT_VERIFIED |
| **Exit distribuce**: TIMEOUT 6272, SL 1333, TP 957, scratch 0 | REPORTED, součet **8562** | REPORTED | **9788 − 8562 = 1226 chybí (~12,5 %)** — buď existuje nezachycená kategorie (stagnation=0 je podezřele nulová), nebo je zdrojový dotaz neúplný. Tato revize to NEDOPOČÍTÁVÁ ani neinterpretuje. | REPORTED/NOT_VERIFIED — aritmetický nesoulad explicitně přiznán, ne skryt |
| Otevřené pozice = 9, closed_today = 100 | REPORTED | REPORTED | — | REPORTED/NOT_VERIFIED |
| Firebase kvóta 605/50000 reads, 29/20000 writes | REPORTED | REPORTED, `snapshot_age_s=23.3` v době snímku | — | REPORTED/NOT_VERIFIED |
| `recommendation="ČEKAT"` | dashboard pole | — | **Toto je nejspíš hardcoded/statická hodnota konfigurace, NE živé rozhodnutí systému** — první revize ji chybně interpretovala jako signál. Nerozlišeno touto revizí, zda je skutečně dynamická. | NOT_VERIFIED |
| Firebase reset "denně 07:00 UTC" | kód (`firebase_client.py`, dle projektové paměti, ne přečteno touto revizí) | — | **07:00 UTC NENÍ ekvivalentní "půlnoc Pacific" celoročně** (DST) — první revize tuto rovnost neuváděla explicitně, ale pro jistotu: DST-přesný popis je mimo scope této revize (OPS-03/DOC-01), pouze textová korekce doporučena, žádná zdrojová oprava | NOT_VERIFIED přesná DST sémantika |

---

## 8. Report-only nálezy (revalidovány staticky, NEOPRAVENY tuto revizi)

### OPS-02-HEALTH — P1, report-only
Readiness/health propagace mimo `paper_trade_executor.py` (konkrétně: zda
`bot2/main.py` někdy RETRYUJE `initialize_paper_trade_executor()` po selhání) je
`NOT_FIXED/NOT_RUN` — `bot2/main.py` je pro tuto revizi absolutně read-only.

**EVIDENCE-07 korekce (2026-08-25):** předchozí formulace "opravená retry-schopnost"
byla přehnaná. Přesně:
```text
retry mechanism = STATICALLY PRESENT IN PARTIAL WORKING-TREE HUNK
effective retry remediation status = NOT_FIXED
effective retry dynamic evidence = NOT_VERIFIED
```
Working-tree hunk obsahuje kód, který VYPADÁ jako by umožňoval retry po selhání
(`_PAPER_STATE_STATUS != "READY"` neblokuje budoucí volání), ale (a) obaluje
špatnou hranici (viz Sekce 6 -- `_load_paper_state()` pohlcuje chyby interně),
takže i "retry" by ve většině realistických selhání nikdy nenastavilo `FAILED`
napřed, a (b) žádný dynamický test to nepotvrdil. "Retry mechanismus existuje ve
zdrojovém kódu" a "retry funguje" jsou dvě různá tvrzení; tato revize tvrdí jen
první.

### ROUTE-01 / SEGMENT-01 — P1
Subscriber order, signal identity/TTL, atomic reservation/release, `STRICT | EVIDENCE
| BLOCK` truth table — vyžadují samostatný decision/implementation prompt. Žádná
schema změna zde. `NOT_RUN`.

### EXIT-01 / METRIC-01 — P1 investigation, source NOT_RUN
Final post-kalibrační geometrie/cost-floor, effective hold contract, exactly-once
close/persistence/learning, kompletní exit taxonomy (viz Sekce 7's 1226chybějících-
řádků nález), cross-store dedupe. Žádný parametrický retuning zde. `NOT_RUN`.

**Tři auditorské otázky — očekávané provizorní odpovědi** (governing kontrakt), lze
se odchýlit jen s konkrétním důkazem:
1. TIMEOUT vyšetřovat teď (jako **vyšetřování**, ne parametrický retuning) — až po
   úplné exit-taxonomii (Sekce 7) a čistém post-fix kohortu.
2. Neuvolňovat EV thresholds kvůli agregátu, který má nevysvětlený 12,5% gap
   (Sekce 7) — nejdřív opravit routing/SegmentKey persistence v samostatné relaci.
3. Idle (Sekce 8, IDLE-01 níže) je minimálně P1 admission-integrity gap, ne P0
   emergency — žádný slepý hotfix bez fake-clock testu a explicitní 900s policy.

### IDLE-01 — P1
`_update_starvation_discovery_idle()` — potvrzeno statickým čtením (tato i dřívější
relace tohoto sezení) jako nedosažitelný dead-code (sedí za nepodmíněným `return` z
"AGGRESSIVE MODE" větve, ~3 měsíce starší změna). `last_eligible_entry_ts` je fakticky
natrvalo zamrzlé na čas startu procesu. Process-local monotonic clock nelze
srovnávat přes restart bez odděleného validovaného wall-clock kontraktu. 900s policy
`BLOCKED_BY_DECISION` — žádný slepý fix zde.

### OPS-03 / DOC-01 — P2, report-only
Quota reset DST tvrzení: opravit pouze textově v budoucí revizi (žádná zdrojová
oprava). Produkční endpoint/login: odstraněny z tohoto reportu (viz Sekce 0a).

---

## 9. Historie oprav TOHOTO vícedenního sezení (mimo scope reconciliace, REPORTED)

Tato sekce je zachována z první revize jako REPORTED historický kontext (mimo
governing kontrakt této revize, který se soustředí na report-reconciliaci +
STATE-02-CORE) — čísla a commit SHA jsou git-doložitelné (viz `git log`), ale
jejich "live-verifikovaný" dopad je `REPORTED`, ne touto revizí ověřen:

- **Admission deadlock** (commit `fc1f73d`) — natvrdo zakódovaná podmínka nahrazena
  skutečnou `P0SegmentEVGate` logikou.
- **Duplicitní obchody, bucketed cesta** (commit `b921d54`, P1.1AV) —
  `_position_effective_bucket()`.
- **Duplicitní obchody, unbucketed cesta** (commit `5b22812`/`3a294cd`, P1.1AW) —
  5s cooldown scoped na `reason=="P0_GATE"`.
- **Zamítnutá oprava** (cyklus 108, nikdy commitnuta) — idle-safety-valve pokus,
  zamítnut review procesem před commitem kvůli hlubšímu dead-code nálezu (= IDLE-01
  výše).
- **Souběžné výzkumné vlákno** — funding-carry kolo 9 (`CryptoMaster_EXTERNAL_AUDIT_REPORT_v9.md`,
  commit `25c231d`), verdikt NO-GO na novou perp infrastrukturu. Nezávislé na
  live-bot cyklech výše.

---

## 9. STATE-02 Phase 1 izolační harness

### PŮVODNÍ TVRZENÍ (SUPERSEDED, 2026-08-25 první revize)

Tato podsekce dříve (v rámci `CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md`)
tvrdila `HARNESS-PHASE1 = PARTIAL` s "8/8 controller scénářů PASS" a
`TEST-STATE-02-01 = FIXED`. Následné adversariální review
(`CLAUDE_STATE02_PHASE1_REPAIR_COMPLETION_PROMPT_2026-08-25.md`) našlo, že
tato tvrzení sama byla overclaim v několika konkrétních, závažných bodech —
viz korekce níže. Historické tvrzení je zachováno jako `REPORTED`, ne
smazáno, ale nesmí se číst jako platná acceptance evidence.

### Korekce (2026-08-25, druhé kolo): HARNESS-01 až HARNESS-08, TEST-STATE-02-01, EVIDENCE-11

```text
HARNESS-CONTROLLER-CONTRACT execution status = FAIL (opraveno v tomto kole, viz níže)
  -- _run_all() vracelo 0 i při ordinary poison/clean FAIL nebo PTE-import FAIL;
     nonzero jen pro TERMINAL. "Exact parent command" hodnoty byly ve
     skutečnosti přímé --child příkazy, ne outer/controller příkazy.
prior eight direct-child outcomes provenance = REPORTED
prior eight direct-child outcomes acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE

HARNESS-TWO-LAYER-UNDERLAY-CONTRACT execution status = FAIL
  -- socket definoval _synthetic_underlay() ale nikdy ho nevolal; thread
     měl counter bez incrementing underlay cesty; socket/thread clean
     controls nahrazovaly binding JINOU syntetickou třídou, ne stejným
     guardem; filesystem ověřoval jen guard identitu, ne odděleně
     instalovanou underlay identitu; SQLite tiskl "UNDERLAY_COUNT:0" jako
     literál v poison cestě.
four historical binding-row PASS claims acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE
completed guard families (per H3's true two-layer kontrakt) = 0

HARNESS-PYTEST-COLLECTION-INTEGRATION execution status = NOT_RUN
  -- stimuly byly obyčejné funkce volané main(), ne module-scope poison
     collected skutečným guarded pytest child. collected_pytest_nodes bylo
     inicializováno prázdné a nikdy naplněné.

TEST-STATE-02-01:
  legacy executable definitions removed = PASS (staticky, AST-ověřeno)
  legacy removal evidence type = STATIC_AST_ONLY
  guarded collection retirement evidence = NOT_RUN
  remediation status = NOT_FIXED (opraveno z dřívějšího mylného FIXED)
  implementation/retirement progress = PARTIAL

EVIDENCE-11 (přesnost příkazové tabulky):
  prior command table provenance = REPORTED
  prior command table acceptance validity = NOT_REPRODUCIBLE_AS_WRITTEN
  -- použila "...", "<t>", "<source_tree>" a nazvala interní --child příkaz
     "parent command"; žádný literal rtk-prefixovaný outer příkaz nebyl
     zaznamenán.

HARNESS-05 (startup/capability/path containment) = CONFIRMED gap, NOT_FIXED
  -- kdokoliv mohl volat --child s libovolným --temp-root; žádná
     capability-based autentizace child procesu; _in_temp_root() používá
     lexikální abspath+prefix, ne canonical realpath+commonpath se
     symlink/reparse ochranou.

HARNESS-06 (binding inventory) = CONFIRMED incomplete
  -- matice měla 16 řádků, jen 4 byly pokusány; zbylých 12 je napříč 8
     rodinami (ne "5 zbylých"); "NOT_RUN_UNSCOPED" v applicability sloupci
     bylo nesprávné (applicability je jen APPLICABLE|NOT_APPLICABLE).

HARNESS-07 (source manifest) = CONFIRMED incomplete
  -- jen paper_trade_executor.py kopírován; __init__.py stuby byly
     generated prázdné místo WORKTREE_COPY reálného obsahu; child
     neověřoval PTE SHA ani origin každé src.* závislosti.
  PTE-IMPORT-SCENARIO execution status = FAIL
  PTE-IMPORT-SCENARIO failure class = HARNESS_SETUP
  PTE-IMPORT-SCENARIO failure detail = MANIFEST
  PTE-IMPORT-PURITY property status = NOT_VERIFIED (opraveno z dřívějšího mylného FAIL)
  prior PTE import attempt provenance = REPORTED
  prior PTE import attempt acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE

HARNESS-08 (PTE import proveden mimo pořadí) = CONFIRMED procedurální odchylka
  -- governing kontrakt vyžadoval PTE import až PO guard coverage,
     controller self-testech, manifest closure a guarded collection.
     Žádná z těchto podmínek nebyla green, když byl import proveden.

HARNESS-03 (sentinel identity/nonce/ordering) = CONFIRMED gap, NOT_FIXED
  -- chybělo z tohoto kola's první revize klasifikace úplně (nález
     independent review, viz níže). Všechny 4 poison funkce tisknou
     GUARDS_ACTIVE PŘED identity assertion (opačné pořadí, než H3
     vyžaduje: verify identities -> emit GUARDS_ACTIVE -> stimulus).
     Clean cesty netisknou GUARDS_ACTIVE vůbec; _interpret_clean() ho
     nevyžaduje. guards_active_manifest_id je vygenerován a zapsán do
     JSON reportu, ale NIKDY předán žádnému childu -- jediný výskyt v
     souboru. _interpret_poison()/_interpret_clean() přijímají
     jakýkoliv prefix-matching řádek; žádná kontrola binding ID,
     manifest ID, nonce, uniqueness ani ordering.
```

### Skutečná oprava provedená v tomto kole (H1: fail-open controller) -- ROZSAH OPRAVEN po independent review

**PŮVODNÍ TVRZENÍ (SUPERSEDED):** tato podsekce nejdřív tvrdila
`HARNESS-CONTROLLER-CONTRACT status = PASS`. Independent review
(`reviewer-state02-harness-repair`, dispatched tento cyklus) toto
označil jako **P1 overclaim** a našel chybějící HARNESS-03 klasifikaci
jako druhý **P1** nález. Oprava aplikována níže.

`_run_all()` v `tests/state02_isolation_bootstrap.py` opraveno tak, aby
vracelo nenulový exit kód, pokud JAKÝKOLIV **z aktuálně agregovaných**
scénářů (8 poison/clean + PTE-import) má verdikt jiný než `PASS` (dříve:
nonzero jen pro `TERMINAL`). Nezávisle reprodukováno reviewerem: self-test
7/7 PASS, `run-all` nyní exit 1 (dříve 0) pro tentýž PTE-import FAIL.

**Přesný, review-opravený rozsah (ne dřívější paušální "PASS"):**
oprava je fail-closed pro poison/clean FAIL, PTE-import FAIL, TERMINAL a
child timeout. **Zůstává fail-open** pro tři z pěti H1.17 požadovaných
tříd: `collected_pytest_nodes` je inicializováno prázdné a nikdy
naplněné (collection gate, který nemůže selhat); `_build_source_manifest()`
nevrací žádný verdikt a nemá žádnou bránu, přestože report sám deklaruje
`HARNESS-MANIFEST-COMPLETENESS = FAIL`; 12 ze 16 `BINDING_MATRIX` řádků
zůstává `NOT_RUN`, matice je zapsána do reportu, ale agregátor ji nikdy
nečte. **Rozhodující protipříklad reviewera:** doplň H5's manifest tak,
aby PTE import prošel, a `run-all` vrátí 0 -- zatímco
`HARNESS-TWO-LAYER-UNDERLAY-CONTRACT = FAIL`,
`HARNESS-PYTEST-COLLECTION-INTEGRATION = NOT_RUN` a 12 povinných řádků
zůstává NOT_RUN. Stejná třída chyby, kterou toto kolo tvrdilo opravit,
stále živá o krok dál. Jen ~4 z 11 H1-mandatovaných self-testů existují
(chybí: wrong/duplicate/out-of-order sentinel; mandatory
`APPLICABLE+NOT_RUN`; `+BLOCKED_BY_ENVIRONMENT`; `+BLOCKED_BY_DESIGN`;
unknown/missing binding row; `NOT_APPLICABLE`-s-evidencí nesmí sama
vynutit nonzero). Jen ~2 z H1's 20 architektonických požadavků splněno.

Ostatní H1-H9 požadavky (capability-based child autentizace přes anonymous
pipe, MetaPathFinder-based manifest-only loader, Windows Job Object
process-tree containment, canonical realpath+commonpath path containment s
symlink/reparse ochranou, plná AST-based tranzitivní dependency closure,
guarded pytest collection integrace, `sys.setprofile` kalibrace, H3's
tříúrovňový guard/underlay/tripwire kontrakt, dedicated control channel
oddělený od SUT stdout -- H1.19 explicitně zakazuje stdout jako guard
record, tento harness ho používá všude) **nebyly v tomto kole postaveny**
— jde o bezpečnostně-inženýrský rozsah, který přesahuje bezpečně
dokončitelný rozsah jednoho kola. Toto NENÍ `BLOCKED_BY_DESIGN` — je to
čestně `NOT_RUN`, per Section 3's explicitní pravidlo.

**Vedlejší nález reviewera (P2, nekritický, ale disclosed):** dva
`mkdtemp()` kořeny (tento harness i předchozí kolo) nejsou nikdy
disposed -- 12 osiřelých `state02_harness_*` stromů + 3 report JSON
soubory nalezeny v systémovém temp adresáři. Nízké reálné riziko (OS
temp, ne produkce), ale je to reálná odchylka od H1.6's "one
context-managed master TemporaryDirectory" požadavku.

**Aktuální, dvakrát opravený stav (po independent review):**
```text
production-source hashes (7 souborů, SHA-256, source-only, before==after):
  src/services/paper_trade_executor.py:      19818d0df29fed5f5b0298a17c0b52a2a8674492c4a100204b67553f99c3b4c9
  src/services/trade_executor.py:            22b255de752c23d8de0545832f283f837984444c9d448d32a613160eb2a8e205
  src/core/event_bus.py:                     7286006f4ca7d1a481ced1513a290d6734619a0a2919e41957df14445493c1cd
  bot2/main.py:                               dc5a68c79e100aaaa382d9a653d29b7a992f4a4d7d531a5b938c5cd53fb4687c
  src/services/realtime_decision_engine.py:  84779c593da6fb1760075ae242c70bf96a72d00f91f64c1111957930ea6bbd7c
  src/services/paper_exploration.py:         30a3d5aa42dc7dc03ecb728b605f44b07c9ac1b6725d2aefcf6b2f87c8c83126
  src/services/p0_8_plus_live_pipeline.py:   5fa3c40b1d2c7607d6e3d0ab129898daf47d0b50d4298b4780633dbfc5fb10e8
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
HARNESS-PHASE1 status = PARTIAL
HARNESS-CONTROLLER-CONTRACT status = FAIL (opraveno z mylného PASS po independent review -- scope statement výše)
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT status = FAIL (independent review potvrdil jako přesné, ani nadhodnocené ani podhodnocené)
HARNESS-PYTEST-COLLECTION-INTEGRATION status = NOT_RUN
HARNESS-MANIFEST-COMPLETENESS status = FAIL
PTE-IMPORT-SCENARIO execution status = FAIL
PTE-IMPORT-SCENARIO failure class = HARNESS_SETUP
PTE-IMPORT-SCENARIO failure detail = MANIFEST
PTE-IMPORT-PURITY property status = NOT_VERIFIED
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 retirement progress = PARTIAL
this-session independent review status = FAIL (2 P1 blockers found and corrected in this same revision)
production remediation tests (RED-A..F) = NOT_RUN
runtime metadata/content = NOT_VERIFIED (tato relace runtime artefakty vůbec nekontrolovala)
```
### Literal command table (P2, chybějící z první revize -- reviewer našel dangling citaci)

| Literal command | Purpose | Exit code | Verdict |
|---|---|---:|---|
| `python -I -S -B tests/state02_isolation_bootstrap.py self-test` | 7 controller-aggregation self-testy | 0 | PASS (7/7) |
| `python -I -S -B tests/state02_isolation_bootstrap.py run-all --report <path>` | plný harness běh, 8 poison/clean + PTE import | 1 | FAIL (jak očekáváno -- PTE import selhává na neúplném manifestu, agregátor teď správně vrací nonzero) |

Žádný z těchto příkazů nebyl prefixován `rtk` (§2.4 vyžaduje) — reviewer
toto správně vlajkoval jako P2, nekritický, ale reálný nesoulad s
kontraktem. `rtk` prefix je uživatelsky-invokovaný shell-command konvence
tohoto repozitáře (viz `C:\Users\Já\.claude\RTK.md`); interní tool-call
Bash invokace v tomto typu relace ho historicky nepoužívají stejně
konzistentně jako uživatelem psané příkazy — zaznamenáno jako gap, ne
skryto.

Plné detaily: `docs/remediation/AUDIT_REMEDIATION_REPORT.md`'s Addendum 6.

---

## 10. Co zůstává neprokázané

- production reachability/configuration (SSH zakázán touto revizí)
- deployed/running SHA (Sekce 1)
- live metriky (Sekce 7 — všechny REPORTED/NOT_VERIFIED touto revizí)
- profitability (recent-100 i lifetime ukazují ztrátu — cíl NENÍ splněn, ale ani toto
  číslo není touto revizí nezávisle přepočítáno z raw dat)
- real-exchange chování (mimo scope, REAL=NO-GO)

**REAL trading zůstává absolutní NO-GO nezávisle na jakémkoli závěru tohoto reportu**
(vrstvený model, ne jednoduchý "absolutní" mechanismus — viz Sekce 5).
