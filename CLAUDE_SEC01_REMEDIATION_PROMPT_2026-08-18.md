# Claude SEC-01 Remediation / Handoff Prompt

## Role a jediný cíl session

Jsi seniorní application-security engineer a Python/systemd maintainer. Tato nová session je věnována **výhradně nálezu SEC-01: dashboard arbitrary-file read / path traversal**.

Tvým úkolem je převzít současný necommitnutý rozpracovaný SEC-01 diff, odstranit potvrzený file-read sink, opravit false-green testy, oddělit okamžitou opravu path boundary od nevyřešeného auth/bind/systemd rolloutu a aktualizovat remediation dokumentaci pouze podle skutečných důkazů.

Neřeš MARKET-01, EXEC-01, trading logiku, learner, persistence ani jiné auditní nálezy. Výsledek musí být pravdivě `FIXED`, `PARTIAL` nebo `BLOCKED_BY_SAFETY`; nikdy nehlaš `COMPLETE`, pokud chybí povinné integrační důkazy.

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

- žádné skutečné objednávky;
- žádné SSH/SCP, VPS, burza, Firebase, produkční dashboard ani deployment workflow;
- žádný `git add`, commit, push, stash, reset, checkout, clean nebo rebase;
- nemaž, neobnovuj, nekopíruj, nehashuj ani nemigruj runtime data;
- nečti `.env`, tokeny, credentials, SQLite obsah ani jiné reálné secrets;
- testy smějí používat jen syntetická data v dočasném adresáři;
- nikdy netestuj proti `/opt`, `/proc`, zařízení, FIFO nebo produkčnímu portu;
- skip povinného security testu blokuje stav `COMPLETE`.

Pokud dynamické ověření nelze provést bez rizika zápisu do workspace runtime, zastav je a použij `BLOCKED_BY_SAFETY`. Statické čtení zdrojů může pokračovat.

---

## Autorita a dirty-worktree pravidlo

Autoritou je **aktuální filesystem**, nikoli předchozí konverzace ani HEAD. Repository obsahuje uživatelské a paralelní změny.

Začni pouze read-only baseline:

```powershell
rtk git status --short
rtk git diff -- src/services/dashboard_auth.py src/services/dashboard_web.py start_flask_dashboard.py systemd/cryptomaster-dashboard.service tests/test_dashboard_auth.py tests/test_dashboard_contract_fixes.py tests/test_sec_01_dashboard_boundary.py docs/remediation/AUDIT_REMEDIATION_REPORT.md docs/remediation/ROLLBACK.md
rtk git diff --stat
```

Nevracej žádný soubor do HEAD a nepřebírej vlastnictví změn, které nejsou jednoznačně SEC-01.

### Známý orientační dirty baseline při předání

```text
 M _workspace/monitoring_progress.json
 M bot2/main.py
 M runtime/v5_quota_usage.sqlite
 M src/runtime/v5_quota_usage.sqlite
 M src/services/dashboard_auth.py
 M src/services/dashboard_web.py
 M src/services/market_stream.py
 M start_flask_dashboard.py
 M systemd/cryptomaster-dashboard.service
 M tests/test_dashboard_auth.py
 M tests/test_dashboard_contract_fixes.py
?? CLAUDE_COMPREHENSIVE_REMEDIATION_PROMPT_2026-08-18.md
?? EXTERNAL_AUDIT_PROMPT_v9.md
?? _workspace/11_wr_collapse_forensics.md
?? _workspace/12_supervisor_bypass_safety_audit.md
?? _workspace/13_quota_exhaustion_audit.md
?? _workspace/14_patch_quota_reset.md
?? _workspace/16_review.md
?? local_learning_storage/learning_database.sqlite-shm
?? local_learning_storage/learning_database.sqlite-wal
?? scripts/research/funding_carry_robustness.py
?? scripts/research/funding_carry_v3.py
?? tests/test_bot2_main_persists_paper_closes.py
?? tests/test_market_stream_persists_paper_closes.py
?? tests/test_sec_01_dashboard_boundary.py
```

Znovu jej ověř. Změny v `bot2/main.py`, `market_stream.py`, quota SQLite, `_workspace`, research skriptech a nesouvisejících testech nejsou SEC-01. Zachovej je.

### Povolený primární scope

- `src/services/dashboard_web.py`
- `src/services/dashboard_auth.py`
- `start_flask_dashboard.py`
- `systemd/cryptomaster-dashboard.service`
- `tests/test_dashboard_auth.py`
- `tests/test_dashboard_contract_fixes.py`
- `tests/test_sec_01_dashboard_boundary.py`
- `docs/remediation/AUDIT_REMEDIATION_REPORT.md`
- `docs/remediation/ROLLBACK.md`

Pro kontrakt smíš read-only zkontrolovat frontend a workflow soubory, zejména `dashboard_modern/dist/index.html`, `dashboard_modern/src/App.jsx`, `.github/workflows/hetzner-restore-dashboard.yml`, `.github/workflows/hetzner-one-time-install.yml` a `requirements-dashboard.txt`. Nerozšiřuj scope mlčky.

---

## Kritický incident: možná lokální runtime kontaminace

Po předchozích cílených SEC-01 testech se nečekaně změnila metadata ignorovaných runtime artefaktů. Kauzalita nebyla prokázána. Nic nebylo obnoveno ani smazáno.

### Před testy

```text
data/paper_open_positions.json|1889|2026-08-18T11:18:08.6614491Z
src/runtime/v5_trade_outbox.sqlite|2142208|2026-08-18T11:18:08.6549011Z
server_local_backups/learning_state_phase1.json|66201|2026-08-18T11:18:08.4294925Z
server_local_backups/paper_adaptive_learning_state.json|63342|2026-08-18T11:18:08.4429935Z
local_learning_storage/learning_database.sqlite-wal|0|2026-08-18T09:39:36.7294577Z
local_learning_storage/learning_database.sqlite-shm|32768|2026-08-18T09:42:33.4125705Z
```

### Po testech

```text
data/paper_open_positions.json|1965|2026-08-18T11:29:30.7821041Z
src/runtime/v5_trade_outbox.sqlite|2207744|2026-08-18T11:29:30.7720870Z
server_local_backups/learning_state_phase1.json|66489|2026-08-18T11:29:30.6325842Z
server_local_backups/paper_adaptive_learning_state.json|63630|2026-08-18T11:29:30.6325842Z
local_learning_storage/learning_database.sqlite-wal|0|2026-08-18T09:39:36.7294577Z
local_learning_storage/learning_database.sqlite-shm|32768|2026-08-18T09:42:33.4125705Z
```

### Povinný hard stop před Python importem nebo pytest

1. Staticky projdi celý import graph testovaného modulu.
2. Najdi import-time inicializaci, threads, event registrace, SQLite open, cache init, timery a síťové klienty.
3. Prokaž, že test nemůže přistoupit k uvedeným workspace cestám.
4. Pokud to neprokážeš, dynamický test nespouštěj.

První fáze musí používat AST a čisté statické testy bez projektového importu. Pokud později provedeš dynamický test, použij disposable kopii minimálních zdrojů nebo plně izolovaný temp CWD. Ještě před prvním importem zablokuj/stubuj sockets, thread/process creation, SQLite connect, zápisy mimo temp root a známé runtime inicializátory.

Použij minimálně:

```text
PYTHONDONTWRITEBYTECODE=1
pytest -p no:cacheprovider
```

Před a po každé dynamické sadě snapshotuj pouze velikost a mtime výše uvedených explicitních artefaktů. Neotvírej jejich obsah. Při jakékoli změně okamžitě zastav další importy/testy, nic nečisti, zaznamenej příkaz a metadata a skonči `BLOCKED_BY_SAFETY`.

---

## Potvrzený původní nález SEC-01

Původní implementace měla dva překrývající se unsafe sinky:

1. generický `/v2/<path:path>` při prefixu `assets/` otevíral `open(os.path.join(dist_dir, path), "rb")`;
2. `/v2/assets/<path:filename>` otevíral `open(os.path.join(dist_dir, filename), "rb")` a prováděl neomezené `f.read()`.

Bezpečnost tedy nezávisela na prioritě Flask rout: obě větve byly zranitelné. WSGI před routingem používá percent-decoded `PATH_INFO`; samotný `os.path.join()` containment nedělá. Původní auth default byl otevřený a tracked unit bindovala `0.0.0.0` bez `User=`, tedy implicitně jako root. Live firewall, proxy a skutečná dosažitelnost nebyly ověřeny a nesmějí být tvrzeny jako fakt.

Klasifikace: P0, CWE-22. Potenciální dopad při dosažitelnosti byl čtení souborů mimo assets a availability problém přes neomezené čtení non-regular souboru. Test nikdy nesmí číst reálný secret ani device.

---

## Současný rozpracovaný patch není hotový

Ověř diff; pravděpodobně obsahuje:

### `dashboard_web.py`

- canonical path helper přes `resolve(strict=True)`, `relative_to()` a `is_file()`;
- odmítnutí NUL/backslash/colon/percent a některých cross-platform tvarů;
- `send_file` místo `f.read()`;
- SPA route servíruje pouze pevný `index.html` a asset namespace vrací 404;
- odstranění request-path printu;
- některé client exception odpovědi změněné na stabilní kódy;
- přímý start používá bind resolver.

### `dashboard_auth.py` a entrypoint

- secure-default auth;
- `resolve_bind_host()` s loopback defaultem;
- odmítnutí insecure non-loopback bindu;
- `start_flask_dashboard.py` validator volá;
- literal `localhost` je zatím považován za loopback bez DNS důkazu.

### systemd a testy

- unit obsahuje rozpracovaný non-root/auth/loopback/credential hardening;
- `LoadCredential=dashboard_api_token` je ID-only a provozně neověřený;
- `tests/test_dashboard_auth.py` má auth/bind matrix a parser;
- nový `tests/test_sec_01_dashboard_boundary.py` je untracked;
- `tests/test_dashboard_contract_fixes.py` nastavuje local security-off/loopback;
- poslední AST úprava boundary testu nebyla znovu spuštěna.

Toto je pracovní materiál, ne důkaz `FIXED`.

---

## Nezávislý review: povinné blokátory

Každou položku klasifikuj `CONFIRMED`, `NOT_REPRODUCIBLE`, `FIXED`, `DEFERRED_BY_DECISION` nebo `BLOCKED_BY_SAFETY` a přilož důkaz.

### SEC-01-A — symlink samotného asset rootu

Současná logika může canonicalizovat `dist/assets` a jeho externí symlink target přijmout jako nový trusted base. Oprava musí:

1. canonicalizovat trusted `dist`;
2. odvodit `assets` z canonical `dist`;
3. canonicalizovat `assets`;
4. vyžadovat `canonical_assets.relative_to(canonical_dist)`;
5. až potom řešit request candidate;
6. všechny chyby/escape vracet jako uniformní 404.

Nepoužívej string `startswith`, `commonprefix`, samotný `normpath`, `abspath` ani `secure_filename` jako containment.

### SEC-01-B — HTTP canary je false-green

Fixture má secret v `tmp/outside-secret.txt`, ale jeden `..` z `tmp/dist/assets` míří do `tmp/dist/outside-secret.txt`. Vytvoř oddělený sentinel v `dist/` pro single-parent traversal a druhý mimo `dist` pro vícenásobný/SPA traversal. Route test musí prokazatelně selhat na původním handleru. Přidej route-level sibling-prefix `assets-evil` důkaz.

### SEC-01-C — entrypoint test je substringový

Komentář, dead call nebo následné přepsání proměnné by mohly projít. Použij AST/dataflow bez projektového importu nebo bezpečně izolovaný `runpy` s fake app. Prokaž, že návrat validatoru bez přepsání dominuje `app.run()` a je přesně jeho `host=` argumentem.

### SEC-01-D — chybí no-argument env cesta

Nastav syntetické env, například `DASHBOARD_BIND_HOST=0.0.0.0` a `DASHBOARD_SECURITY_ENABLED=0`, pak zavolej `resolve_bind_host()` bez argumentu a očekávej fail-closed. Stejně pokryj non-loopback + security ON + missing/unreadable token.

### SEC-01-E — `localhost` fail-open

Insecure local-dev režim má povolit jen numerické adresy, pro které `ipaddress.ip_address(...).is_loopback` platí. `127.0.0.1` a `::1` povol; literal `localhost` bez ověření všech resolved adres ne. Bracketed IPv6 bezpečně normalizuj nebo odmítni. Nezaváděj DNS side effect.

### SEC-01-F — systemd test nemodeluje efektivní base unit

Parser musí ignorovat komentáře, respektovat sekce, split první `=`, zachovat prázdné capability hodnoty a vyhodnotit `Environment=` přes `shlex.split(posix=True)` s last-wins semantics. Modeluj `EnvironmentFile`, `PassEnvironment`, `UnsetEnvironment`, nebo asertuj jejich absenci. Netvrď live effective config bez drop-in a host důkazu.

### SEC-01-G — credential kontrakt nesedí

Unit používá ID-only `LoadCredential=dashboard_api_token`, zatímco známý restore workflow očekává `/etc/cryptomaster/dashboard_api_token`. Vyber a dokumentuj buď explicitní source `dashboard_api_token:/etc/cryptomaster/dashboard_api_token`, nebo skutečně provisionovaný systemd credential store. Nehádej VPS stav. Chybějící token nesmí být maskovaný zeleným `/healthz` a 503 na všem užitečném.

### SEC-01-H — auth/bind hardening odřízne klienty

Statický review ukazuje, že browser/React/legacy fetchy neposílají Bearer token, script asset requesty nemají token mechanismus, historický Android používá veřejné `http://IP:5001` a restore workflow kontroluje protected endpoint bez tokenu. Proto:

- neblokuj okamžitý path fix na migraci;
- neslučuj path fix s neověřeným exposure rolloutem;
- připrav rozhodnutí mezi loopback + autentizovaný HTTPS proxy/VPN, klientskou Bearer migrací nebo jiným schváleným modelem;
- bez rozhodnutí označ auth/bind/systemd rollout `DEFERRED_BY_DECISION` nebo `BLOCKED_BY_PREFLIGHT`;
- nic nenasazuj.

### SEC-01-I — DynamicUser neřeší read ACL

Dynamic identity sama nezaručí read/traverse práva ke kódu, venv, cache SQLite, learning JSON a position state. Bez host preflightu nelze provozuschopnost potvrdit. Neměň user/group/ACL v této session. Dokumentuj stabilní identitu, potřebné read paths, credential a rollback.

### SEC-01-J — reálné Flask a symlink testy byly skipped

Při předání lokální Python neměl Flask/Werkzeug a Windows symlink creation vracel `WinError 1314`. Neinstaluj závislosti ze sítě. Pokud schválené lokální prostředí není k dispozici, připrav přesný Linux/CI command, označ WSGI/routing/middleware/symlink/FIFO `NOT_RUN` a status nejvýše `PARTIAL`.

### SEC-01-K — test import side effects

`dashboard_web` importuje `readiness_monitor`; jiný suite může na module scope importovat `local_persistent_cache`, který inicializuje SQLite. Fixture stubbing je pozdě, pokud je modul už v `sys.modules`. Nové testy nesmějí projekt importovat při collection. Preferuj AST; integrace pouze v izolovaném subprocess/temp copy s guardy před prvním importem.

### SEC-01-L — residual TOCTOU

Mezi `resolve/is_file` a `send_file` zůstává lokální symlink-swap okno. Buď implementuj přiměřené fd/no-follow řešení, nebo residual výslovně dokumentuj a požaduj immutable/read-only asset tree + non-root mitigaci. Canonical check sám TOCTOU neeliminuje.

### SEC-01-M — příliš široké Windows/device tvrzení

Deny-list nemusí pokrývat `CONIN$`, `CONOUT$`, superscript COM/LPT a whitespace/dot/device varianty. Produkce je Linux. Buď validaci a testy doplň, nebo zuž deklarovaný invariant na prokázanou POSIX boundary a explicitně odmítané cross-platform syntaxe.

### SEC-01-N — error-contract změny mimo úzký sink

Readiness/learning exception payloady byly změněny na stabilní kódy. Ověř behavioral injected-exception testem; grep jediného zápisu není důkaz. Změnu zdokumentuj jako security-adjacent contract změnu, nebo ji odděl, pokud tím nepřepíšeš cizí práci. Žádný broad refactor.

---

## Povinný technický kontrakt

1. **SPA route nikdy neotevírá request path.** Smí servírovat jen pevný trusted `index.html`; asset namespace je 404.
2. **Asset je existující regular file pod canonical `dist/assets`.** Prokaž `canonical_assets relative_to canonical_dist` i `canonical_candidate relative_to canonical_assets`.
3. **Lexical i canonical ochrana.** Safe join/segment validation + `resolve(strict=True)` + `relative_to()` + `is_file()` + stream response.
4. **Auth-independent boundary.** Stejná ochrana při auth OFF i ON.
5. **Uniformní 404 bez disclosure.** Žádný secret, requested filename, absolute path nebo exception text.
6. **Legitimní kontrakt zachován.** Nested JS/CSS/binary zůstávají byte-identical, správný Content-Type; HEAD/conditional request access nerozšíří.

Samotný `safe_join` nestačí proti symlinkům. Samotný auth, systemd hardening nebo proxy normalizace nejsou root-cause fix.

---

## Povinná regresní matice

Všechny soubory a tokeny jsou syntetické a pouze v temp rootu.

### A. AST/pure testy bez projektového importu

- validní `app.js`, nested asset a validní `app..js`;
- `../secret`, multi-traversal, mixed/backslash traversal;
- POSIX absolute, Windows drive, UNC, NUL;
- sibling-prefix `assets-evil`;
- missing, directory, permission failure;
- broken/final/intermediate symlink a symlink loop, pokud platforma dovolí;
- symlink samotného `dist/assets` mimo `dist`;
- AST důkaz, že obě route bodies nemají request-controlled file sink;
- AST/dataflow důkaz entrypoint validatoru.

### B. Reálné Flask/Werkzeug testy — povinné pro `COMPLETE`

- validní JS/CSS/binary/nested asset 200;
- `/v2/foo` pouze trusted index;
- generic asset namespace nikdy není SPA fallback;
- direct decoded traversal;
- `%2e%2e%2fsecret`, `sub%2f..%2f..%2fsecret`, `..%5csecret`;
- encoded absolute/drive varianty;
- `%252e%252e%252fsecret` se nedekóduje podruhé;
- sentinel v `dist` i mimo `dist` nikdy neunikne;
- root/final/intermediate symlink escape;
- missing, directory, FIFO, loop;
- HEAD a conditional request;
- auth OFF i ON;
- auth ON: missing/wrong token 401, valid token + valid asset 200, valid token + traversal 404;
- žádný response/log disclosure.

Pokud dependencies nebo symlink capability chybí, test transparentně skipni, ale výsledek nejvýše `PARTIAL`.

### C. Bind/auth matice

- numeric `127.0.0.1` a `::1` + explicit security OFF jsou local-dev validní;
- prázdný host vede na numeric loopback default;
- `localhost` bez bezpečného resolve důkazu není insecure loopback;
- `0.0.0.0`, `::`, public IP/hostname + security OFF fail-closed;
- non-loopback + security ON + missing/unreadable token fail-closed před bindem;
- non-loopback + security ON + syntetický temp token validní;
- typo security value nesmí otevřít listener;
- auth-disable nesmí obejít security-enabled non-loopback;
- no-argument env call path je pokrytá;
- token compare zůstává constant-time.

### D. Tracked systemd base-unit test

Testuj skutečné aktivní direktivy, ne komentáře. Pokud hardened unit zůstane v diffu, ověř explicitní identity model, bind/auth env bez konfliktů, credential source, `NoNewPrivileges`, `PrivateTmp`, `ProtectSystem`, `ProtectHome`, `RestrictSUIDSGID`, prázdné capability sety, `UMask`, deklarované read/write paths a absenci neočekávaných env overrides. Uveď, že to není live host/drop-in důkaz.

### E. Budoucí produkční preflight — pouze dokumentace

Sepiš, ale nespouštěj: existence identity/group, read/traverse ACL, venv/kód/data přístup, credential source/mode, `$CREDENTIALS_DIRECTORY`, token-aware probe, browser/React/Android/proxy kompatibilita, firewall/listener audit, cílová systemd verze, `systemd-analyze verify`, rollback trigger.

---

## Povinné pořadí práce

### Fáze 0 — statický baseline

- přečti `AGENTS.md` a odkazované instrukce;
- zachyť status a scoped diff;
- zmapuj import-time side effects bez importu;
- potvrď ownership hranice dirty změn.

### Fáze 1 — false-green testy bez importu

- oprav sentinel levels;
- přidej root asset symlink;
- nahraď substring entrypoint kontrolu AST/dataflow;
- doplň env/no-argument test;
- zpřesni systemd parser;
- odstraň collection-scope projektové importy.

Prokaž, že testy by selhaly na původním zranitelném tvaru. Pokud bezpečný red run nejde, použij statickou mutant/AST evidenci a označ omezení.

### Fáze 2 — minimální route root-cause fix

- oprav canonical `dist` → `assets` vztah;
- zachovej fixed SPA index, candidate containment, regular-file check a streamování;
- neřeš zranitelnost pouze auth vrstvou;
- minimalizuj nesouvisející změny.

### Fáze 3 — bind/auth validátor

- numeric-loopback kontrakt;
- actual env call path;
- fail-closed non-loopback;
- jen syntetický token;
- žádný klientský rollout bez rozhodnutí.

### Fáze 4 — systemd rozhodnutí

Z důkazů zvol:

1. okamžitý path fix a auth/unit rollout odložený; nebo
2. unit změny ponechané jako `NOT_DEPLOYABLE` bez client/provisioning/ACL preflightu.

Nikdy neoznač neověřený unit jako produkčně ready a nic nenasazuj.

### Fáze 5 — bezpečné ověření

- nejdřív AST/pure tests;
- dynamika pouze po splnění hard stopu;
- žádný síťový install;
- před/po metadata gate;
- `git diff --check` a scoped statické kontroly;
- žádný test proti workspace runtime DB.

### Fáze 6 — dva nezávislé review průchody

1. adversarial threat review všech request → file sink cest;
2. test-quality review zaměřené na false-green, skipy a import side effects.

### Fáze 7 — dokumentace

Aktualizuj `docs/remediation/AUDIT_REMEDIATION_REPORT.md` a `docs/remediation/ROLLBACK.md` pouze podle ověřeného výsledku. `ADR_MARKET_CONTRACT.md` a `LEARNING_STATE_MIGRATION.md` nech beze změny kromě nezbytného odkazu.

Odděl route fix, auth/bind hardening, klientskou migraci, credential provisioning, identity/ACL, deployment preflight, residual TOCTOU a testy `PASS/FAIL/SKIP/NOT_RUN`.

---

## Inherited test evidence — neopakuj ji jako vlastní výsledek

Původní red run:

```text
python -m pytest tests/test_dashboard_auth.py tests/test_sec_01_dashboard_boundary.py -q -p no:cacheprovider --tb=short
20 failed, 10 passed, 7 skipped, 35 errors
```

Po rozpracované implementaci:

```text
tests/test_dashboard_auth.py: 29 passed, 6 skipped
tests/test_sec_01_dashboard_boundary.py: 43 passed, 40 skipped
combined: 74 passed, 46 skipped
AST parse: AST_OK 6
```

Toto není plná verifikace. Skips zahrnují Flask/Werkzeug routing, middleware a symlink/FIFO důkazy. Po poslední AST změně boundary testu se sada znovu nespustila. Po testech se změnila runtime metadata, proto byla další dynamika zastavena.

---

## Stavová pravidla

### `FIXED`

Pro source boundary pouze pokud oba původní sinky zmizely, asset-root i descendant confinement je správný, testy nejsou false-green, relevantní bezpečná sada prošla a nedošlo k runtime mutaci.

### `PARTIAL`

Pokud source fix vypadá správně, ale Flask/WSGI nebo symlink integrace je skipped/not run, případně auth/bind/systemd rollout zůstává rozhodnutím či provisioning blockerem.

### `BLOCKED_BY_SAFETY`

Pokud test vyžaduje rizikový import, izolaci nelze prokázat nebo se runtime metadata znovu změní.

Bez důkazu nepiš „všechny testy prošly“, „produkce je zabezpečená“, „credential je provisioned“, „non-root má správná ACL“ ani „SEC-01 COMPLETE“.

---

## Zakázané zkratky

Jako jedinou ochranu nepoužívej `os.path.join`, `normpath`, `abspath`, string `startswith`, `commonprefix`, `secure_filename`, blacklist `../`, auth middleware, systemd sandbox, reverse-proxy normalizaci ani dvojité URL-decode. Neprováděj broad refactor ani framework/server migraci bez nutnosti.

---

## Povinná závěrečná zpráva v češtině

```markdown
# Výsledek SEC-01 nápravy

Status: FIXED | PARTIAL | BLOCKED_BY_SAFETY
SEC-01 source boundary: FIXED | PARTIAL | NOT_FIXED
Auth/bind rollout: READY | DEFERRED_BY_DECISION | BLOCKED_BY_PREFLIGHT
Deployment performed: NO

## Potvrzený root cause
- přesná route/sink cesta
- CWE a dopad
- statický a dynamický důkaz

## Implementované změny
| Soubor | Změna | Důvod | Finding ID |

## Neimplementované nebo blokované části
| Položka | Status | Přesný důvod | Potřebné rozhodnutí/důkaz |

## Bezpečnostní invarianty po opravě
- každý invariant: PASS | PARTIAL | NOT_RUN

## Ověření
| Přesný příkaz | Výsledek | Pass | Fail | Skip | Poznámka |

## Import/runtime integrita
- metadata před/po
- zda byl proveden projektový import
- zda vznikla neočekávaná změna
- potvrzení bez cleanup/restoration

## Systemd a klientský kontrakt
- tracked unit stav
- credential source
- browser/React/Android/proxy kompatibilita
- host preflight status

## Rollback
- code boundary
- config boundary
- co se nesmí vrátit k vulnerable variantě

## Residual risks
- TOCTOU
- skipped platform/integration tests
- live reachability a host ACL uncertainty

## Změněné soubory v této session
- jen soubory skutečně změněné Claudem

## Zachované cizí změny
- potvrzení bez přisvojení ownershipu

real orders sent = 0
external production calls = 0
production writes = 0
deployment actions = 0
git commits/pushes = 0
runtime cleanup/migration actions = 0
```

Pokud se změnila lokální runtime metadata, přidej:

```text
unexpected local runtime mutation observed = YES
causality proven = YES/NO
```

Nezaměňuj lokální neočekávanou mutaci s produkčním zápisem, ale incident neskrývej.

---

## Definition of Done

1. Žádná produkční ani git-index změna.
2. Cizí dirty změny zachovány.
3. Oba arbitrary-read sinky odstraněny.
4. `assets` root nemůže symlinkem uniknout mimo trusted `dist`.
5. Canary skutečně reprodukují původní sink.
6. SPA route nikdy neotevírá request-selected path.
7. Bind validator je fail-closed a pokrývá actual env path.
8. Auth/bind/systemd deployment není falešně prohlášen ready.
9. Skips a blockers jsou explicitní.
10. Remediation report a rollback odpovídají důkazům.
11. Žádný runtime cleanup nebo migration.
12. Finální status odpovídá důkazům, ne množství kódu.

Pokud body 3–5 nelze bezpečně dynamicky ověřit kvůli import-time side effectu nebo chybějícím dependencies, dokonči maximální statickou opravu a skonči `PARTIAL` nebo `BLOCKED_BY_SAFETY`. To je správnější než false-green `COMPLETE`.
