# Claude SEC-01 Evidence Closure — Final Gaps Prompt

## Účel a autorita

Toto je **poslední úzká korekční delta** navazující na:

- `CLAUDE_SEC01_REMEDIATION_PROMPT_2026-08-18.md`;
- `CLAUDE_SEC01_EVIDENCE_CLOSURE_PROMPT_2026-08-19.md`;
- aktuální uncommitted working tree;
- addenda v `docs/remediation/AUDIT_REMEDIATION_REPORT.md` a `docs/remediation/ROLLBACK.md`.

Tato delta je autoritativní pouze pro níže popsané zbývající false-green testy a dokumentační rozpory. Všechna bezpečnostní omezení předchozích promptů zůstávají v platnosti.

### Povinný výchozí stav

```text
Overall SEC-01 status: PARTIAL
Evidence closure status: PARTIAL
Steady-state request-only arbitrary read: statically closed
Flask/WSGI integration: NOT_RUN
Real Linux symlink integration: NOT_RUN
Auth/bind/systemd rollout: DEFERRED_BY_DECISION
Deployment readiness: NO
```

Ani při úspěchu této delta session nepovyšuj celý SEC-01 na `COMPLETE`.

---

## Neměnné zákazy

```text
ALLOW_REAL_ORDERS=false
ALLOW_EXTERNAL_PRODUCTION_CALLS=false
ALLOW_PRODUCTION_WRITES=false
ALLOW_DEPLOYMENT=false
ALLOW_GIT_INDEX_CHANGES=false
ALLOW_RUNTIME_CLEANUP=false
ALLOW_RUNTIME_MIGRATION=false
ALLOW_SECRET_DISCLOSURE=false
```

- žádné SSH/SCP, VPS, burza, Firebase, produkční dashboard nebo deployment;
- žádný `git add`, commit, push, stash, reset, checkout nebo clean;
- žádné čtení `.env`, credentials, SQLite obsahu nebo runtime JSON obsahu;
- žádný import `src.services.dashboard_web`;
- žádný Flask test nebo Flask fixture;
- žádný full-file/full-suite pytest;
- žádný `tests/test_dashboard_contract_fixes.py`;
- žádný `python -m py_compile`;
- žádná temporary Edit/restore mutation živého source;
- žádná změna `dashboard_web.py`, systemd unit, workflow, klienta nebo SEC-01-K modulů;
- žádné mazání `.pyc`, cache nebo jiného existujícího artefaktu.

---

## Povolené editace

Pouze:

- `tests/test_sec_01_dashboard_boundary.py`;
- `tests/test_dashboard_auth.py`;
- `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
- `docs/remediation/ROLLBACK.md`.

`src/services/dashboard_auth.py` je v této delta session read-only: bracketed IPv6 implementace byla nezávisle staticky vyhodnocena jako správná pro deklarovaný kontrakt.

Všechny ostatní dirty soubory zachovej.

---

## Povinný read-only baseline

```powershell
rtk git status --short
rtk git diff -- tests/test_sec_01_dashboard_boundary.py tests/test_dashboard_auth.py docs/remediation/AUDIT_REMEDIATION_REPORT.md docs/remediation/ROLLBACK.md
rtk git diff --stat
```

`tests/test_sec_01_dashboard_boundary.py` je stále untracked. Proto nikdy netvrď, že je „committed“, „versioned“, „permanently in repo“ nebo nezávisle rekonstruovatelný z Git historie. Správná formulace je:

```text
artifact present in the current uncommitted working tree
```

---

## 1. SEC-01-B — sjednotit přesné payloady canary a safe path

### Potvrzený zbývající problém

Synthetic vulnerable model má správné payloady:

```text
../outside-secret.txt
../../outside-secret.txt
../assets-evil/secret.txt
```

Safe resolver/direct-route testy ale stále používají jiné řetězce:

```text
nested/../../outside-secret.txt
sub/../../outside-secret.txt
../../assets-evil/secret.txt
```

To není ekvivalentní:

- `sub/../../outside-secret.txt` z `dist/assets` normalizuje jen do `dist/outside-secret.txt`, nikoli do `tmp/outside-secret.txt`;
- `sub` ani `nested` ve fixture nemusí existovat, takže původní raw `join()+open()` může skončit ENOENT ještě před `..`;
- `../../assets-evil/secret.txt` míří do `tmp/assets-evil`, zatímco sibling sentinel leží v `tmp/dist/assets-evil`.

Tvrzení, že B1–B6 používají stejné exact payloads a všechny jsou mutation-sensitive, je proto zatím nepravdivé.

### Povinná oprava

Použij **stejné tři exact payloads** ve všech relevantních vrstvách:

```python
SINGLE_PARENT_PAYLOAD = "../outside-secret.txt"
DOUBLE_PARENT_PAYLOAD = "../../outside-secret.txt"
SIBLING_PAYLOAD = "../assets-evil/secret.txt"
```

Preferuj pojmenované konstanty, aby se vulnerable-model a safe-path testy nemohly znovu rozejít.

Každý payload musí být použit v:

1. `_vulnerable_join_open()` positive canary testu;
2. pure resolver rejection testu;
3. AST-extracted `direct_routes.react_assets()` rejection testu;
4. response-body leak testu;
5. komentáři/dokumentaci popisující target path.

SPA test musí dál používat `assets/../../outside-secret.txt` vůči `dist`, protože generic SPA sink měl jiný base.

### Povinné target assertions

Před samotným vulnerable open v testu explicitně ověř canonical expected target:

```text
assets + SINGLE_PARENT_PAYLOAD -> dist/outside-secret.txt
assets + DOUBLE_PARENT_PAYLOAD -> tmp/outside-secret.txt
assets + SIBLING_PAYLOAD -> dist/assets-evil/secret.txt
```

Každý expected target musí existovat a obsahovat svůj odlišný sentinel.

### Zakázaná náhrada

Nevytvářej prázdné `sub/` nebo `nested/` jen proto, aby staré nepřesné payloady prošly. Cílem je jeden canonical payload contract sdílený positive i negative testem.

### Status

SEC-01-B smí být `FIXED` pouze pokud exact stejné tři konstanty používá vulnerable model i všechny safe vrstvy. Jinak zůstává `PARTIAL`.

---

## 2. SEC-01-C — skutečný whitelist exact-shape entrypointu

### Potvrzený zbývající problém

Současný checker stále není skutečně exact-shape:

- hledá `app.run()` přes `ast.walk(stmt)`, takže může přijmout `False and app.run(...)`, `print(app.run(...))` nebo call v jiné nested expression;
- nezakazuje `ast.Match`, `AsyncFor`, `AsyncWith`, `TryStar` a další control-flow statements;
- write tracking nekryje tuple/list destructuring, import alias, `del`, pattern capture nebo same-statement walrus;
- neověřuje binding/import `resolve_bind_host` z `src.services.dashboard_auth`;
- tvrzení „fails closed on anything more complex“ je tedy přehnané.

### Požadovaná strategie

Neopravuj další blacklist. Použij **whitelist přesného současného main-guard body**.

Pro oba entrypointy povol pouze tuto přímou lineární strukturu:

1. direct `ImportFrom` pro `resolve_bind_host` přesně z `src.services.dashboard_auth`;
2. direct simple assignment `<host_name> = resolve_bind_host()` bez args/kwargs;
3. direct simple assignment `<port_name> = int(os.getenv("DASHBOARD_PORT", "5001"))`;
4. direct `Expr` jehož `.value` je přesně `app.run(...)`;
5. nic dalšího v main guardu.

Požaduj přesně čtyři statements v tomto pořadí. Pokud se skutečný working-tree entrypoint liší, nejprve staticky zdokumentuj přesný bezpečný tvar a whitelistuj pouze jej; nepřidávej širokou obecnost.

Další invarianty:

- právě jeden module-level `if __name__ == "__main__"`;
- právě jeden `app.run` v celém souboru;
- `app.run` musí být direct `Expr`, nikoli nested call;
- `host=` musí být bare Name přesně z validator assignmentu;
- `port=` musí být bare Name z port assignmentu;
- žádné `**kwargs`, starred args nebo duplicate `host`/`port` keywords;
- žádný shadow import/binding `resolve_bind_host`, `app`, host name nebo port name;
- žádný `else` na main guardu.

Tím se nepotřebuje obecná rekurzivní write analýza: cokoli mimo čtyři povolené direct statements failne.

### Povinné poisoned variants

Checker musí odmítnout minimálně:

- commented/dead validator;
- validator pod `if False`;
- validator v nevolané funkci;
- mutually-exclusive branch;
- plain, annotated, augmented a walrus reassignment;
- same-statement walrus + `app.run`;
- tuple/list destructuring do host name;
- `import something as host` nebo `from ... import ... as host`;
- `del host`;
- `match/case` s capture/reassignment;
- `False and app.run(host=host)`;
- `print(app.run(host=host))`;
- lambda/comprehension obsahující `app.run`;
- literal host;
- druhý `app.run`;
- fake local `def resolve_bind_host` nebo import z jiného modulu;
- `app` přepsaná před run;
- main guard s `else`.

### Přesné count wording

Současné tvrzení `13/13 tests` zaměňuje logical shapes a pytest outcomes. Po opravě vždy reportuj odděleně:

```text
N pytest items passed
covering M logical source shapes / two working-tree entrypoint files
```

Neoznačuj working-tree soubory jako `live` nebo `currently deployed`.

---

## 3. SEC-01-F — tracked-unit parser musí failnout na vlastní poisoned cases

### Zbývající mezery

Současný parser/absence test může minout nebo chybně modelovat:

- whitespace kolem key/value, například `EnvironmentFile = /tmp/x`;
- prázdné `Environment=` resetující předchozí assignments;
- `ExecStart=/usr/bin/env DASHBOARD_BIND_HOST=...` nebo jiné inline env override;
- jiné unsupported konstrukce, které jeho „tracked unit environment“ claim zneplatní.

### Povinná minimální oprava

1. Při splitu direktivy normalizuj key přes `.strip()`.
2. Pro value zachovej systemd-relevantní obsah, ale konzistentně odstraň syntaktický surrounding whitespace potřebný pro detekci prázdné hodnoty.
3. Buď korektně modeluj prázdné `Environment=` reset semantics, nebo jej explicitně odmítni jako unsupported. Fail-closed je v této úzké session přijatelné.
4. Odmítni `ExecStart` obsahující `/usr/bin/env`, `env ` nebo explicitní dashboard security/bind assignments, pokud parser jejich effective precedence nemodeluje.
5. Continuations mohou dál failnout jako unsupported.

### Povinné parser self-tests

Synthetic unit strings musí prokázat, že checker odmítne:

- `EnvironmentFile=/tmp/x`;
- `EnvironmentFile = /tmp/x`;
- `PassEnvironment = DASHBOARD_BIND_HOST`;
- `UnsetEnvironment = DASHBOARD_SECURITY_ENABLED`;
- bezpečné `Environment=` následované prázdným `Environment=` resetem;
- inline env override v `ExecStart`;
- line continuation.

Aktuální tracked base unit může projít. Status musí zůstat přesně:

```text
tracked base-unit declaration contract: FIXED
live effective unit/drop-ins/host ACL: NOT_RUN
```

---

## 4. Audit report musí být skutečně self-contained

Oprav `docs/remediation/AUDIT_REMEDIATION_REPORT.md` tak, aby nebyl závislý na chatu.

### Povinné korekce

1. U SEC-01-B popiš přesné sdílené payload constants a skutečné target paths.
2. Neříkej, že staré `nested/sub` parametrizované testy byly automaticky mutation-sensitive.
3. U SEC-01-C popiš strict four-statement whitelist, ne obecný CFG/dominance důkaz.
4. U SEC-01-F ponech claim jen pro tracked base unit.
5. Všechny G/H/I/J/K/L/M/N uveď jednotlivě se stavem, přesným důvodem a potřebným dalším důkazem. Neodkazuj pouze na „authoritative Czech chat report“.
6. Nahraď ve **všech částech dokumentu** každé `bit-for-bit` tvrzení odvozené pouze z mtime/size výrazem `tracked metadata unchanged` nebo přesnějším historickým popisem.
7. `109 passed / 48 skipped` označ jako inherited execution claim, pokud tuto session bezpečně neopakuješ.
8. Oprav `13/13` na přesný počet pytest items a logical shapes.
9. Nahraď `durable/permanently in repo` formulací `present in current uncommitted working tree`, protože boundary test je untracked.
10. Nahraď `live/currently deployed entrypoint` za `current working-tree entrypoint file`.
11. Přidej execution-contract deviation z předchozí closure session:

    ```text
    Full test files containing Flask-gated fixtures were run despite the
    delta prompt requiring node-ID-only execution. Flask was absent and
    monitored metadata stayed unchanged, so no project dashboard import or
    observed runtime mutation occurred, but this was still a procedural
    deviation and must not be represented as full contract compliance.
    ```

12. Runtime evidence formuluj jen takto:

    ```text
    No change was observed in size+mtime for the explicitly monitored
    artifacts; no runtime write was intentionally performed. Content identity
    was not checked.
    ```

13. Pokud jsou k dispozici skutečné before/after hodnoty, vlož je. Pokud nejsou, nevymýšlej je.
14. Uveď `py_compile used: NO` pouze jako session-log claim, ne jako filesystem-wide důkaz nulových zápisů.

---

## 5. Rollback musí být source-specific

Oprav `docs/remediation/ROLLBACK.md`.

### Zakázané blanket tvrzení

Odstraň tvrzení, že po libovolném source revertu musí selhat všechny A/B/C/D/E/F testy.

### Povinná rollback matice

| Finding | Má source hunk? | Co se při source mutation/revert očekává |
|---|---:|---|
| SEC-01-A | ano, `dashboard_web.py` | selžou pouze A-specific confinement testy; real symlink může zůstat skip |
| SEC-01-B | ne, evidence/canary | vulnerable-model positive tests zůstávají PASS; safe-path tests failnou pouze pokud je vrácen příslušný route/resolver source fix |
| SEC-01-C | ne, checker/test quality | žádný production-source rollback; checker tests zůstávají PASS |
| SEC-01-D | ne, coverage | žádný production-source rollback; tests zůstávají PASS |
| SEC-01-E localhost/brackets | ano, `dashboard_auth.py` | selžou pouze odpovídající auth normalization/policy testy |
| SEC-01-F | ne, parser/test quality | žádný production-source rollback; parser tests zůstávají PASS |

Bezpečný operational rollback nikdy nesmí obnovit vulnerable `open(join(...))` sink.

### Další povinné korekce

- Test artifacts nejsou commitnuté; neoznačuj je jako permanently versioned.
- Mutation demonstration používá in-memory/synthetic source, ne live Edit/restore.
- Oprav také starý STATE rollback rozpor, pokud stejný dokument současně tvrdí, že testy po rollbacku mají projít i selhat. Historickou evidenci označ přesně a neměň STATE source.
- `State/schema rollback not applicable` formuluj jako session claim podpořený sledovanými metadaty, nikoli absolutní důkaz všech filesystem cest.

---

## 6. Bezpečný validační postup

### Před Pythonem

1. staticky ověř imports obou test files;
2. zaznamenej size+mtime explicitních runtime artefaktů;
3. nastav `PYTHONDONTWRITEBYTECODE=1`;
4. použij `pytest -p no:cacheprovider`;
5. ověř, že zvolené node IDs nepoužívají Flask fixtures ani `dashboard_module`.

### Povolené testy

Spouštěj pouze explicitní node IDs nových/přímo dotčených pure testů. Například:

```text
tests/test_sec_01_dashboard_boundary.py::<exact B test>
tests/test_dashboard_auth.py::<exact C checker test>
tests/test_dashboard_auth.py::<exact F parser test>
```

Nepoužívej `-k` proti celému souboru jako náhradu node IDs; pytest stále collectuje celý modul. Test module musí být předem staticky potvrzen jako collection-safe, ale node-ID omezení zůstává povinné.

### Zakázané testování

- celý `tests/test_sec_01_dashboard_boundary.py`;
- celý `tests/test_dashboard_auth.py`;
- combined file run;
- Flask/asset_app/dashboard_module tests;
- `tests/test_dashboard_contract_fixes.py`;
- project imports;
- py_compile.

### Po každém příkazu

- znovu porovnej size+mtime monitorovaných artefaktů;
- při změně okamžitě zastav;
- nic nečisti ani neobnovuj;
- status `BLOCKED_BY_SAFETY`.

Používej pouze `ast.parse` pro syntax-check bez project importu.

---

## 7. Nezávislý review gate

Po editaci proveď dva oddělené read-only review průchody:

1. adversarial test-quality review:
   - exact target paths;
   - ENOENT mezikomponenty;
   - strict AST whitelist;
   - poisoned parser inputs;
2. documentation/rollback consistency review:
   - self-contained G–N;
   - source-specific rollback;
   - counts a wording;
   - žádné deployed/durable/bit-identity overclaims.

Reviewer nesmí nic editovat, importovat ani spouštět.

---

## Acceptance gates

| Gate | Požadavek |
|---|---|
| B1 | Tři exact payload constants sdílí vulnerable i safe testy |
| B2 | Canonical target assertions dokazují tři existující canary paths |
| B3 | Pure resolver odmítá exact single/double/sibling payloads |
| B4 | Direct route odmítá exact single/double/sibling payloads |
| B5 | Žádný response neobsahuje žádný sentinel nebo temp path |
| C1 | Checker přijme pouze strict four-statement main guard |
| C2 | `app.run` musí být direct Expr |
| C3 | Všechny nové poisoned shapes jsou odmítnuty |
| F1 | Whitespace directives jsou rozpoznány |
| F2 | Empty Environment reset/inline ExecStart env fail-closed |
| D1 | G–N jsou jednotlivě self-contained v durable reportu |
| D2 | Žádné mtime→bit-identity, deployed nebo permanent-repo tvrzení |
| RB1 | Rollback je source-specific a B/C/D/F nejsou očekávány jako source-regression failures |
| S1 | Jen node-ID pure tests; žádný full-file run |
| S2 | Monitorovaná size+mtime metadata beze změny |

Pokud kterákoli brána B1–B5, C1–C3, D1–D2 nebo RB1 chybí, evidence closure zůstává `PARTIAL`.

---

## Povinný finální status

```text
Overall SEC-01 status: PARTIAL
Steady-state request boundary: STATICALLY_FIXED
Evidence closure: FIXED | PARTIAL | BLOCKED_BY_SAFETY
Flask/WSGI integration: NOT_RUN
Real symlink integration: NOT_RUN
SEC-01-K: SEPARATE_SESSION_REQUIRED
Auth/bind/systemd rollout: DEFERRED_BY_DECISION
Deployment performed: NO
```

---

## Povinná závěrečná zpráva

```markdown
# Výsledek SEC-01 final evidence gaps

Overall status: PARTIAL
Evidence closure: FIXED | PARTIAL | BLOCKED_BY_SAFETY

## SEC-01-B exact payload proof
| Payload constant | Vulnerable target | Vulnerable model | Pure resolver | Direct route |

## SEC-01-C strict-shape proof
- exact allowed AST statements
- pytest items vs logical shapes
- poisoned variants rejected

## SEC-01-F tracked-unit proof
- supported scope
- rejected poisoned unit forms
- live/drop-in status NOT_RUN

## Documentation and rollback corrections
- self-contained G–N
- source-specific rollback matrix
- wording corrections

## Commands
| Exact node ID | Pass | Fail | Skip | Import risk | Metadata before/after |

## Procedural deviations
- inherited full-file run deviation explicitly recorded
- deviations in this session: NONE or exact list

## Residual risks
- Flask/WSGI
- real symlink
- local trusted-root/TOCTOU
- SEC-01-K
- auth/systemd deployment

## Changed files
- exact files changed in this session

real orders sent = 0
external production calls = 0
production writes = 0
deployment actions = 0
git commits/pushes = 0
runtime cleanup/migration actions = 0
unexpected local runtime mutation observed = YES/NO
```

---

## Definition of Done

Tato poslední delta je hotová pouze pokud:

1. B1–B5 používají stejné exact payload constants a existující target files;
2. žádný canary není závislý na ENOENT chybějící mezikomponenty;
3. AST checker je skutečný strict statement whitelist, ne rozšířený blacklist;
4. poisoned tests kryjí nested/dead call, match, tuple/import/del/walrus shadowing;
5. tracked-unit parser má synthetic poisoned self-tests;
6. report je self-contained pro všechny SEC-01 položky;
7. staré bit/deployed/durable overclaims jsou odstraněné;
8. rollback matice rozlišuje source a test-only findings;
9. nebyl spuštěn žádný full-file, Flask nebo project-import test;
10. nebyl použit py_compile ani cleanup;
11. size+mtime sledovaných artefaktů zůstaly beze změny;
12. overall SEC-01 zůstává `PARTIAL` kvůli záměrně odděleným integračním a provozním blockerům.

Pokud bezpečný node-ID test nelze provést bez import rizika, ponech jej `NOT_RUN`; neopakuj předchozí procedural deviation.
