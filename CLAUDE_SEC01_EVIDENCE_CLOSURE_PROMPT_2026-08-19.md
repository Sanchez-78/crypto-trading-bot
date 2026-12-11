# Claude SEC-01 Evidence & Rollback Closure Prompt

## Účel této delta session

Toto je úzký korekční prompt navazující na:

- `CLAUDE_SEC01_REMEDIATION_PROMPT_2026-08-18.md`;
- současný necommitnutý SEC-01 working-tree diff;
- addendum v `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
- addendum v `docs/remediation/ROLLBACK.md`.

Původní široký prompt zůstává autoritou pro bezpečnostní omezení. **Tento dokument je autoritativní tam, kde opravuje později zjištěné false-green testy, přehnaná tvrzení a chybný rollback.**

Jediný cíl session je uzavřít důkazní a dokumentační mezery SEC-01 bez rozšíření do SEC-01-K, systemd rolloutu, klientské migrace nebo produkce.

Výchozí status zůstává:

```text
Overall SEC-01 status: PARTIAL
Steady-state request-only file boundary: statically fixed, integration incomplete
Auth/bind/systemd rollout: DEFERRED_BY_DECISION
Deployment readiness: NO
```

Tuto session nesmíš použít k povýšení na `COMPLETE`. Chybí reálné Flask/Werkzeug a Linux symlink integrační důkazy a produkční preflight.

---

## Neměnné bezpečnostní příznaky

```text
ALLOW_REAL_ORDERS=false
ALLOW_EXTERNAL_PRODUCTION_CALLS=false
ALLOW_PRODUCTION_WRITES=false
ALLOW_DEPLOYMENT=false
ALLOW_GIT_INDEX_CHANGES=false
ALLOW_RUNTIME_CLEANUP=false
ALLOW_RUNTIME_MIGRATION=false
ALLOW_SECRET_DISCLOSURE=false
TARGET_MARKET=UNDECIDED
```

Povinné důsledky:

- žádné SSH, SCP, VPS, burza, Firebase ani produkční dashboard;
- žádný `git add`, commit, push, stash, reset, checkout, clean nebo rebase;
- žádné čtení `.env`, credentials, tokenů, SQLite obsahu nebo runtime JSON obsahu;
- žádné mazání, obnovování, kopírování, hashování nebo migrace runtime dat;
- žádná síťová instalace Flask/Werkzeug či jiné dependency;
- žádný `python -m py_compile`, protože explicitně zapisuje `.pyc`;
- žádný projektový import `src.services.dashboard_web`;
- žádný full-suite pytest;
- žádné spuštění `tests/test_dashboard_contract_fixes.py`;
- žádná změna systemd unit, workflow, klienta nebo deployment konfigurace.

Pokud bezpečné ověření vyžaduje projektový import, Flask collection nebo runtime init, označ jej `NOT_RUN`; neobcházej zákaz.

---

## Autoritativní filesystem a dirty-worktree pravidla

Aktuální filesystem je autorita. Repository je dirty a obsahuje změny více sessions. Nevracej nic do HEAD a nepřisvojuj si cizí hunks.

Začni read-only:

```powershell
rtk git status --short
rtk git diff -- src/services/dashboard_auth.py src/services/dashboard_web.py tests/test_dashboard_auth.py tests/test_sec_01_dashboard_boundary.py docs/remediation/AUDIT_REMEDIATION_REPORT.md docs/remediation/ROLLBACK.md
rtk git diff --stat
```

`tests/test_sec_01_dashboard_boundary.py` může být celý untracked. Git diff proti HEAD proto neumí prokázat hunk-level ownership. Ve finální zprávě rozlišuj:

- co je aktuálně v souboru;
- co podle session logu změnila tato session;
- co nelze nezávisle rekonstruovat bez pre-session patch/hash.

### Jediné soubory povolené k editaci

- `src/services/dashboard_auth.py` — pouze bracketed IPv6 normalizace/odmítnutí;
- `tests/test_sec_01_dashboard_boundary.py` — SEC-01-B canary a bezpečné pure/direct-route důkazy;
- `tests/test_dashboard_auth.py` — exact-shape entrypoint wiring, bind testy a tracked-unit parser evidence;
- `docs/remediation/AUDIT_REMEDIATION_REPORT.md` — self-contained pravdivý report;
- `docs/remediation/ROLLBACK.md` — bezpečný rollback a mutation postup.

### Read-only soubory v této delta session

- `src/services/dashboard_web.py`;
- `src/services/readiness_monitor.py`;
- `src/services/local_persistent_cache.py`;
- `start_flask_dashboard.py`;
- `systemd/cryptomaster-dashboard.service`;
- `tests/test_dashboard_contract_fixes.py`;
- frontend a workflow soubory.

Pokud statický review odhalí nový request-only bypass v `dashboard_web.py`, zastav a reportuj nový blocker. Nerozšiřuj tuto evidence session na další source fix mlčky.

---

## Potvrzený současný technický stav

### Co je staticky správně

- `react_dashboard()` servíruje pouze pevný trusted `index.html`;
- `react_assets()` odvozuje `assets` z canonical `dist` přes `_resolve_confined_subdirectory()`;
- steady-state `dist/assets` symlink mimo `dist` je odmítnut přes `relative_to()`;
- per-file resolver canonicalizuje candidate, vyžaduje containment a regular file;
- literal `localhost` už není automaticky insecure-loopback;
- při stabilním trusted filesystemu nebyl nalezen zbývající request-only remote arbitrary-file-read.

### Co zůstává residual nebo mimo scope

- symlink samotného trusted `dist` může být přijat jako nový root;
- lokální writer může provést root/file swap mezi kontrolou a `send_file()`;
- fd/no-follow nebo immutable asset tree nejsou implementovány;
- systemd auth + loopback může odříznout současné browser/React/Android klienty;
- credential source, DynamicUser ACL a host preflight nejsou ověřené;
- Flask/Werkzeug a skutečné symlink testy nebyly na tomto hostu provedeny;
- import purity `dashboard_web`/`local_persistent_cache` zůstává samostatný SEC-01-K follow-up.

Tyto body pouze správně zdokumentuj. Neopravuj je v této session.

---

## Povinné korekce

## 1. SEC-01-B — opravit false-green traversal canary

### Potvrzený problém

Současný `boundary_tree` vytváří sentinel pouze přibližně zde:

```text
tmp/outside-secret.txt
tmp/dist/assets/
```

Payload `../outside-secret.txt` z `tmp/dist/assets` ale míří na:

```text
tmp/dist/outside-secret.txt
```

který neexistuje. Původní zranitelný `open(os.path.join(asset_dir, filename))` by proto také vrátil missing/404. Současný HTTP/direct-route canary není mutation-sensitive na původní sink.

Sibling-prefix test navíc ověřuje pouze resolver, nikoli route.

### Povinná fixture struktura

Vytvoř dva různé syntetické canary soubory s různými bytes:

```text
tmp/dist/outside-secret.txt       # single-parent asset escape
tmp/outside-secret.txt            # double-parent / SPA escape
tmp/dist/assets-evil/secret.txt   # sibling-prefix route escape
tmp/dist/assets/                  # trusted asset root
```

Nikdy nepoužívej host secret, `/opt`, `/proc` nebo device.

### Povinné testy

1. Pure negative-control test musí doložit, že zranitelný join/open model by skutečně přečetl každý odpovídající sentinel:

   - `assets / "../outside-secret.txt"` → `dist/outside-secret.txt`;
   - `assets / "../../outside-secret.txt"` → `tmp/outside-secret.txt`;
   - `assets / "../assets-evil/secret.txt"` → sibling sentinel.

2. Safe resolver musí všechny tři payloady odmítnout.
3. AST-extracted `direct_routes.react_assets()` musí všechny tři payloady vrátit jako uniformní 404.
4. `direct_routes.react_dashboard("assets/../../outside-secret.txt")` musí vrátit 404 a nikdy outer sentinel.
5. Těla odpovědí nesmějí obsahovat žádný sentinel ani absolutní temp path.
6. Existující legitimate nested asset negative control musí zůstat zelený.

### Povinný durable mutation důkaz

Needituj dočasně live source a následně jej „neobnovuj“. Místo toho vytvoř v testu lokální syntetický vulnerable function/model nebo AST mutant v paměti, který použije request-controlled join/read. Canary test musí prokázat, že tento mutant sentinel přečte, zatímco aktuální resolver/route jej odmítne.

Tak vznikne reprodukovatelný důkaz v repository místo nedoložitelného manuálního mutation runu.

---

## 2. SEC-01-C — nahradit falešný „dominance proof“ exact-shape kontraktem

### Potvrzený problém

Současný `_assert_bind_validator_return_dominates_run()` používá globální AST visitor a pořadí řádků. Není scope- ani control-flow-aware. Může přijmout například:

```python
if False:
    host = resolve_bind_host()
app.run(host=host)
```

nebo assignment uvnitř nikdy nevolané funkce. Nezachytí všechny `AnnAssign`, `AugAssign` nebo walrus reassignments. Název „dominance proof“ a tvrzení „genuinely proven“ jsou proto přehnané.

### Požadovaná cílená kontrola

Neimplementuj obecný CFG analyzátor. Ověř přesný jednoduchý kontrakt současných entrypointů:

1. najdi právě jeden module-level `if __name__ == "__main__"` guard;
2. uvnitř jeho přímého `body` najdi právě jeden přímý assignment `<host> = resolve_bind_host()` bez argumentů;
3. uvnitř stejného přímého `body` najdi právě jeden přímý `app.run(...)`;
4. assignment musí být před `app.run`;
5. `app.run(host=...)` musí dostat přesně stejné jméno;
6. mezi assignmentem a run nesmí být žádný write do stejného jména;
7. odmítni nested control flow nebo jiný `app.run` mimo schválený main guard;
8. zkontroluj `Assign`, `AnnAssign`, `AugAssign` a `NamedExpr` writes.

Pojmenuj helper podle skutečného důkazu, například `assert_entrypoint_uses_validated_host_in_linear_main_guard`, ne jako obecnou dominanci.

### Povinné self-tests checkeru

Musí odmítnout syntetické varianty:

- komentovaný/dead text bez AST callu;
- `if False` validator;
- validator v nevolané funkci;
- validator a run v mutually-exclusive branches;
- prostý reassignment;
- annotated reassignment;
- augmented assignment;
- walrus assignment;
- literal `app.run(host="0.0.0.0")`;
- druhý `app.run` mimo main guard.

Musí přijmout přesný současný jednoduchý tvar obou entrypointů.

Pokud nechceš podporovat složitější validní control flow, fail-closed jej odmítni. Test je contract lock, nikoli obecný static analyzer.

---

## 3. Bind availability — bracketed IPv6

### Potvrzený problém

`_is_loopback_host("[::1]")` pro klasifikaci brackets odstraní, ale `resolve_bind_host()` vrací původní string `[::1]`. Brackets jsou URL syntax; socket-bind kompatibilita nebyla prokázána.

### Povinné řešení

Vyber jednu explicitní fail-closed variantu:

- normalizovat validní bracketed numeric IPv6 `[::1]` na `::1`; nebo
- bracketed bind host odmítnout s bezpečnou konfigurační chybou.

Preferovaná kompatibilní varianta je normalizace validní numeric IPv6 na nebracketovaný socket host. Malformed brackets a bracketed hostname odmítni.

Testy musí pokrýt:

- `::1`;
- `[::1]`;
- malformed `[::1`, `::1]`, `[]`;
- bracketed non-IP hostname;
- public bracketed IPv6 při security OFF;
- public bracketed IPv6 při security ON + syntetický token.

Bez Flask/socket testu tvrď pouze normalizaci bind argumentu, ne prokázanou serverovou dostupnost.

---

## 4. No-argument credential failure evidence

No-argument env cesta pro hostile bind je již pokrytá. Doplň pouze chybějící unreadable credential případ bez reálných permissions nebo secretu:

- syntetický temp `CREDENTIALS_DIRECTORY`;
- monkeypatch filesystem/open tak, aby credential existoval, ale čtení vyhodilo `PermissionError`;
- žádný fallback env token;
- non-loopback + security ON;
- `resolve_bind_host()` musí fail-closed před bindem;
- exception/response nesmí obsahovat token ani temp path.

Nevytvářej test závislý na platformních ACL.

---

## 5. SEC-01-F — poctivý tracked-unit parser claim

Současný parser umí comments, sections, `shlex.split`, last-wins a některé duplicate keys, ale ignoruje:

- `EnvironmentFile=`;
- `PassEnvironment=`;
- `UnsetEnvironment=`;
- continuations;
- live drop-ins;
- credential availability a host ACL.

Pro tuto session neimplementuj systemd merge engine. Udělej minimální přesný kontrakt:

1. přejmenuj test tak, aby tvrdil pouze vlastnosti **tracked base unit**;
2. explicitně asertuj, že tracked unit neobsahuje aktivní `EnvironmentFile`, `PassEnvironment` ani `UnsetEnvironment`;
3. pokud obsahuje continuation, buď ji korektně parsuj, nebo failni jako unsupported;
4. v dokumentaci výslovně napiš, že drop-ins/live effective config jsou `NOT_RUN`.

Test nesmí používat slovo `effectively`, pokud nevyhodnocuje celý systemd merge kontrakt.

---

## 6. Opravit terminologii `_NamespaceProxy`

`_NamespaceProxy` nyní správně patchuje skutečný `exec()` globals dict. Původní SimpleNamespace copy však vedl k tomu, že monkeypatch neměl účinek a test očekávající 404 by na validním assetu selhal.

Správný termín je:

```text
false-negative / broken test harness
```

Nikoli `false-green`, pokud není doložen konkrétní případ, kdy chybný harness nechal zranitelný kód projít zeleně.

Sjednoť terminologii v testu, audit reportu i rollback dokumentu.

---

## 7. Opravit `AUDIT_REMEDIATION_REPORT.md`

Dokument musí být self-contained a nesmí odkazovat na nedurable chat jako jediný autoritativní zdroj.

Povinné změny:

1. Původní `SEC-01 = NOT_RUN` skutečně aktualizuj nebo označ explicitně jako historický/superseded stav.
2. Přidej chybějící `SEC-01-B` se stavem před a po této session.
3. SEC-01-C označ `FIXED` jen pokud nový exact-shape checker a všechny poisoned self-tests projdou; jinak `PARTIAL`.
4. Nahraď „genuinely proven dominance“ přesným názvem skutečného contract testu.
5. Mutation tvrzení opři o durable synthetic mutant test; nedoložený manuální Edit run neprezentuj jako reprodukovatelný artefakt.
6. Nahraď „deployed systemd unit“ za `tracked candidate unit`.
7. Odstraň „zero blast radius on known production configuration“. Lze tvrdit pouze, že tracked unit používá numeric `127.0.0.1`; live config a klientský dopad jsou neověřené.
8. U import side effectu napiš přesně:

   ```text
   dashboard_web imports readiness_monitor at module scope; readiness_monitor
   starts its background thread only when TRADING_MODE is paper_train or
   paper_live. local_persistent_cache performs unconditional module-scope DB
   initialization when that module is imported.
   ```

9. Nahraď `bit-for-bit identical` odvozené pouze ze size+mtime za `tracked metadata unchanged`.
10. Přiznej, že `python -m py_compile` může vytvořit/update ignorované `.pyc`; neoznačuj jej jako read-only. Nic nemaž.
11. Uveď, že hunk-level session ownership nelze z aktuálního diffu plně rekonstruovat, protože soubory byly dirty a boundary test je untracked.
12. Rozliš:

   - request-only steady-state boundary;
   - local trusted-root/swap/TOCTOU residual;
   - Flask/WSGI integration;
   - auth/systemd deployment readiness.

13. Uveď přesnou aritmetiku správně:

   ```text
   84 passed + 49 skipped = 133 outcomes
   ```

   pouze jako inherited execution evidence, pokud ji tato session bezpečně znovu nespustí.

14. Neoznačuj tracked unit, credential, ACL, firewall nebo client compatibility jako produkčně ověřené.

---

## 8. Opravit `ROLLBACK.md`

Současný rollback je rozporný: doporučuje revert kódu i testů a pak očekává, že odstraněné testy selžou. Zároveň nesmí být znovu zaveden vulnerable file sink.

Rozděl dokument na dva odlišné postupy.

### A. Bezpečný provozní rollback

- nikdy neobnovuj request-controlled `open(join(...))`;
- pokud nová asset route způsobí incident, bezpečná fallback varianta je route dočasně vypnout/404, omezit listener nebo vrátit poslední známou **bezpečnou** implementaci;
- auth/systemd rollout je samostatná config boundary a nesmí být smíchán s application path fixem;
- žádný rollback příkaz v této session nespouštěj.

### B. Mutation/regression demonstrace

- regression testy ponecháš;
- mutant vytvoříš pouze in-memory nebo v disposable temp copy;
- prokážeš red na mutantu a green na aktuálním source;
- live working-tree source dočasně needituj a „neobnovuj“;
- test-only změny SEC-01-C/D nejsou provozní rollback položky — jejich odstranění pouze snižuje assurance.

Odeber tvrzení, že po současném revertu code+test hunks musí stejné testy začít failovat. Po odstranění testů nemohou poskytovat tento důkaz.

Uveď také, že bez pre-session patch/hash nejsou narativní hunk boundaries nezávisle reprodukovatelné z Git historie.

---

## 9. SEC-01-K je výslovně mimo scope

V této session neopravuj:

- module-scope import `readiness_monitor` v `dashboard_web.py`;
- module-scope DB init v `local_persistent_cache.py`;
- collection-scope imports v `tests/test_dashboard_contract_fixes.py`;
- explicitní dashboard initializer nebo worker lifecycle.

Pouze je poctivě klasifikuj jako blocker budoucích Flask integračních testů. Následná samostatná session má mít vlastní prompt, import-purity testy, state metadata gate a rollback.

---

## Bezpečný validační protokol

### Fáze 0 — metadata a collection audit

Před jakýmkoli Python příkazem:

1. read-only zkontroluj imports všech vybraných test files;
2. potvrď, že konkrétní node IDs nevyžadují `dashboard_module`, `asset_app`, Flask ani `test_dashboard_contract_fixes`;
3. zaznamenej size+mtime explicitních runtime artefaktů z původního SEC promptu;
4. nastav:

   ```text
   PYTHONDONTWRITEBYTECODE=1
   pytest -p no:cacheprovider
   ```

5. pokud collection může importovat runtime modul, test nespouštěj.

### Fáze 1 — statická validace bez projektu importu

Povoleno:

- `ast.parse` zdrojových/testovacích souborů;
- `git diff --check`;
- targeted `rg`;
- AST-extracted pure/direct-route node IDs, pouze pokud collection audit potvrdí bezpečnost;
- čisté `dashboard_auth` testy po statickém potvrzení nulových import side effectů.

Zakázáno:

- `py_compile`;
- full-file/full-suite run, pokud obsahuje Flask fixture nebo unsafe collection import;
- `tests/test_dashboard_contract_fixes.py`;
- jakýkoli import `dashboard_web`.

### Fáze 2 — metadata gate

Po každém Python/pytest příkazu znovu porovnej pouze size+mtime explicitních runtime artefaktů. Tvrď pouze metadata equality, nikoli bit identity.

Při změně:

- okamžitě zastav;
- nic nečisti ani neobnovuj;
- zaznamenej příkaz a metadata;
- status `BLOCKED_BY_SAFETY`.

### Fáze 3 — nezávislý static review

Proveď dva oddělené read-only průchody:

1. test-quality review zaměřený na mutation sensitivity a control-flow false greens;
2. report/rollback consistency review.

Žádný reviewer nesmí importovat projekt, spouštět testy ani editovat.

---

## Povinná acceptance matice

| ID | Podmínka | Povinný důkaz |
|---|---|---|
| B1 | Single-parent canary existuje na skutečném vulnerable targetu | synthetic vulnerable join jej přečte |
| B2 | Double-parent canary existuje mimo dist | synthetic vulnerable join jej přečte |
| B3 | Sibling-prefix canary existuje | synthetic vulnerable join jej přečte |
| B4 | Aktuální resolver odmítne všechny tři | pure AST test |
| B5 | Aktuální route odmítne všechny tři | direct-route AST test |
| B6 | SPA nikdy nevrátí outer sentinel | direct-route AST test |
| C1 | Validator a run jsou ve stejném linear main guardu | exact-shape AST test |
| C2 | Dead branch/function neprojde | poisoned self-tests |
| C3 | Všechny reassign formy jsou odmítnuty | poisoned self-tests |
| IP1 | `[::1]` je normalizováno nebo explicitně odmítnuto | pure auth test |
| D1 | No-arg unreadable credential fail-closed | pure auth test |
| F1 | Test tvrdí jen tracked base unit | název + assertions |
| F2 | Unsupported env override directives jsou absent/fail-closed | unit parser test |
| R1 | Report obsahuje SEC-01-B a nemá NOT_RUN/PARTIAL rozpor | static review |
| R2 | Report netvrdí deployed/zero-blast/bit identity | static review |
| RB1 | Operational rollback neobnoví vulnerable sink | rollback review |
| RB2 | Mutation postup ponechá testy a používá temp/in-memory mutant | rollback review |
| S1 | Runtime metadata nezměněná | size+mtime before/after |
| S2 | Žádný project dashboard import | command log + collection audit |

Pokud kterákoli povinná položka B1–B6, C1–C3, R1–R2 nebo RB1–RB2 chybí, evidence closure je `PARTIAL`.

---

## Zakázaná tvrzení

Bez důkazu nepiš:

- `SEC-01 COMPLETE`;
- `all tests passed`, pokud existují skipy/not-run;
- `true CFG dominance proof`;
- `bit-for-bit unchanged` z pouhého size+mtime;
- `deployed unit uses 127.0.0.1`;
- `zero production blast radius`;
- `dashboard import always starts a thread`;
- `no filesystem writes`, pokud proběhl `py_compile` nebo vznikly `.pyc`;
- `session ownership proven by git diff`, když soubory byly dirty/untracked;
- `safe to deploy`.

---

## Povinný finální status

I při úspěšném dokončení této delta session použij nejvýše:

```text
Status: PARTIAL
SEC-01 steady-state request boundary: STATICALLY_FIXED
SEC-01 evidence closure: FIXED | PARTIAL | BLOCKED_BY_SAFETY
Flask/WSGI integration: NOT_RUN
Real Linux symlink integration: NOT_RUN
SEC-01-K import purity: NOT_RUN / SEPARATE_SESSION_REQUIRED
Auth/bind rollout: DEFERRED_BY_DECISION
Deployment performed: NO
```

---

## Povinná závěrečná zpráva v češtině

```markdown
# Výsledek SEC-01 evidence closure

Status: PARTIAL | BLOCKED_BY_SAFETY
Evidence closure: FIXED | PARTIAL | BLOCKED_BY_SAFETY
Deployment performed: NO

## Opravené důkazní mezery
| ID | Původní problém | Změna | Důkaz |

## Neopravené nebo oddělené položky
| ID | Status | Přesný důvod | Následující session/preflight |

## Test-quality mutation evidence
- vulnerable synthetic model
- očekávaný red/positive canary
- aktuální safe-path green
- bez live source reversion

## Přesné příkazy a výsledky
| Příkaz | Pass | Fail | Skip | Import risk | Metadata result |

## Runtime integrita
- sledována pouze size+mtime metadata
- žádné tvrzení o bit identity
- project dashboard import: YES/NO
- py_compile použit: NO
- cleanup/restoration: NO

## Dokumentační korekce
- NOT_RUN/PARTIAL rozpor
- tracked vs deployed unit
- conditional readiness thread
- NamespaceProxy false-negative terminologie
- durable report completeness

## Rollback
- safe operational fallback
- separate in-memory/temp mutation procedure
- vulnerable sink se nesmí obnovit

## Změněné soubory této session
- pouze skutečně změněné soubory

## Zachované cizí změny
- explicitní potvrzení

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

Tato delta session je dokončená pouze pokud:

1. SEC-01-B má skutečné canary na správných target paths;
2. durable synthetic vulnerable model prokazuje mutation sensitivity;
3. direct-route test pokrývá single-parent, double-parent i sibling escape;
4. entrypoint checker ověřuje exact linear main-guard kontrakt a zabíjí dead/nested/reassignment mutanty;
5. bracketed IPv6 má explicitní normalizační/odmítací kontrakt;
6. unreadable credential no-arg cesta je fail-closed;
7. tracked-unit test netvrdí live effective config;
8. audit report je self-contained, obsahuje SEC-01-B a nemá historický status rozpor;
9. rollback nerozbíjí vlastní testovací logiku a nikdy nedoporučuje návrat vulnerable sinku;
10. nebyl importován `dashboard_web`, spuštěn Flask suite ani použit `py_compile`;
11. sledovaná runtime metadata zůstala stejná;
12. status zůstává `PARTIAL` kvůli záměrně odděleným integračním a provozním blockerům.

Pokud nelze bezpečně splnit validační body bez importu nebo runtime zápisu, nic neobcházej. Dokonči statické korekce a skonči `BLOCKED_BY_SAFETY` nebo `PARTIAL` s přesným důvodem.
