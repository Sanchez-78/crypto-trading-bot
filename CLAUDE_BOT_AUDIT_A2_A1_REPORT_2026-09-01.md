> ## ⚠️ TENTO DOKUMENT MÁ DVĚ ČÁSTI — ČTI OBĚ
>
> **Část I (sekce 1–12 + Dodatek)** vznikla **bez** přístupu k produkční databázi.
> Je to *analytický kontrakt a hypotézy*.
>
> **Část II překonává tyto konkrétní části Části I** (čti je jen s Částí II
> v ruce):
>
> | místo v Části I | co je překonáno |
> |---|---|
> | hlavička „Typ relace: … **bez SSH**" | SSH byl následně autorizován |
> | §1 status blok (`live verification = NOT_VERIFIED`) | → **II.1** |
> | §11 counters (`SSH sessions = 0`, `databases opened = 0`) | → **II.11** |
> | §4.1 denominator „29,5–32,2 %" | **metodická chyba** → **II.4** (správně 32,16 %) |
> | §4.2b/§4.4 hypotéza **H1b** | **chybná predikce** → **II.5.3** |
> | §4.5 „K2 … směs" a rekonstruovatelnost | → **II.5.3**, **II.5.4** |
> | §5.2–5.5 (desítky buněk `NOT_RUN`) | vyplněno → **II.6** |
> | §5.6 bod 3 (drift 11,2–12,1×) | → **II.4** (správně 12,1×) |
> | §6.1–6.6 `A_STRICT_TAKE` caveaty | → **II.7** (ρ **změřeno**) |
> | §7 packety B1/B2 | → **II.8** (oba na `NO-GO`) |
> | §12 kroky 1–3 | **provedeny** → **II.12** |
> | §1 „Hlavní analytický nález" (dvouvětvení `P0_GATE`) | polovina (H1b) vyvrácena → **II.5.3** |
>
> **Část II (na konci souboru)** vznikla **s** autorizovaným read-only SSH
> přístupem k produkční `cache.sqlite`. **Kde se Část I a Část II rozcházejí,
> platí Část II.** Část I je ponechána beze změny záměrně — je auditní stopou
> toho, co bylo předpovězeno, než byla data vidět.
>
> **Nejdůležitější výsledek Části II:** `A_STRICT_TAKE` **není edge**. Kritérium,
> které si Část I sama stanovila (ρ ≥ 0,25 zabíjí tvrzení „SOLUSDT WR > 50 %"),
> bylo změřeno na **ρ = 0,494** a **vystřelilo**.

---

# CryptoMaster — A2 (`bucket=None` forenzika) + A1 (transparentní metriky) — report

**Datum:** 2026-09-01
**Navazuje na:** `BOT_COMPLETE_AUDIT_AND_PATH_TO_GOAL_2026-09-01.md`
**Zadání:** `CLAUDE_BOT_AUDIT_PATH_TO_GOAL_PROMPT_2026-09-01.md`
**Typ relace:** report/research-only, bez SSH, bez deploymentu, bez zásahu do zdrojového kódu

---

## 1. Status a scope

```text
overall engineering status = PARTIAL
measurement remediation    = REPORT_ONLY | PARTIAL
strategy remediation       = NOT_RUN
REAL trading               = ABSOLUTE NO-GO
deployment                 = NOT_RUN
live verification          = NOT_VERIFIED
```

Blok výše je převzat doslova ze zadání (§8). Zadání u druhé řádky nabízí volbu;
tato relace ji rozhoduje takto:

```text
measurement remediation = PARTIAL
  (nikoli REPORT_ONLY: kontrakt A2/A1 byl navržen v plném rozsahu, ale
   row-level ověření je NOT_RUN — viz 9.1)
```

### Co tato relace udělala

- Zafixovala **analytický kontrakt** pro A2 (zdroj řádků, dedupe, precedence mezi
  stores, taxonomie kategorií) — sekce 3.
- Ze **statického kódu v pracovním stromu** identifikovala tři konkrétní,
  falsifikovatelné hypotézy původu `bucket=None` (H1a / H1b / H2), všechny
  s citací `file:line` — sekce 4.
- **Hlavní analytický nález:** `P0_GATE` admission cesta se větví na dvě
  strukturálně odlišné signatury, přičemž jedna z nich (**H1b**, strict-EV
  passing) produkuje „zcela netagované" řádky **i dnes, po opravě atribuce, a
  přitom nejde o chybu**. Kategorie „3 607 netagovaných" je tedy **směs dvou
  nesouvisejících populací**, ne jeden historický artefakt — sekce 4.2b.
- Zjistila, že **admission path marker není v `closed_trades` persistován**
  vůbec, což je strukturální limit celé fáze A2 — sekce 3.5b.
- Našla **tři chyby/nekonzistence v samotném vstupním auditu** (nesouhlasící
  denominator, definičně vadný cross-store join, porušení vlastního
  charter-gate) — sekce 4.1, 3.4, 6.
- Navrhla **reportovací kontrakt A1** se čtyřmi vzájemně disjunktními pohledy —
  sekce 5.
- Vydala **decision packety B1/B2/B3** — sekce 7.

### Co tato relace NEudělala (a proč)

Relace **nemá SSH ani přístup k produkční `local_learning_storage/cache.sqlite`**
na Hetzneru — zadání to v sekci 2 výslovně zakazuje. Veškerá row-level
rekonciliace, kterou fáze A2 vyžaduje (§4 zadání: „pro každý `bucket=None` row
zjisti symbol, side, entry/close čas, exit reason, source/paper_source, admission
route, regime, TP/SL profile…"), proto **nebyla provedena** a je označena
`NOT_RUN`. Nebyla nahrazena odhadem z agregátů. Terminální výsledek je `PARTIAL`
podle §9 zadání, ne předstírané uzavření.

**Nebyla otevřena žádná SQLite databáze**, ani lokální. V pracovním stromu
existuje `local_learning_storage/cache.sqlite` (172 KB, mtime 2026-09-01 09:04),
ale (a) zadání zakazuje sahat na databáze a WAL/SHM a pouhé otevření SQLite může
vytvořit `-wal`/`-shm` soubory, tedy runtime zápis; (b) 172 KB je o řády méně,
než by odpovídalo 13–15 tisícům obchodů — je to **lokální vývojový artefakt, ne
produkční databáze**, ze které auditní čísla pocházejí. Dotaz na ni by nedal
odpověď na položenou otázku a zároveň by mohl vyrobit zavádějící číslo. Obojí
nezávisle vede k `NOT_RUN`.

---

## 2. Source / data identity a provenance

### 2.1 Code identity

| Položka | Hodnota | Provenance |
|---|---|---|
| repo | `C:\Projects\CryptoMaster_srv` | `CURRENT_OBSERVED` |
| branch | `main` (sync s `origin/main`) | `CURRENT_OBSERVED` |
| HEAD | `f72f659` — *„Cycle 200: dispatched bot-audit A2/A1 followup"*, 2026-09-01 10:19:47 +0200 | `CURRENT_OBSERVED` |
| pracovní strom | 13 modified + 1 deleted + 22 untracked (mimo tento report); `git status --porcelain` hlásí 23 `??` včetně něj — nesouvisející souběžná práce jiných relací | `CURRENT_OBSERVED` |
| **běžící produkční SHA** | — | **`NOT_VERIFIED`** (vyžaduje SSH) |

> Pracovní strom **není** identický s běžícím produkčním kódem. Modifikovaný
> `src/services/paper_trade_executor.py` je právě soubor, ze kterého tento report
> čte statické definice. Všechny code-citace níže se proto vztahují k **HEAD
> pracovního stromu**, nikoli prokazatelně k tomu, co běželo v době vzniku
> auditních čísel. Tato relace nic v něm neupravila.

### 2.2 Provenance vstupních čísel

Všechna kvantitativní tvrzení vstupního auditu jsou zde vedena výhradně jako
`REPORTED`. Pocházejí z živých SQL dotazů spuštěných v **jiné relaci** proti
produkční `cache.sqlite`; tato relace je nemohla a nesměla znovu ověřit.

| Tvrzení | Hodnota | Provenance |
|---|---|---|
| recent-100 WR | 21–25 % (audit §2.1: 23,0 %) | `REPORTED` |
| lifetime PF | 0,667; expectancy −0,0282 | `REPORTED` |
| lifetime denominator (audit §2.1) | 14 792 | `REPORTED` |
| lifetime denominator (audit §2.4) | 13 587 | `REPORTED` |
| `bucket=None` lifetime | 4 369 | `REPORTED` |
| `bucket=None` sub-split | 3 607 netagováno / 762 `paper_evidence_collection` | `REPORTED` |
| 24h bucket tabulka | 459/181/44/7/3, součet 694 | `REPORTED` |
| `A_STRICT_TAKE` lifetime | n=1 665, WR 48,8 %, PF 1,191, +33,71 pp | `REPORTED` |
| `A_STRICT_TAKE` symbol split | SOL 858 / ETH 429 / ADA 378 | `REPORTED` |
| exit rozklad lifetime | TIMEOUT 74 % / SL 15 % / TP 11 % | `REPORTED` |

Odvozená čísla v sekcích 4.1 a 6 vznikla **výhradně aritmetikou nad těmito
`REPORTED` vstupy** (skript v sekci 10). Dědí proto status `REPORTED` a jsou
značena `DERIVED_FROM_REPORTED`. **Žádné z nich není `CURRENT_OBSERVED`.**

### 2.3 Statické zdroje (skutečně ověřené v této relaci)

Následující je `CURRENT_OBSERVED` — jde o obsah souborů v pracovním stromu,
přečtený v této relaci:

| Soubor | Co z něj bylo použito |
|---|---|
| `src/services/local_persistent_cache.py:49–133` | schéma `closed_trades`, migrace atribučních sloupců |
| `src/services/local_persistent_cache.py:289–377` | `save_closed_trade()` — jediný writer atribuce |
| `src/services/local_learning_storage.py:96–120` | schéma tabulky `trades` (druhý store) |
| `src/services/paper_trade_executor.py:398–445` | `_log_trade_to_sqlite()` — writer druhého store |
| `src/services/paper_trade_executor.py:354–374` | P1.1AW komentář: unbucketed `P0_GATE` cesta |
| `src/services/paper_trade_executor.py:1650–1655` | `bucket = training_bucket or explore_bucket` |
| `src/services/paper_trade_executor.py:1764–1801` | P0.3C reroute uvnitř `if reject_p0:` → `paper_source="paper_evidence_collection"` |
| `src/services/paper_trade_executor.py:2118–2149` | defaulty `learning_source="strict_ev"`, `paper_source`, `rde_decision` |
| `src/services/paper_trade_executor.py:4690–4707` | jediný `P0_GATE` call site, `extra` bez `paper_source` |
| `src/services/paper_trade_executor.py:4788–4795` | `P0_GATE` cesta nedostupná, dokud stav není `READY` |
| `src/services/portfolio_discovery.py:1` | `BASE_SYMBOLS` — 7 obchodovaných párů |
| `src/services/signal_generator.py:913–914, 1124, 1167` | druhá hodnota `learning_source` (`paper_bull_gate5_relaxed`) na `P0_GATE` cestě |
| `_workspace/42_unbucketed_duplicate_admission_fix.md` | živě ověřená atribuce `P0_GATE` cesty |
| `_workspace/50_c_neg_ev_probe_self_blocking_stall.md` | `bucket=None` jako deferred finding #1 |
| `RESEARCH_PIVOT_CHARTER.md`, `RESEARCH_FUNDING_CARRY_FINDINGS.md`, `RESEARCH_LONGHORIZON_FINDINGS.md`, `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | evidence bar, Kolo 9 verdikt |

---

## 3. Analytický kontrakt (závazný pro A2 i A1)

Tento kontrakt je **specifikace**. V této relaci **nebyl proti živým datům
spuštěn** (`NOT_RUN`).

### 3.1 Zdroj řádků (canonical row source)

**Kanonický store: `local_learning_storage/cache.sqlite`, tabulka `closed_trades`.**
Důvod: je to jediný store, který vůbec obsahuje sloupce `bucket`,
`training_bucket`, `explore_bucket`, `paper_source`, `learning_source`
(`local_persistent_cache.py:115–128`). Auditní čísla pocházejí z něj.

Žádný jiný store nesmí být použit jako zdroj bucket-atribuce — viz 3.4.

### 3.2 Canonical trade identity a dedupe

- **Klíč identity: `trade_id`.**
- `closed_trades.trade_id` má `UNIQUE` constraint (`local_persistent_cache.py:52`)
  a writer používá `INSERT OR REPLACE` (`:320`). Na úrovni tohoto storu je tedy
  **jeden řádek na `trade_id` garantován schématem**; dedupe je no-op.
- **Dedupe pravidlo pro report:** `SELECT ... GROUP BY trade_id` s výběrem řádku
  s `MAX(exit_ts)`. Musí být explicitně vykázáno, kolik řádků dedupe odstranil
  (očekávání: 0; jakékoli nenulové číslo znamená porušený invariant schématu a
  musí být eskalováno, ne tiše zahozeno).
- **Řádky s `trade_id IS NULL`** nelze deduplikovat. Musí být počítány zvlášť a
  vykázány jako vlastní podkategorie (`unqualified_no_identity`), nikoli sloučeny.
  Počet: `NOT_RUN`.
- **Duplicitní ekonomické obchody** (dva různé `trade_id`, tentýž signál —
  historicky doložený jev, `_workspace/41`, `_workspace/42`) **NEJSOU** tímto
  dedupe odstraněny a odstraněny být nemají: byly to reálně otevřené a uzavřené
  paper pozice. Jejich vliv se řeší v A1 jako pre/post-fix rozdělení (5.6), ne
  jako dedupe.

### 3.3 Denominator

```text
D_total    = COUNT(DISTINCT trade_id) FROM closed_trades     -- po dedupe, bez filtru
D_window   = D_total omezeno na [t_from, t_to) podle exit_ts  -- okno vždy uvedeno
D_nobucket = řádky z D_window, kde bucket je "missing" dle 3.5
```

Invarianty, které musí platit v každém reportu:

```text
I1:  N(BLENDED_ALL_CLOSED) == D_window
I2:  N(REAL_SIGNAL_QUALIFIED) + N(EXPLORATION_AND_CONTROL)
       + N(UNKNOWN_ATTRIBUTION) == D_window
```

**Pohled 1 je nadmnožina pohledů 2–4, ne jejich sourozenec.** Součet všech čtyř
pohledů je `2 × D_window` — invariant se tedy vyhodnocuje jako I1 a I2 zvlášť.
(Oprava: dřívější znění tohoto reportu uvádělo chybně jediný součet přes všechny
čtyři pohledy.)

**I2 platí jen při splnění dvou podmínek — obě musí být explicitně ověřeny:**

**(a) Úplnost (riziko podpočtu).** Pohledy 2 a 3 jsou uzavřené allowlisty
(5.3, 5.4) a pohled 4 pokrývá jen missing/prázdné/`UNKNOWN`. Jakýkoli **jiný,
dosud nevyjmenovaný název bucketu** by nespadl do žádného pohledu. Že je výčet
šesti bucketů v 5.3+5.4 vyčerpávající, je **`NOT_VERIFIED`** — ověřuje se
dotazem `SELECT DISTINCT bucket FROM closed_trades` (`NOT_RUN`). Selhání se
**nesmí** řešit rozšířením některého allowlistu; nový název patří nejprve do
4. pohledu a rozhodnutí o jeho zařazení je samostatný krok.

**(b) Vzájemná disjunktnost (riziko dvojího započtení).** Pohledy 2–4 musí být
párově disjunktní. Netriviální případ: řádek s `trade_id IS NULL` **a zároveň**
`bucket = 'A_STRICT_TAKE'` by splňoval definici pohledu 2 i pohledu 4 (5.5
zahrnuje `trade_id IS NULL`). **Precedence je pevná: chybějící identita vítězí** —
takový řádek patří výhradně do pohledu 4, podkategorie
`unqualified_no_identity`, protože bez identity ho nelze deduplikovat ani
připojit k žádné metrice.

**(c) Návaznost na `D_total`.** `D_total = COUNT(DISTINCT trade_id)` řádky
s `trade_id IS NULL` **nezapočítá** (SQLite je v `COUNT(DISTINCT)` ignoruje).
`D_window` je proto nutné počítat jako
`COUNT(DISTINCT trade_id) + COUNT(*) FILTER (WHERE trade_id IS NULL)`, jinak I2
nemůže nikdy vyjít, pokud takové řádky existují. Jejich počet je `NOT_RUN`
(3.2); pokud je nulový, (b) i (c) jsou bezpředmětné — ale to je nutné **ověřit,
ne předpokládat**.

### 3.4 Precedence mezi stores — a proč je cross-store recovery ZAKÁZANÁ

Existuje druhý store: `local_learning_storage/learning_database.sqlite`, tabulka
`trades` (`local_learning_storage.py:96–120`), zapisovaný z
`paper_trade_executor.py:_log_trade_to_sqlite()` (`:398–445`).

**Nález (statický, `CURRENT_OBSERVED`): tento store nelze použít k doplnění
chybějící atribuce, a naivní join by aktivně lhal.**

1. Tabulka `trades` **nemá sloupec `bucket` ani `training_bucket` ani
   `explore_bucket`** — schéma je nemá vůbec (`local_learning_storage.py:96–120`).
   Cross-store recovery bucketu je tedy strukturálně nemožná.
2. Sloupec `learning_source` v této tabulce je zapisován jako **hardcoded
   literál `'paper_training_sampler'`** — `paper_trade_executor.py:437` předává
   konstantu, ne hodnotu z obchodu. Každý paper obchod, bez ohledu na skutečnou
   admission cestu, tam má tuto hodnotu.

> **Důsledek:** join `closed_trades LEFT JOIN trades USING(trade_id)` za účelem
> „doplnění atribuce" by **100 % netagovaných obchodů falešně přiřadil training
> sampleru** — přesně ten druh silent imputation, který §4 zadání zakazuje. Tento
> join se nesmí v žádné podobě objevit v A1 metrikách.

**Precedence je tedy jednoprvková:** `closed_trades` je jediný autoritativní
zdroj atribuce. Firestore kolekce (`trades`, `audits`) jako třetí potenciální
store: `NOT_RUN` — vyžaduje credentials, zadání zakazuje.

### 3.5 Rozlišení „missing" — čtyři odlišné stavy, nesmí se slévat

| Stav | SQL predikát | Význam | Smí se sloučit? |
|---|---|---|---|
| `NULL` | `bucket IS NULL` | sloupec nebyl zapsán | ne |
| prázdný řetězec | `bucket = ''` | zapsáno prázdno | ne |
| literál `"UNKNOWN"` | `bucket = 'UNKNOWN'` | zapsán explicitní fallback — **existence v `closed_trades` `NOT_VERIFIED`**, viz níže | ne |
| `paper_evidence_collection` | `bucket IS NULL AND paper_source = 'paper_evidence_collection'` | bez bucketu, ale se známým source | ne |

`bucket IS NULL` a `bucket = 'UNKNOWN'` mají **různý informační obsah**: první
znamená „nikdo nezapsal", druhá „writer aktivně zapsal fallback". Slití obou by
zamaskovalo, které z hypotéz sekce 4 platí. Vstupní audit toto rozlišení
neuvádí — zda jeho „`bucket=None`" znamená `IS NULL`, nebo
`IS NULL OR = '' OR = 'UNKNOWN'`, je `NOT_VERIFIED`.

**Poznámka k původu `'UNKNOWN'`:** fallback `... or "UNKNOWN"` existuje
v `paper_trade_executor.py:2903`, ale ten je uvnitř
`_canonical_closed_paper_trade()` (definice `:2870`) — funkce na learning cestě,
**která do `closed_trades` nezapisuje**. Jediný writer `closed_trades` je
`local_persistent_cache.save_closed_trade()` a ten žádný `"UNKNOWN"` fallback
nemá (`:311` — čistě `or`-řetěz bez literálu). Zda se `'UNKNOWN'` v tabulce vůbec
vyskytuje (např. z historického writeru), je proto `NOT_VERIFIED`; predikát
v 5.5 ho pokrývá defenzivně.

### 3.5b Path marker NENÍ persistován (odpověď na §4 zadání)

Zadání žádá zjistit *„caller/path marker, pokud je skutečně persistován"*.
**Odpověď: není.** `reason` (tj. `"P0_GATE"`, `"RDE_TAKE"`, …) se na pozici
ukládá jako `rde_decision` (`paper_trade_executor.py:2140`), ale `INSERT` v
`save_closed_trade()` (`local_persistent_cache.py:319–332`) tento sloupec
**neobsahuje** a schéma `closed_trades` ho nemá (`:49–133`).

> **Důsledek:** admission route není v datech přímo čitelná. Každé přiřazení
> historického řádku ke konkrétní call-path je proto nutně nepřímé (přes
> `paper_source`/`learning_source`) a zůstává `INFERENCE`. Toto je strukturální
> limit fáze A2, nikoli nedostatek této relace.

### 3.6 Zakázané operace v kontraktu

- Žádné přepsání chybějící atribuce na `exploration`, `A_STRICT_TAKE` ani cokoli
  jiného.
- Žádné doplnění podle „nejbližšího" bucketu, sousedního řádku v čase, ani podle
  symbolu.
- Žádné zahození netagovaných řádků z denominatoru.
- Žádná změna denominatoru, taxonomie, nákladů, exit-pravidel ani okna kvůli
  lepšímu výsledku.

---

## 4. `bucket=None` — rekonciliace, invarianty, hypotézy

### 4.1 Rekonciliace denominatoru — audit si vnitřně odporuje

`DERIVED_FROM_REPORTED`:

```text
audit §2.1 lifetime denominator = 14 792
audit §2.4 lifetime denominator = 13 587
nevysvětlený rozdíl             =  1 205
bucket=None podíl na 13 587     = 32,16 %
bucket=None podíl na 14 792     = 29,54 %
```

**Headline „32,2 %" je závislý na volbě denominatoru a skutečný rozsah je
29,5–32,2 %.** Který denominator je správný, tato relace určit nemůže
(`NOT_RUN`). Možné příčiny rozdílu (vše `INFERENCE`, nic ověřeno): jiná tabulka,
jiné časové omezení, filtr na `exit_ts IS NOT NULL`, nebo dedupe aplikovaný jen
v jednom z dotazů. **Do rozřešení tohoto rozdílu nesmí být `bucket=None` share
uváděn jako jedno číslo.**

### 4.2 Kategorizační tabulka

Zadání (§4) žádá tabulku *deterministically attributable / ambiguous / missing*
sestavenou z **row-level** atributů. Row-level data nejsou dostupná. Níže je tedy
kategorizace na úrovni **`REPORTED` sub-splitu**, s explicitním označením, že
každá kategorie je hypotéza, ne měření:

**Kategorie jsou definovány přesně tak, jak je definuje vstupní audit — tj.
výhradně podle `paper_source`.** Jakékoli silnější tvrzení o ostatních sloupcích
je zde označeno jako `INFERENCE`, ne vloženo do definice.

| # | Kategorie (definice = audit) | n (`REPORTED`) | Status | Hypotézy původu |
|---|---|---|---|---|
| K1 | `bucket IS NULL` **a** `paper_source = 'paper_evidence_collection'` | 762 | **ambiguous** (route známa, bucket chybí) | H1a |
| K2 | `bucket IS NULL` **a** `paper_source IS NULL` („zcela netagováno") | 3 607 | **missing / směs** | H1b **+** H2 |
| — | **součet** | **4 369** | — | — |

**Invariant:** `762 + 3 607 = 4 369` — **PLATÍ** (aritmeticky, sekce 10 BLOCK 2).
Ověřen ale pouze proti `REPORTED` sub-splitu, ne proti řádkům (`NOT_RUN`).

> **Oprava proti dřívějšímu znění tohoto reportu.** K2 zde **nesmí** být
> definována jako „veškerá atribuce NULL". Audit uvádí pouze split podle
> `paper_source`; tvrzení, že jsou NULL i `source` a `learning_source`, je
> `INFERENCE`, a jak ukazuje 4.4, **je pravděpodobně nepravdivé pro část K2**.
> Kdyby se do definice vložilo, SQL v 4.5 by nevrátilo 3 607 a invariant výše by
> tiše přestal platit.

**K1 i K2 zůstávají `unqualified`.** Ani jedna nesmí bez explicitního, předem
vydaného pravidla vstoupit do strict-signal metrik. V A1 patří obě výhradně do
pohledu `UNKNOWN_ATTRIBUTION` (5.5).

### 4.2b Klíčové zjištění: `P0_GATE` cesta se větví na DVĚ různé signatury (`INFERENCE`)

Toto je hlavní analytický výsledek sekce 4 a mění čtení celé kategorie K2.

> **Status celé sekce 4.2b: `INFERENCE`.** Jednotlivé **řádky kódu** citované
> níže jsou `CURRENT_OBSERVED` (přečteny v pracovním stromu). Závěr o **chování
> za běhu** ale `CURRENT_OBSERVED` **není**, a to ze tří nezávislých důvodů:
> (a) identita pracovního stromu s běžícím produkčním SHA je `NOT_VERIFIED`
> (2.1) a `paper_trade_executor.py` je jedním z modifikovaných souborů;
> (b) žádný řádek nebyl pozorován — veškeré SQL je `NOT_RUN`;
> (c) celá `P0_GATE` cesta je nedostupná, dokud `_PAPER_STATE_STATUS != "READY"`
> (`paper_trade_executor.py:4788–4795`), takže i její aktivita v daném období je
> `NOT_VERIFIED`.

Statický řetěz (citované řádky = `CURRENT_OBSERVED`):

1. `paper_trade_executor.py:4696–4702` — jediný `P0_GATE` call site volá
   `open_paper_position(..., reason="P0_GATE", extra={"p0_decision": decision.reason})`.
   **`extra` neobsahuje `paper_source` ani žádný bucket klíč.**
2. `:1654` — `bucket = training_bucket or explore_bucket` → `None`.
3. `:2141` — `"paper_source": extra.get("paper_source") if extra else "normal_rde_take"`.
   Protože `extra` je neprázdný dict, větev `else` se **neuplatní** →
   `paper_source = None`.
4. `:1764` — `if reject_p0:` … `:1791` — `signal["extra"]["paper_source"] =
   "paper_evidence_collection"`. **Toto přiřazení je uvnitř `if reject_p0:`.**
5. `:2123` — `"learning_source": signal.get("learning_source", "strict_ev")`.

Z toho plynou dvě strukturálně odlišné podoby téže admission cesty:

| větev | podmínka | `bucket` | `paper_source` | `learning_source` | dopadá do |
|---|---|---|---|---|---|
| **H1a** | `reject_p0 = True` → P0.3C reroute | NULL | `paper_evidence_collection` | `paper_evidence_collection` | **K1** |
| **H1b** | `reject_p0 = False` (strict EV prošlo) | NULL | **NULL** | **`strict_ev`** *nebo* jiná upstream hodnota, doloženo `paper_bull_gate5_relaxed` | **K2** |

**Poznámka k poslednímu sloupci:** `:2123` je jen **default** — uplatní se pouze
tehdy, když `learning_source` nenastavil nikdo upstream. Doložený druhý případ:
`signal_generator.py:913–914` → `:1124` → `:1167` publikuje signál
s `learning_source="paper_bull_gate5_relaxed"` přímo na tuto cestu. **Výčet
hodnot na větvi H1b tedy není uzavřený** a dotaz v 4.4 s tím počítá.

> **Zásadní důsledek (`INFERENCE`):** větev **H1b by měla produkovat řádky se
> signaturou K2 („zcela netagováno") i dnes, po opravě atribuce, aniž by šlo
> o chybu** — je to řádná signální cesta, která prostě žádný bucket nemá.
> Kategorie K2 by tedy byla **směs** dvou nesouvisejících populací, ne jedna
> homogenní skupina. Rozlišuje je `learning_source` (NULL vs. neprázdná hodnota).
> Potvrdit to musí dotaz v 4.4 (`NOT_RUN`).

### 4.3 Hypotéza H1a — K1 pochází z rerouted `P0_GATE` cesty (`INFERENCE`)

**Tvrzení:** 762 řádků K1 pochází z `_on_signal_created()` →
`open_paper_position(..., reason="P0_GATE")` s `reject_p0=True`, tedy z
admission cesty, která je **bez bucketu z konstrukce**, nikoli chybou.

**Statická opora (`CURRENT_OBSERVED`):** řetěz kroků 1–4 v 4.2b. Kombinace
`bucket` NULL **a současně** `paper_source = 'paper_evidence_collection'` je
podle kódu produkovatelná **pouze** touto větví.

**Nezávislá živá opora (`REPORTED`, jiná relace):**
`_workspace/42_unbucketed_duplicate_admission_fix.md:44–45` — reviewer živě
potvrdil, že `paper_evidence_collection` je *„the P0_GATE path's persisted
attribution"*, a tamtéž (`:24–27`) je popsána cesta *„The unbucketed path is
`_on_signal_created()` … which calls `open_paper_position(signal, price, ts,
reason=\"P0_GATE\", extra={\"p0_decision\": decision.reason})` — no bucket keys
at all"*.

> **Oprava citace proti dřívějšímu znění tohoto reportu:** výše uvedený doslovný
> citát pochází z `_workspace/42`, **nikoli** z komentáře v
> `paper_trade_executor.py:354–372`. Tamní komentář říká věcně totéž, ale jinými
> slovy (*„Those candidates are unbucketed (bucket falsy — training_bucket and
> explore_bucket both None)"*). Věcná opora platí; dřívější přiřazení citátu ke
> zdrojovému souboru bylo chybné.

**Falsifikační test (`NOT_RUN`, read-only):**

```sql
-- H1a předpovídá: K1 je časově rozprostřená (ne jedno okno), leží celá
-- POSTFIX (protože paper_source je vyplnitelný jen po opravě atribuce),
-- a nese learning_source='paper_evidence_collection' (:1781).
-- 1787049089 = 2026-08-18T10:31:29Z, ověřeno: git log --format=%at 6131899
SELECT COUNT(*)                                    AS n,
       SUM(learning_source = 'paper_evidence_collection') AS ls_matches,
       SUM(exit_ts <  1787049089)                  AS before_fix,
       SUM(exit_ts >= 1787049089)                  AS after_fix,
       SUM(exit_ts IS NULL)                        AS no_exit_ts,
       MIN(exit_ts) AS first_ts, MAX(exit_ts) AS last_ts,
       COUNT(DISTINCT date(exit_ts,'unixepoch'))   AS distinct_days
FROM closed_trades
WHERE bucket IS NULL AND paper_source = 'paper_evidence_collection';
```

**Kontrola integrity dotazu:** musí platit
`before_fix + after_fix + no_exit_ts = n`. `SUM()` ignoruje NULL porovnání,
takže bez explicitního `no_exit_ts` by řádky s `exit_ts IS NULL` z obou počtů
tiše vypadly — což 3.6 zakazuje.

H1a je **oslabena**, pokud `ls_matches < n` (kód nastavuje obě pole společně na
`:1781` a `:1791`), a **vyvrácena**, pokud `before_fix > 0` — takový řádek by
znamenal, že `paper_source` uměl zapsat i writer před opravou, což by zpochybnilo
celý datovací argument H2.

> **Poznámka k testu, který byl v dřívějším znění tohoto reportu:** navrhoval
> kontrolovat `SUM(training_bucket IS NOT NULL)`. Takový test je **tautologický
> a falsifikovat nemůže**: writer na `local_persistent_cache.py:311` zapisuje
> `_bucket = trade.get("bucket") or trade.get("training_bucket") or
> trade.get("explore_bucket")`, takže `bucket IS NULL` už samo o sobě implikuje,
> že oba ostatní sloupce byly při zápisu falsy. Nahrazeno testem výše.

### 4.4 Hypotéza H2 — řádky zapsané před opravou atribuce (`INFERENCE`)

**Tvrzení:** podmnožina K2 (3 607 řádků s veškerou atribucí NULL) byla zapsána
dřív, než `save_closed_trade()` vůbec začal atribuční sloupce zapisovat.

**Statická opora (`CURRENT_OBSERVED`):**

- `local_persistent_cache.py:103–114` — komentář v kódu: produkční `cache.sqlite`
  atribuční sloupce **měla**, ale *„`save_closed_trade()` below never wrote to
  them — every trade closed since at least 2026-08-18 06:48 UTC lost this
  attribution"*.
- Oprava je commit `6131899`, *„Fix: closed-trade attribution … silently lost on
  write to cache.sqlite"*, **2026-08-18 12:31:29 +0200 = 10:31:29 UTC**
  (`git log -- src/services/local_persistent_cache.py`).
- Před tímto commitem `INSERT` neobsahoval sloupce `source`, `bucket`,
  `training_bucket`, `explore_bucket`, `paper_source`, `learning_source` —
  všechny tedy zůstaly NULL. To je přesně podpis K2 (**veškerá** atribuce NULL,
  ne jen bucket).

**Kritická výhrada:** formulace *„since **at least** 2026-08-18 06:48 UTC"*
udává pouze **nejstarší ověřený** okamžik, nikoli začátek chyby. Skutečný rozsah
je od okamžiku, kdy byly sloupce do živé DB přidány (kód sám ho označuje za
*„some earlier, untracked point"*) — tedy **neznámý**. Rozsah H2 proto nelze
z pracovního stromu ohraničit. Čas commitu je navíc jen **dolní mez** času
deploymentu; skutečný čas nasazení je `NOT_VERIFIED`.

**Rozsah H2:** H2 vysvětluje **pouze část K2** — tu s `learning_source IS NULL`.
Zbytek K2 patří H1b (4.2b), který je legitimní a aktivní i dnes.

**Falsifikační test (`NOT_RUN`, read-only) — rozděluje K2 na H1b vs. H2:**

```sql
-- 1787049089 = 2026-08-18T10:31:29Z (čas commitu 6131899; DOLNÍ MEZ deploye).
-- OVĚŘENO: git log --format='%at' -1 6131899  ->  1787049089
-- Pozor: exit_ts je unixový čas v sekundách (time.time()), řádově 1,78e9.
SELECT CASE
         WHEN learning_source IS NULL              THEN 'H2_candidate_prefix'
         WHEN learning_source IN ('strict_ev',
                                  'paper_bull_gate5_relaxed')
                                                   THEN 'H1b_candidate_p0gate_pass'
         ELSE 'REVIEW_NEEDED:' || learning_source
       END                          AS branch,
       COUNT(*)                     AS n,
       SUM(exit_ts <  1787049089)   AS before_fix,
       SUM(exit_ts >= 1787049089)   AS after_fix,
       SUM(exit_ts IS NULL)         AS no_exit_ts,
       MIN(exit_ts) AS first_ts, MAX(exit_ts) AS last_ts
FROM closed_trades
WHERE bucket IS NULL AND paper_source IS NULL
GROUP BY branch;
```

Očekávání a jejich čtení:

| pozorování | závěr |
|---|---|
| `H2_candidate_prefix` má `after_fix = 0` | H2 potvrzena v plném rozsahu |
| `H2_candidate_prefix` má `after_fix > 0` | **skutečná anomálie** — třetí příčina, kandidát na aktivní chybu |
| `H1b_candidate_p0gate_pass` existuje i `after_fix > 0` | **očekávané a v pořádku** — H1b je legitimní cesta, ne bug |
| jakákoli větev `REVIEW_NEEDED:*` | **není automaticky defekt** — nejprve dohledat, zda daná hodnota `learning_source` není další legitimní upstream varianta (viz níže) |
| `before_fix + after_fix + no_exit_ts ≠ n` v kterékoli větvi | vadný dotaz nebo řádky bez `exit_ts`; vyřešit před interpretací |
| `n(H2_candidate) + n(H1b_candidate) ≠ 3 607` | definice K2 v auditu se liší od zde použité; rekonciliovat před dalším krokem |

> **Výčet `learning_source` na H1b větvi NENÍ uzavřený.** `learning_source` může
> být nastaven kýmkoli upstream ještě před publikací `signal_created`; default
> `"strict_ev"` (`:2123`) se uplatní jen tehdy, když to nikdo neudělal. Doložený
> druhý případ: `signal_generator.py:913–914` nastavuje
> `learning_source="paper_bull_gate5_relaxed"`, `:1124` to vlévá do signálu a
> `:1167` ho publikuje — tedy rovnou na `_on_signal_created()` → `P0_GATE`.
> Proto je větev pojmenována `REVIEW_NEEDED`, ne `THIRD_CAUSE`: nová hodnota
> vyžaduje dohledání, ne poplach. Před spuštěním dotazu doporučeno rozšířit
> `IN (...)` o všechny hodnoty, které `grep -rn "learning_source" src/` najde
> jako literály (`NOT_RUN` v této relaci).

> **Oprava proti dřívějšímu znění tohoto reportu.** Dřívější verze filtrovala
> `AND source IS NULL AND learning_source IS NULL` a tvrdila, že *„jakékoli
> `after_fix > 0` znamená aktivní chybu v současném kódu"*. To bylo **nesprávné
> a vedlo by k falešnému poplachu**: `paper_trade_executor.py:2123` nastavuje
> `learning_source` default `"strict_ev"`, takže větev H1b dnes zcela legálně
> produkuje řádky s `bucket IS NULL AND paper_source IS NULL` — post-fix, bez
> jakéhokoli defektu. Rozlišení dnes obstarává `learning_source`.

### 4.5 Co hypotézy znamenají pro obraz stavu bota — a co ne

Vstupní audit (§6, A2) uvádí jako motivaci: *„mohla by v sobě [kategorie
`bucket=None`] skrývat další reálné obchody"*.

**Pokud** H1a, H1b i H2 obstojí (všechny `NOT_RUN`), pak:

- **K1 (762)** a **část K2 odpovídající H1b** jsou reálné živé obchody na řádné
  signální cestě (P0 gate) — **ne explorace**. Ale nejsou `A_STRICT_TAKE` a
  nesmí do něj být sloučeny; jde o vlastní, dosud nepojmenovanou populaci.
- **Část K2 odpovídající H2** je populace, jejíž atribuce **nebyla nikdy do
  `closed_trades` zapsána**.

**Odpověď na motivační otázku auditu je tedy: pravděpodobně částečně ano**
(`INFERENCE`) — podle statického kódu `bucket=None` obsahuje netriviální objem
obchodů z řádné signální cesty, nikoli jen explorativní zbytky. **Není to
prokázáno**: ani jeden řádek nebyl pozorován, kolik jich je, je `NOT_RUN`, a
rozdělí to teprve SQL v 4.4.

**Co z toho ale NEplyne:** ani plné potvrzení všech tří hypotéz neposkytuje
„skrytý ziskový objem", který by šlo přičíst `A_STRICT_TAKE`. H1a/H1b jsou jiná
admission cesta s vlastním, dosud nezměřeným výkonem; jejich WR/PF je `NOT_RUN`
a není důvod předpokládat, že se podobá `A_STRICT_TAKE`.

**K rekonstruovatelnosti H2 populace — přesná formulace:**

> Atribuce H2 řádků je **nerekonstruovatelná ze samotné `closed_trades`**,
> protože tam nikdy nebyla zapsána.

To **není** totéž jako „trvale neklasifikovatelná". Dva kanály zůstávají
otevřené a oba jsou v této relaci `NOT_RUN`, nikoli vyloučené:

1. **Logy** — `local_persistent_cache.py:110–111` uvádí, že atribuce byla v
   paměti správná a *„confirmed via the `[PAPER_TRAIN_QUALITY_ENTRY]` log line"*.
   Pro řádky uvnitř retence journalu je rekonstrukce z logů technicky možná.
2. **Firestore** — jako třetí store nebyl v této relaci dosažitelný (3.4,
   vyžaduje credentials).

Realisticky bude retence journalu výrazně kratší než stáří většiny H2 řádků, takže
**praktická** návratnost je pravděpodobně nízká — ale „pravděpodobně nízká" a
„nemožná" jsou různá tvrzení a tento report smí uvést jen to první.

> **Oprava proti dřívějšímu znění tohoto reportu.** Dřívější verze tvrdila, že
> K2 je *„trvale neklasifikovatelné"* a že tento závěr *„platí bez ohledu na to,
> jak testy dopadnou"* — zároveň ale byla celá pasáž uvozena podmínkou „Pokud
> hypotézy obstojí". To bylo vnitřně rozporné (podmíněný i nepodmíněný závěr
> současně) a zároveň příliš silné ve dvou ohledech: (a) část K2 je podle 4.2b
> přiřaditelná větvi H1b, (b) rekonstrukce z logů/Firestore je `NOT_RUN`, ne
> vyloučená.

### 4.6 Explicitně zakázané závěry (§4 zadání) — potvrzeno, že nebyly vysloveny

- ❌ „`bucket=None` je určitě `A_STRICT_TAKE`" — **nevysloveno.**
- ❌ „`bucket=None` je určitě explorace" — **nevysloveno.**
- ❌ „NULL lze bezpečně doplnit podle nejbližšího bucketu" — **nevysloveno**;
  navíc v 3.4 explicitně zakázán i jediný technicky dostupný imputační join.

---

## 5. A1 — čtyři metrické pohledy (reportovací kontrakt)

Toto je **kontrakt**, ne implementace dashboardu. Oddělení metrik je čistě
reportovací a **nesmí změnit admission ani obchodní chování** — žádná z definic
níže se nesmí použít jako vstup do rozhodovací cesty.

### 5.0 Povinná hlavička u každého pohledu

Každý pohled musí vždy uvést: `N` · `WR numerator` · `WR denominator` ·
`gross_win` · `gross_loss` · `PF` · `expectancy` · `net P&L basis` ·
`TIMEOUT/SL/TP rozklad` · `symbol share` · `období` · `code identity (pre/post-fix)`.
Chybějící položka se uvádí jako `NOT_RUN` / `INCOMPLETE_DATA`, nikdy jako 0.

### 5.1 Definice `net P&L basis` (jednotná pro všechny čtyři pohledy)

```text
net_pnl = SUM(closed_trades.pnl_pct)      -- součet procentních bodů, NE složené zhodnocení
```

Sloupec `pnl_pct` je podle `local_persistent_cache.py:295–296` kanonický
`net_pnl_pct` — side-aware a **včetně nákladů**. Ale:

> **Varování, které musí být u čísla vždy uvedeno:** `+33,71 %` u `A_STRICT_TAKE`
> **není výnos 33,71 %**. Je to součet 1 665 per-trade procentních bodů, není
> složený a **není vážený velikostí pozice**. Průměr na obchod je
> **+0,0202 pp = ~2,0 bps** (`DERIVED_FROM_REPORTED`). Prezentovat tuto veličinu
> jako „+33,7 % lifetime zisk" je metric-gaming.

Size-vážená varianta (`SUM(pnl_usd)`) je definována, ale v této relaci
`NOT_RUN`.

### 5.2 Pohled 1 — `BLENDED_ALL_CLOSED`

**Definice:** všechny reconciled closed rows v okně, bez filtru. Denominator
= `D_window` (3.3). Musí vždy zobrazit podíl `unknown/unqualified` **vedle**
headline čísla, ne pod čarou.

| Pole | Hodnota | Provenance |
|---|---|---|
| N (lifetime) | 13 587 **nebo** 14 792 — nerozřešeno, viz 4.1 | `REPORTED`, sporné |
| WR numerator / denominator | — | `NOT_RUN` |
| WR | „structurally <50 %"; recent-100 = 23,0 % | `REPORTED` |
| gross win / gross loss | — | `NOT_RUN` |
| PF | 0,667 | `REPORTED` |
| expectancy | −0,0282 | `REPORTED` |
| net P&L basis | — | `NOT_RUN` (definice viz 5.1) |
| TIMEOUT / SL / TP | 74 % / 15 % / 11 % | `REPORTED` |
| symbol share | — | `NOT_RUN` |
| **podíl unknown/unqualified** | **29,5–32,2 %** | `DERIVED_FROM_REPORTED` |
| období | „lifetime", přesné hranice neuvedeny | `NOT_VERIFIED` |
| code identity (pre/post-fix) | — | `NOT_RUN` (viz 5.6, bod 1) |

**Splnění cíle: NE** (WR < 50 %, PF < 1, expectancy < 0).

### 5.3 Pohled 2 — `REAL_SIGNAL_QUALIFIED`

**Definice (pozitivní allowlist, ne negativní filtr):**

```sql
bucket IN ('A_STRICT_TAKE')
```

Zdůvodnění a hranice:

- Allowlist je **explicitní výčet**, ne „všechno, co není explorace". Negativní
  definice by automaticky vtáhla každý nový nebo netagovaný bucket do
  „real-signal" kategorie — přesně mechanismus, kterým by se metrika dala tiše
  vylepšovat.
- `A_STRICT_TAKE` je jediný bucket, který vstupní audit označuje za
  vysoko-konvikční strategii.
- **Ani K1, ani H1b část K2 do tohoto pohledu NEPATŘÍ**, přestože 4.2b ukazuje,
  že obě pocházejí z řádné signální cesty (P0 gate) a H1b dokonce z její
  strict-EV-passing větve. Zařadit je by znamenalo zpětnou imputaci. Jsou
  kandidátem na povýšení do vlastního pojmenovaného bucketu **teprve poté**, co
  bude ve zdroji zaveden explicitní tagging — a i pak jen pro obchody uzavřené
  **po** takové změně, nikdy zpětně.

| Pole | Hodnota | Provenance |
|---|---|---|
| N | 1 665 | `REPORTED` |
| WR numerator / denominator | ~813 / 1 665 | `DERIVED_FROM_REPORTED` |
| WR | 48,8 % (posl. 200: 49,0 %) | `REPORTED` |
| gross win / gross loss | 210,3 / 176,6 pp | `REPORTED` |
| PF | 1,1908 | `DERIVED_FROM_REPORTED` (audit: 1,191) |
| expectancy | +0,0202 pp/obchod = **+2,0 bps** | `DERIVED_FROM_REPORTED` |
| net P&L | +33,70 pp (součet, nesložený, nevážený) | `DERIVED_FROM_REPORTED` |
| TIMEOUT / SL / TP | 850 (+0,172 %) / 603 (−0,255 %) / 212 (+0,196 %) | `REPORTED` |
| symbol share | SOL 858 / ETH 429 / ADA 378 | `REPORTED` |
| období | lifetime, hranice neuvedeny | `NOT_VERIFIED` |
| pre/post-fix split | — | `NOT_RUN` |

**Splnění cíle: NE.**

```text
WR  leg (> 50 %) : 48,8 %  -> FAIL
P&L leg (> 0)    : +33,70 pp -> PASS  [!] viz 6.1: 101,9 % tohoto zisku je
                                          jediný symbol (SOLUSDT); ETH+ADA
                                          dohromady -0,63 pp
=> A_STRICT_TAKE jako celek cíl NESPLŇUJE (padá na WR).
```

Značka `[!]` je povinná — podle 6.6 nesmí být kladná noha cíle prezentována bez
koncentračního caveatu.

Vstupní audit formuluje `A_STRICT_TAKE` jako *„blízko cíli"* — to je korektní.
Nesmí se ale číst jako „splněno": **splněn je jeden ze dvou požadavků.**

### 5.4 Pohled 3 — `EXPLORATION_AND_CONTROL`

**Definice (explicitní výčet):**

```sql
bucket IN ('PAPER_STARVATION_DISCOVERY',      -- starvation recovery, záměrně nízko/nulo-EV
           'C_WEAK_EV_TRAIN',                 -- tréninkový sampler
           'D_NEG_EV_CONTROL',                -- kontrolní skupina, záměrně záporné EV
           'C_NEG_EV_PROBE',                  -- cold-start probe
           'P0_8_PLUS_EVIDENCE_COLLECTION')   -- bounded evidence collection
```

| Pole | Hodnota | Provenance |
|---|---|---|
| N (24h) | 459 + 181 + 3 = **643** z 694 = 92,7 % | `DERIVED_FROM_REPORTED` |
| N (lifetime) | — | `NOT_RUN` |
| WR numerator / denominator | — | `NOT_RUN` |
| WR (24h, po bucketech) | 41,6 % / 48,1 % / 33,3 % | `REPORTED` |
| gross win / gross loss | — | `NOT_RUN` |
| PF | — | `NOT_RUN` |
| expectancy | — | `NOT_RUN` |
| net P&L (24h) | −13,01 / −3,35 / −0,43 pp | `REPORTED` |
| net P&L basis | — | `NOT_RUN` (definice viz 5.1) |
| TIMEOUT / SL / TP | — | `NOT_RUN` |
| symbol share | — | `NOT_RUN` |
| období | posledních 24 h k 2026-09-01 08:00 UTC | `REPORTED` |
| code identity (pre/post-fix) | — | `NOT_RUN` (viz 5.6, bod 1) |

**Poznámky, které patří k číslu:**

- `D_NEG_EV_CONTROL` je v definici uveden, ale ve 24h tabulce auditu **má nula
  řádků** — audit §2.2 ho přesto v textu jmenuje mezi „zbytkem" objemu. Drobná
  nekonzistence vstupního auditu; zde vykázána, ne opravena.
- `C_NEG_EV_PROBE` měl k 2026-08-31 **0 uzavřených obchodů za celou historii**
  (`_workspace/50`, deploy verification). V pohledu bude tedy prázdný — a to je
  správně, ne chyba.
- **Záporný výsledek tohoto pohledu není defekt.** Tyto buckety jsou navrženy
  tak, aby ziskové nebyly. Pohled slouží k doložení, že se chovají podle návrhu.

### 5.5 Pohled 4 — `UNKNOWN_ATTRIBUTION`

**Definice:**

```sql
bucket IS NULL OR bucket = '' OR bucket = 'UNKNOWN'
   OR trade_id IS NULL          -- řádky bez identity (3.2)
```

Musí být rozpadnut na podkategorie z 3.5 a 4.2 (K1 / K2 / prázdný řetězec /
`UNKNOWN` / bez identity) **odděleně**, nikdy jako jedno číslo.

| Pole | Hodnota | Provenance |
|---|---|---|
| N (lifetime) | 4 369 | `REPORTED` |
| podíl | 29,5–32,2 % (závisí na denominatoru, 4.1) | `DERIVED_FROM_REPORTED` |
| K1 (`paper_source = paper_evidence_collection`) | 762 | `REPORTED` |
| K2 (`paper_source IS NULL`; **směs H1b + H2**, viz 4.2b) | 3 607 | `REPORTED` |
| rozpad K2 na H1b / H2 | — | `NOT_RUN` (SQL v 4.4) |
| `bucket=''` / `'UNKNOWN'` / bez `trade_id` | — | `NOT_RUN` |
| N (24h) | 44 z 694 = 6,34 % | `REPORTED` |
| WR numerator / denominator | — | `NOT_RUN` |
| WR (24h) | 29,5 % | `REPORTED` |
| gross win / gross loss | — | `NOT_RUN` |
| PF | — | `NOT_RUN` |
| expectancy | — | `NOT_RUN` |
| net P&L (24h) | −4,10 pp | `REPORTED` |
| net P&L basis | — | `NOT_RUN` (definice viz 5.1) |
| WR / PF (lifetime) | — | `NOT_RUN` |
| TIMEOUT / SL / TP | — | `NOT_RUN` |
| symbol share | — | `NOT_RUN` |
| období | lifetime + 24h řez k 2026-09-01 08:00 UTC; přesné hranice lifetime neuvedeny | `NOT_VERIFIED` |
| code identity (pre/post-fix) | — | `NOT_RUN` (viz 5.6, bod 1) |

**Tyto řádky se vykazují, nezahazují.** Nesmí být přesunuty do žádného z pohledů
1–3.

### 5.6 Povinná rozdělení, která žádný z pohledů nesmí vynechat

1. **pre/post-fix (code identity).** Historie obsahuje nejméně tyto zlomy:
   duplicitní admission (`b921d54`, `5b22812`), ztráta atribuce (`6131899`),
   admission deadlock (`fc1f73d`), `C_NEG_EV_PROBE` (`901fc39`). Agregát přes ně
   míchá **různé systémy**. Konkrétní hranice: `NOT_RUN`.
2. **live vs. research data** — čísla z `RESEARCH_*` dokumentů (backtest) se
   nikdy nesmí sčítat s live paper čísly.
3. **volume-mix drift.** `DERIVED_FROM_REPORTED`: `A_STRICT_TAKE` je
   **11,26–12,25 %** lifetime objemu (rozsah plyne ze sporného denominatoru,
   4.1: `1665/14792` vs. `1665/13587`), ale jen **1,01 %** za posledních 24 h —
   **posun 11,2–12,1×**. Lifetime agregát `A_STRICT_TAKE` byl tedy nasbírán za
   podstatně jiného admission mixu, než jaký běží teď, a **není předpovědí
   chování současné konfigurace.**
   *(Oprava: dřívější znění uvádělo jediné číslo 12,25 % / 12,1×, čímž samo
   porušovalo pravidlo z 4.1, že sporný denominator se nesmí kolabovat na jednu
   hodnotu.)*

### 5.7 Malé vzorky

U každého pohledu s `N < 200` (např. 24h řezy, `P0_8_PLUS_EVIDENCE_COLLECTION`
s n=3) se **nesmí** uvést headline „splněno". Povinně se uvádí Wilson 95% CI a
effective-N (viz 6.3).

---

## 6. `A_STRICT_TAKE` — concentration / robustness caveat

Vstupní audit označuje `A_STRICT_TAKE` za *„nejslibnější signál v celém systému"*.
Následující výhrady musí být uvedeny **vždy, když se toto číslo prezentuje**.

### 6.1 Symbolová koncentrace — porušuje projektový vlastní gate

`DERIVED_FROM_REPORTED`:

```text
A_STRICT_TAKE net celkem      = +33,70 pp
SOLUSDT                       = +34,34 pp   -> 101,9 % veškerého zisku
ETHUSDT + ADAUSDT dohromady   =  −0,63 pp
```

**SOLUSDT netvoří „většinu" zisku — tvoří víc než 100 % zisku; zbytek košíku je
kumulativně ztrátový.**

`RESEARCH_PIVOT_CHARTER.md:47` stanovuje jako závaznou součást evidence baru:
*„no symbol > 50% of profit"*.

**Přesné čtení (a jeho hranice):** tato klauzule je bod 6 charterových **OOS GO
thresholds**. `A_STRICT_TAKE` žádnou out-of-sample hranici nemá (6.5), takže
charterový gate **formálně vyhodnotit nelze** — jeho stav je `NOT_RUN`. Číslo
101,9 % je jeho **in-sample analogie**, ne verdikt gate.

Dvě další metodické výhrady k tomuto číslu:
- referenční implementace charteru počítá `max_symbol_profit_share =
  max(prof.values()) / tot` přes **příspěvky k zisku**
  (`EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md:1510`), zatímco 101,9 % je podíl na
  **netto** součtu — proto může přesáhnout 100 %;
- odchylka běží **proti** příznivému čtení, ne pro něj.

I s těmito výhradami platí věcný závěr: **zbytek košíku je kumulativně ztrátový
(−0,63 pp), takže `A_STRICT_TAKE` v žádném rozumném výpočtu není validovaný
multi-symbol edge** — je to jeden symbol plus šum. Formální rozhodnutí charter
gate ale vyžaduje OOS split (`NOT_RUN`).

### 6.2 Per-symbol WR s intervaly spolehlivosti

`DERIVED_FROM_REPORTED` (Wilson 95 %, sekce 10 BLOCK 3):

| symbol | n | WR | Wilson 95 % CI | bps/obchod | WR leg vs. 50 % |
|---|---|---|---|---|---|
| SOLUSDT | 858 | 54,1 % | [50,8 %; 57,4 %] | +4,00 | nominálně nad 50 % |
| ETHUSDT | 429 | 47,8 % | [43,1 %; 52,5 %] | −0,66 | **neodlišitelné od 50 %** |
| ADAUSDT | 378 | 37,8 % | [33,1 %; 42,8 %] | +0,58 | pod 50 % |

ADAUSDT má WR 37,8 %, ale **kladné** P&L — jiný payoff profil (méně častá, větší
vítězství). Neznamená to edge; znamená to, že WR sama o sobě není u tohoto
bucketu dostatečná metrika.

### 6.3 Effective N — jediné číslo, na kterém „SOL splňuje cíl" stojí

Overlapping/clustered obchody nejsou nezávislé pokusy. Aplikace **auditorovy
vlastní** deflace `Neff = N(1−ρ)/(1+ρ)` (`EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md`,
sekce `effective_n()`) na SOLUSDT (`DERIVED_FROM_REPORTED`):

| ρ (lag-1 autokorelace) | Neff | Wilson 95 % CI | verdikt |
|---|---|---|---|
| 0,00 | 858,0 | [50,8 %; 57,4 %] | nad 50 % |
| 0,10 | 702,0 | [50,4 %; 57,8 %] | nad 50 % |
| **0,25** | **514,8** | **[49,8 %; 58,4 %]** | **protíná 50 %** |
| 0,50 | 286,0 | [48,3 %; 59,8 %] | protíná 50 % |

*(Oprava: dřívější znění uvádělo u ρ=0,25 a ρ=0,50 hodnoty [49,9; 58,4] a
[48,4; 59,9]. Vznikly zaokrouhlením `k` i `n` před výpočtem, čímž se `p` posunulo
z 0,541 na 0,5398. Skript nyní počítá s přesným `p`; hodnoty výše jsou
reprodukovatelné a byly nezávisle potvrzeny druhou kontrolou. Verdikt „protíná
50 %" se nemění.)*

> **Tvrzení „SOLUSDT v `A_STRICT_TAKE` splňuje WR > 50 %" přežije pouze při
> ρ ≲ 0,2**, tedy pouze pokud jsou obchody prakticky nezávislé. Skutečná hodnota
> ρ **nebyla v této relaci změřena** (`NOT_RUN` — vyžaduje row-level sekvenci
> výsledků). Dokud změřena není, je tento závěr **nepodložený**, ne „mírně
> nejistý".

Kontext, který ρ ≈ 0 činí nepravděpodobným: `_workspace/42` živě doložil až
4 near-identické pozice na stejném symbolu do 0,9 s a dvě souběžně otevřené
pozice 8 s od sebe. Silně korelované obchody v tomto systému prokazatelně
existují.

### 6.4 Selekční / multiple-comparison riziko

`A_STRICT_TAKE × SOLUSDT` je **dvouúrovňový post-hoc výběr** — nejprve nejlepší
z ~6 bucketů, pak nejlepší ze 7 symbolů. To je ~42 buněk (sekce 10 BLOCK 5).

Provenance vstupů do tohoto počtu: **7 symbolů** = `CURRENT_OBSERVED`
(`src/services/portfolio_discovery.py`, `BASE_SYMBOLS`; shodně
`RESEARCH_LONGHORIZON_FINDINGS.md:6` „the 7 traded USDT pairs"). **6 bucketů** =
`NOT_VERIFIED` co do vyčerpávajícnosti — výčet pochází z 5.3+5.4 a ověřuje se
dotazem `SELECT DISTINCT bucket` (`NOT_RUN`, viz 3.3). Číslo 42 je tedy **dolní
odhad** selekční plochy, ne přesná hodnota.
Vybrat nejlepší buňku a prohlásit ji za edge je klasický metric-gaming. Bez
**předem** deklarované hypotézy a out-of-sample potvrzení není tento nález
sebe-validující.

### 6.5 Out-of-sample hranice a kalendářní/regime split

- **Out-of-sample hranice: neexistuje.** Všech 1 665 obchodů je in-sample vůči
  výběru, který na nich byl proveden. `NOT_RUN`.
- **Kalendářní split:** `NOT_RUN`.
- **Regime split:** `NOT_RUN` (sloupec `regime` v `closed_trades` existuje —
  `local_persistent_cache.py:62` — split lze provést, ale vyžaduje živá data).
- **Purged walk-forward:** `NOT_RUN`.

### 6.6 Souhrn caveat

`A_STRICT_TAKE` **nesmí být prezentován jako prokázaný edge.** Padá na WR leg
cíle (48,8 %), veškerý jeho zisk je jeden symbol (101,9 %, porušení vlastního
50% charter-gate), jeho průměrná expectancy je ~2 bps/obchod, nemá žádnou
out-of-sample hranici a jeho jediné číslo splňující cíl (SOL WR 54,1 %) se
rozpadá při ρ ≥ 0,25. Je to **hypotéza hodná výzkumu**, ne výsledek.

---

## 7. Decision packety B1 / B2 / B3

Všechny tři packety rozhodují **výhradně o autorizaci dalšího výzkumu**. Žádný
z nich neautorizuje source patch, změnu prahů, sizingu, deployment ani REAL.

### 7.1 B1 — uvolnění admission prahu `A_STRICT_TAKE`

| Položka | Obsah |
|---|---|
| **Hypotéza** | `A_STRICT_TAKE` tvoří ~1 % denního objemu kvůli admission prahu (EV/score), ne kvůli nedostatku příležitostí. Uvolnění prahu by zvýšilo objem při zachování kvality. |
| **Falzifikační test** | Shadow/counterfactual re-scoring **odmítnutých** kandidátů z historických logů proti sníženému prahu. Falzifikace: pokud u marginálních kandidátů expectancy klesá s klesajícím prahem (monotónní degradace), práh **funguje** a uvolnit se nesmí. |
| **Předem definovaný acceptance threshold** | Vše musí platit současně: (1) OOS PF ≥ 1,20 na holdoutu; (2) expectancy > 0 s rezervou ≥ +2–3 bps po realistických nákladech; (3) cluster-bootstrap 95 % CI dolní mez > 0; (4) ≥ 200 OOS fills; (5) stabilita v ≥ 2 režimech; (6) **žádný symbol > 50 % zisku** (`RESEARCH_PIVOT_CHARTER.md:45–47`). |
| **Data provenance** | Historické rejection logy + `closed_trades`. Žádná live změna. |
| **Předpoklad, který musí být splněn PŘED zahájením** | Rozřešit denominator (4.1) a spustit oba falsifikační testy z 4.3/4.4. Bez toho není znám skutečný podíl `A_STRICT_TAKE` na objemu. |
| **Risk boundary** | Shadow-only. Zákaz jakékoli změny živých prahů, `PAPER_*` env, sizingu. Předem definovaný rollback: neaplikovatelný (nic se nenasazuje). |
| **Rozhodnutí** | **`GO_FOR_RESEARCH`** — pouze shadow/backtest, striktně offline. |

> **Podmínka blokující postup k implementaci:** i při splnění všech šesti prahů
> B1 **neautorizuje** live uvolnění. Vyžadovalo by samostatný evidence-based-patch
> cyklus s vlastním holdoutem, cost modelem a rollback plánem.

### 7.2 B2 — SOLUSDT koncentrace

| Položka | Obsah |
|---|---|
| **Hypotéza** | SOLUSDT edge v `A_STRICT_TAKE` (WR 54,1 %, +34,34 pp) je skutečný symbol-specifický jev, ne artefakt malého vzorku a post-hoc selekce. |
| **Falzifikační test** | (a) změřit ρ a přepočítat CI přes effective N (6.3); (b) purged walk-forward s embargem ≥ 1 max-horizon; (c) block bootstrap po time/regime epizodách; (d) rozdělení po letech a režimech — vzor selhání z `RESEARCH_LONGHORIZON_FINDINGS.md` (zisk jen v jednom roce / jen v UP trhu) musí být explicitně vyloučen. |
| **Acceptance threshold** | Stejných 6 prahů jako B1. Zvlášť: dolní mez CI přes **effective** N musí zůstat > 50 % pro WR leg. |
| **Data provenance** | `closed_trades`, row-level, SOLUSDT × `A_STRICT_TAKE`. |
| **Risk boundary** | **Žádné zvýšení sizingu, žádná změna frekvence, žádný concentration override.** Charter cap „no symbol > 50 % of profit" už je **porušen** (101,9 %) — B2 tedy nesmí být rámováno jako „zvýšit SOL", nýbrž jako „ověřit, zda SOL vůbec obstojí". |
| **Rozhodnutí** | **`DEFER`** |

**Zdůvodnění `DEFER` (ne `GO_FOR_RESEARCH`):** vstupní audit navrhuje B2 jako
*„zvážit zvýšení position-sizingu/frekvence pro SOLUSDT"*. To je přesně obrácené
pořadí. Nález je dvouúrovňový post-hoc výběr (6.4), který **už teď** padá na
projektový vlastní koncentrační gate (6.1) a jehož jediné cíl-splňující číslo se
rozpadá při ρ ≥ 0,25 (6.3). B2 se odkládá do doby, než B1 rozřeší denominator
a než bude změřeno ρ. Robustnostní testy z tohoto packetu jsou **předpokladem**,
ne obsahem, jakékoli budoucí práce se SOL.

### 7.3 B3 — snížení objemu `PAPER_STARVATION_DISCOVERY`

| Položka | Obsah |
|---|---|
| **Hypotéza** | `PAPER_STARVATION_DISCOVERY` (66 % objemu, WR 41,6 %, −13,01 pp/24h) už není potřeba v současném objemu, protože blokující bugy admission cesty byly opraveny. |
| **Falzifikační test** | Rekonstruovat z historických logů, kolikrát za posledních 30 dní byla starvation podmínka **skutečně** aktivní a co ji ukončilo. Falzifikace: pokud starvation epizody stále vznikají, snížení objemu odstraní funkční recovery ventil. |
| **Acceptance threshold** | Doložit, že za ≥ 30 dní žádná starvation epizoda nezávisela na tomto bucketu jako jediném východisku. |
| **Data provenance** | journalctl + `closed_trades`. |
| **Risk boundary** | **Žádná změna recovery mechanismu.** |
| **Rozhodnutí** | **`NO-GO` pro jakoukoli změnu; `GO_FOR_RESEARCH` pouze pro měření četnosti starvation epizod.** |

**Zdůvodnění:** projekt má **dva doložené precedenty** téhož selhání — bounded
recovery bucket, který byl 100 % self-blokovaný a jehož nefunkčnost se projevila
až v okamžiku, kdy byl potřeba: `PAPER_STARVATION_DISCOVERY` sám (P0-FIX
2026-08-06, `paper_trade_executor.py:1658–1669`) a `C_NEG_EV_PROBE`
(`_workspace/50`, 2026-08-31, nula obchodů za celou existenci). Navíc
`_workspace/50` explicitně varuje, že **downstream gates pro tuto třídu bucketů
jsou v produkci stále neotestované**. Snižovat objem recovery ventilu, jehož
sourozenec byl před dvěma dny nalezen jako trvale rozbitý, je nepřiměřené
riziko oproti očekávanému přínosu (přínos je **kosmetický** — zlepší blended
metriku, nikoli edge; A1 kontrakt tento problém řeší **bez** dotyku obchodní
logiky).

---

## 8. Funding-carry — oddělení Kolo 9 / Kolo 10

| | Kolo 9 | Kolo 10 |
|---|---|---|
| **Stav** | **NO-GO**, doručený verdikt 2026-08-24 | **PROBÍHÁ** — prompt `CLAUDE_EXTERNAL_AUDIT_KOLO10_PROMPT_2026-09-01.md` (2026-09-01 08:33), výsledek neexistuje |
| **Rozsah** | Delta-neutral perp-carry paper simulátor (nová infrastruktura) | Rozšířená historie 2021/22 |
| **Provenance** | `REPORTED` z `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | `NOT_RUN` v této relaci |

**Kolo 9 NO-GO zůstává v platnosti a touto relací se nijak nemění.** Důvody
verdiktu (`REPORTED`): tvrdý FAIL na vlastním pre-committed prahu ≥ 200 OOS fills
(efektivní N ≈ 7,8); rozpad market-neutrality pod realistickými fills
(−30/−102 bp v down-marketu); magnitude ~0,7–1,3 %/rok (kolem risk-free); edge
degradující k prázdnému koši k datu verdiktu.

**Kolo 10 je samostatná, oddělená práce.** Ani pozitivní výsledek Kolo 10
neruší Kolo 9 NO-GO bez splnění jeho vlastního auditu — verdikt Kolo 9 to sám
explicitně uvádí (*„při pozitivním rozšířeném testu bych verdikt NO-GO na stavbu
infrastruktury zatím neměnil"*). Žádné číslo z této A2/A1 relace se nesmí použít
jako argument pro nebo proti Kolo 10 a naopak.

### 8.1 Stale-document hazard (nález)

`RESEARCH_FUNDING_CARRY_FINDINGS.md` (2026-07-21) je v pracovním stromu stále ve
znění, které funding-carry popisuje jako *„FIRST robustness-surviving lead"* s
tabulkou samých ✅. Tento dokument byl **vyvrácen Kolem 9** (2026-08-24), ale
sám aktualizován nebyl a neobsahuje o tom žádnou poznámku. Kdokoli ho přečte
izolovaně, dostane obrácený obraz.

Tato relace dokument **neupravila** (zadání zakazuje editaci mimo povolený
artefakt). Vykázáno jako doporučení, sekce 12.

---

## 9. Limity a neověřené otázky

### 9.1 `NOT_RUN` — nebylo spuštěno (chybí přístup, hranice zadání)

1. Row-level forenzika všech `bucket=None` řádků (symbol, side, časy, exit
   reason, admission route, regime, TP/SL profil) — **jádro fáze A2**.
2. Falsifikační test H1a (SQL, 4.3).
3. Falsifikační test rozdělující K2 na H1b vs. H2 (SQL, 4.4) — **včetně
   samotného rozpadu 3 607 řádků na tyto dvě populace**.
3b. Ověření vyčerpávajícnosti bucket taxonomie (`SELECT DISTINCT bucket`) —
   předpoklad invariantu I2 (3.3).
3c. Výkon (WR/PF/expectancy) populace K1 + H1b, tj. `P0_GATE` cesty jako celku —
   dosud nikdy nezměřen odděleně.
4. Cross-store rekonciliace proti Firestore (vyžaduje credentials).
5. Rozřešení rozdílu denominatorů 14 792 vs. 13 587 (4.1).
6. Počet řádků s `bucket=''`, `bucket='UNKNOWN'`, `trade_id IS NULL`.
7. Měření ρ (lag-1 autokorelace) pro effective-N deflaci (6.3).
8. Purged walk-forward, kalendářní a regime split `A_STRICT_TAKE` (6.5).
9. Gross win/loss, PF, expectancy, exit a symbol rozklad pro pohledy 1, 3, 4.
10. Pre/post-fix rozdělení podle code identity (5.6).
11. Size-vážená (`pnl_usd`) varianta net P&L (5.1).
12. Jakýkoli dotaz na SQLite — **žádná databáze nebyla otevřena** (viz 1).

### 9.2 `NOT_VERIFIED` — tvrzení existuje, ale nebylo potvrzeno

1. Běžící produkční SHA (pracovní strom má 13 modifikovaných + 1 smazaný soubor,
   včetně `paper_trade_executor.py`, ze kterého tento report cituje).
1b. Že `P0_GATE` cesta byla v období auditních dat vůbec aktivní — je nedostupná,
   dokud `_PAPER_STATE_STATUS != "READY"` (`paper_trade_executor.py:4788–4795`).
1c. Že výčet hodnot `learning_source` na větvi H1b je úplný (doloženy dvě:
   `strict_ev`, `paper_bull_gate5_relaxed`; další nejsou vyloučeny).
2. Přesné časové hranice „lifetime" okna v auditních číslech.
3. Zda auditní „`bucket=None`" znamená `IS NULL`, nebo i `''`/`'UNKNOWN'` (3.5).
4. Skutečný čas nasazení commitu `6131899` (známa jen dolní mez = čas commitu).
5. Počátek chyby ztráty atribuce (kód sám ho označuje za *„untracked point"*).
6. Že `REPORTED` čísla vůbec pocházejí z reprodukovatelného dotazu — vstupní
   audit neuvádí použité SQL.

### 9.3 `INCOMPLETE_DATA` — částečná data, závěr nelze uzavřít

1. Kategorizace `bucket=None` (4.2) stojí na `REPORTED` sub-splitu 3 607/762, ne
   na řádcích. Invariant je ověřen aritmeticky, ne proti datům.
2. Pohled `EXPLORATION_AND_CONTROL` má pouze 24h data, žádná lifetime.
3. *(Vyřazeno — bylo vyřešeno vlastní aritmetikou tohoto reportu.)* Dřívější
   znění uvádělo jako `INCOMPLETE_DATA`, že `A_STRICT_TAKE` má symbol split jen
   pro 3 ze 7 párů. **Není to `INCOMPLETE_DATA`, split je úplný:**
   `858 + 429 + 378 = 1 665 = N` (sekce 10 BLOCK 3), takže zbývající 4 páry
   (BTC, BNB, DOT, XRP) v tomto bucketu **prokazatelně neobchodovaly ani jednou**.
   To je samo o sobě podstatné zjištění o rozsahu `A_STRICT_TAKE`, ne mezera
   v datech.

### 9.4 Otevřené otázky, na které tato relace odpovědět nemohla

- Skrývá `bucket=None` reálné obchody? **Pravděpodobně částečně ano**
  (`INFERENCE`, nic nepozorováno): K1 i H1b část K2 pocházejí podle statického
  kódu z řádné signální cesty. **K2 není homogenní** — je to směs H1b
  (klasifikovatelné podle `learning_source`) a H2. Atribuce H2 části není
  rekonstruovatelná **ze samotné `closed_trades`**; rekonstrukce z logů nebo
  Firestore je `NOT_RUN`, nikoli vyloučená. Viz 4.2b a 4.5.
- Je `WR > 50 % pro celého bota` správná formulace cíle při >90 % explorativního
  objemu? **Mimo rozsah této relace** — je to rozhodnutí operátora, ne
  měřicí otázka. A1 kontrakt umožňuje odpovědět oběma způsoby transparentně,
  aniž by se cíl přepisoval.

---

## 10. Command / evidence tabulka

Všechny příkazy read-only. Žádný nezapisoval do repozitáře, runtime cest,
`.env`, credentialů ani databází.

| # | Příkaz | Účel | Výsledek |
|---|---|---|---|
| 1 | `rtk proxy ls -la C:/Projects/CryptoMaster_srv` | inventář pracovního stromu | OK |
| 2 | `rtk git status` | code identity, čistota stromu | 13 M / 1 D / 22 untracked (mimo tento report) |
| 3 | `rtk proxy git -C ... log -1 --format="%H %ad %s" --date=iso` | HEAD identity | `f72f659`, 2026-09-01 10:19:47 +0200 |
| 4 | `rtk proxy git -C ... log --format="%H\|%ad\|%s" --date=iso -- src/services/local_persistent_cache.py` | datace fixu atribuce | `6131899`, 2026-08-18 12:31:29 +0200 |
| 5 | `rtk proxy ls -la .../local_learning_storage` | zjistit existenci DB **bez otevření** | `cache.sqlite` 172 KB — lokální artefakt, **neotevřen** |
| 6 | `Read local_persistent_cache.py:30–150, 280–410` | schéma + writer atribuce | 3.1, 3.2, 4.4 |
| 7 | `Read local_learning_storage.py:90–140` | schéma druhého store | 3.4 |
| 8 | `Read paper_trade_executor.py:340–395, 398–445, 1640–1670` | writer store 2, unbucketed cesta | 3.4, 4.3 |
| 9 | `Grep "paper_evidence_collection" src/` | mapování source→cesta | 4.3 |
| 10 | `Grep "CREATE TABLE\|bucket" ...` | lokace definic | 3.x |
| 11 | `Read _workspace/42_..., _workspace/50_...` | živě ověřená evidence P0_GATE cesty | 4.3 |
| 12 | `Read RESEARCH_PIVOT_CHARTER.md / _FUNDING_CARRY_ / _LONGHORIZON_` | evidence bar, prahy | 6.1, 7.x, 8 |
| 13 | `Grep "NO-GO\|verdikt\|effective N" EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | Kolo 9 verdikt, `effective_n()` | 6.3, 8 |
| 14 | `rtk proxy python -I -S -B <scratchpad>/a2_a1_derive.py` | veškerá odvozená aritmetika | sekce 4.1, 6.x |
| 15 | `rtk proxy grep -n "P0_GATE" paper_trade_executor.py` | lokace jediného `P0_GATE` call site (`:4700`) | 4.2b |
| 16 | `Read paper_trade_executor.py:4690–4707, 1760–1801, 2118–2149` | větvení H1a/H1b, `paper_source`/`learning_source` defaulty | **4.2b (klíčové)** |
| 17 | `rtk proxy git status --porcelain \| awk \| sort \| uniq -c` | přesné počty stavu stromu | 2.1 |
| 18 | `rtk proxy grep -rn "BASE_SYMBOLS" portfolio_discovery.py` | 7 obchodovaných párů | 6.4 |
| 19 | `rtk proxy git log --format="%H\|%at\|%ad" --date=iso -1 6131899` | **přesná epocha fixu atribuce = `1787049089`** | 4.3, 4.4 |
| 20 | `rtk proxy python -I -S -B -c "datetime.fromtimestamp(...)"` | kontrola, že `1755513089` je 2025, nikoli 2026 | oprava CRITICAL, Dodatek |
| 21 | `rtk proxy grep -n "paper_bull_gate5_relaxed\|p0_6_metadata" signal_generator.py` | druhá doložená hodnota `learning_source` na `P0_GATE` cestě | 4.2b, 4.4 |

**Reprodukovatelnost #14:** skript je čistě stdlib (`math`), bez importu
aplikačních modulů, bez `os.environ`, bez sítě, bez I/O. Všechny vstupy jsou
v něm napevno přepsané z auditního dokumentu a označené jako `REPORTED`. Uložen
mimo repozitář, ve scratchpadu relace:
`…\scratchpad\a2_a1_derive.py`. Výstup je deterministický.

**Klíčové výstupy #14 (`DERIVED_FROM_REPORTED`):**

```text
BLOCK 1  denominator gap 14792-13587 = 1205; bucket=None share 29,54%-32,16%
         (rozpětí 2,62 pp)
BLOCK 2  24h součet 694 = CONSISTENT; 3607+762 = 4369 = CONSISTENT
BLOCK 3  symbol split 858+429+378 = 1665 = N (úplný); exit split 850+603+212 = 1665
         PF 1,1908; expectancy +0,02024 pp = 2,024 bps/obchod
         WR leg 48,8% -> FAIL; SOL podíl na netto zisku 101,9% (in-sample
         analogie charter gate, formální gate NOT_RUN); ETH+ADA net -0,63 pp
BLOCK 4  SOL Wilson95: rho=0 [50,8;57,4] | rho=0,10 [50,4;57,8]
                       rho=0,25 [49,8;58,4] PROTÍNÁ 50% | rho=0,50 [48,3;59,8]
BLOCK 5  selekční plocha >=42 buněk (>=6 bucketů x 7 symbolů; dolní odhad)
BLOCK 6  A_STRICT_TAKE 11,26-12,25% lifetime vs 1,01% za 24h = drift 11,2-12,1x
```

**Poznámka k verzi skriptu:** skript byl po druhé statické kontrole opraven ve
dvou bodech — (a) Wilsonův interval se počítá z přesného `p`, ne ze
zaokrouhleného `k`/`n` (BLOCK 4); (b) BLOCK 6 vypisuje oba sporné denominatory
místo jednoho. Hodnoty výše jsou z opravené verze.

---

## 11. Counters a bezpečnostní status

```text
real orders initiated by this session          = 0
private exchange calls initiated by this session = 0
production writes initiated by this session    = 0
deployment actions initiated by this session   = 0
research/runtime writes                        = NOT_VERIFIED
live metrics                                   = NOT_VERIFIED
runtime content identity                       = NOT_VERIFIED
```

Doplňující counters pro tuto relaci:

```text
SSH sessions                                   = 0
databases opened (any kind, incl. local)       = 0
network requests                               = 0
files created in repository                    = 1  (tento report)
files modified in repository                   = 0
files deleted in repository                    = 0
git commits / pushes / destructive ops         = 0
src/** | bot2/** | systemd | dashboard changes = 0
research scripts modified                      = 0
runtime data / WAL / SHM touched               = 0
audit input document modified                  = 0
```

**Bezpečnostní status:**

- **REAL trading = ABSOLUTE NO-GO.** Nezměněno, nezpochybněno, nezávisle na
  jakémkoli závěru tohoto reportu.
- Žádný pozitivní nález v tomto reportu neautorizuje deployment, změnu execution
  logiky, position sizingu, uvolnění admission prahů ani source patch.
- `GO_FOR_RESEARCH` u B1 opravňuje **výhradně** offline shadow/backtest analýzu.
- Kolo 9 funding-carry NO-GO zůstává zachováno.
- Poznámka k `research/runtime writes = NOT_VERIFIED`: tato relace do nich
  prokazatelně nezapisovala, ale nemůže ověřit, že do nich nezapisovaly souběžně
  běžící relace nebo produkční proces — proto zůstává `NOT_VERIFIED`, ne `0`.

---

## 12. Doporučené další kroky

**Pořadí je záměrné: kroky 1–3 jsou předpokladem pro cokoli dalšího.**

1. **Rozřešit denominator (blokující).** Zjistit, které z čísel 14 792 / 13 587
   je správné a proč se liší. Bez toho je `bucket=None` share rozprostřen
   v pásmu 29,54–32,16 %, tj. **rozpětí 2,6 pp (±1,3 pp)**, a stejná nejistota
   se přenáší do každého dalšího podílu v auditu.
2. **Spustit oba falsifikační SQL testy** (4.3 H1a, 4.4 H1b/H2) v relaci se SSH.
   Read-only, `SELECT`, bez zápisu. Toto uzavře A2. **Interpretovat striktně
   podle tabulky v 4.4:** `after_fix > 0` u větve `H1b_candidate_p0gate_pass`
   je **očekávané a v pořádku** (legitimní strict-EV cesta); teprve
   `after_fix > 0` u větve `H2_candidate_prefix` značí skutečnou anomálii.
   Větev `REVIEW_NEEDED:*` **není sama o sobě defekt** — nejprve ověřit, zda
   nejde o další legitimní upstream hodnotu `learning_source` (doloženy dvě:
   `strict_ev`, `paper_bull_gate5_relaxed`). **Před spuštěním zkontrolovat, že
   konstanta epochy je `1787049089`** (ne ručně dopočítaná — viz Dodatek).
3. **Změřit ρ** pro `A_STRICT_TAKE` × SOLUSDT a přepočítat CI přes effective N.
   Toto rozhodne, zda „SOL splňuje WR > 50 %" vůbec obstojí (6.3).
4. **Zavést A1 kontrakt jako report** (sekce 5), striktně read-only, bez dotyku
   admission cesty. Toto je jediná linie, která zlepší transparentnost cíle bez
   jakéhokoli obchodního rizika — a řeší i motivaci B3 bez sahání na recovery
   mechanismus.
5. **B1 shadow analýza** (7.1), po splnění kroků 1–2.
6. **Nesahat na B2 a B3** do splnění kroků 1–3.
7. **Označit `RESEARCH_FUNDING_CARRY_FINDINGS.md` jako superseded Kolem 9**
   (8.1) — jednořádková poznámka do hlavičky. Vyžaduje povolení operátora, tato
   relace ji nesměla provést.
8. **Zvážit source-side tagging pro `P0_GATE` cestu** — kdyby tato cesta
   zapisovala vlastní pojmenovaný bucket (obě větve, H1a i H1b, odlišně), K1 ani
   H1b část K2 by v budoucnu vůbec nevznikaly a `bucket=None` by zůstalo
   vyhrazeno pro skutečné anomálie. Vzhledem k 4.2b je to **jediné opatření,
   které tento problém řeší trvale** — bez něj bude kategorie „netagováno" růst
   dál, i když je systém plně zdravý. **Pouze pro nové obchody, nikdy zpětně.**
   Vyžaduje samostatný evidence-based-patch cyklus; tato relace ho neautorizuje.
9. **Zvážit persistenci path markeru** (`rde_decision`) do `closed_trades`
   (3.5b) — dnes není admission route v datech vůbec čitelná, což činí každou
   budoucí atribuční forenziku nepřímou. Rovněž samostatný cyklus, rovněž
   neautorizováno touto relací.

---

## Dodatek — druhá statická kontrola (§9 zadání)

Report prošel nezávislou adversariální kontrolou samostatným agentem, který měl
za úkol hledat chyby, nikoli schvalovat. Kontrola prověřila 11 okruhů (promoce
`REPORTED` → `CURRENT_OBSERVED`, silent imputation, úplnost čtyř pohledů,
`A_STRICT_TAKE` caveat, autorizace REAL/deploy/patch, Kolo 9/10, správnost
`NOT_RUN`/`INCOMPLETE_DATA`/`NOT_VERIFIED`, nezávislé přepočítání veškeré
aritmetiky, ověření code-citací, strukturu §8, přehnaně sebejistá tvrzení).

**Výsledek prvního kola: 17 defektů (2 CRITICAL, 8 MAJOR, 7 MINOR).**
Nejzávažnější byly:

| # | Defekt | Oprava |
|---|---|---|
| CRITICAL | Falsifikační test H2 by vyrobil **falešný poplach „aktivní chyba v kódu"** — nezohledňoval, že `learning_source` má default `"strict_ev"` | přepsáno na 4.2b + nový rozdělující SQL v 4.4 |
| CRITICAL | Falsifikační test H1 byl **tautologický** (`bucket IS NULL` už implikuje falsy `training_bucket`/`explore_bucket` kvůli precedenci writeru na `:311`) | nahrazen testem na `learning_source` + `exit_ts` |
| MAJOR | Doslovný citát přiřazen špatnému `file:line` | opraveno v 4.3 |
| MAJOR | Invariant „součet čtyř pohledů == D_window" byl **aritmeticky nesprávný** (pohled 1 je nadmnožina) | rozděleno na I1 a I2 (3.3) |
| MAJOR | K2 definována silněji („veškerá atribuce NULL"), než audit uvádí | vráceno k definici auditu, rozdíl označen `INFERENCE` (4.2) |
| MAJOR | „K2 trvale neklasifikovatelné" — přehnané a vnitřně rozporné | přeformulováno v 4.5 |
| MAJOR | 3 ze 4 pohledů tiše vynechávaly povinná pole | doplněny explicitní `NOT_RUN` řádky |
| MAJOR | 5.6 kolabovala sporný denominator na jedno číslo, čímž porušovala vlastní pravidlo ze 4.1 | uvedeno jako rozsah |

Dvě CRITICAL zjištění byla před opravou **nezávisle ověřena čtením zdrojového
kódu** (`paper_trade_executor.py:4696–4702`, `:1764`, `:2123`, `:2141`;
`local_persistent_cache.py:311`), nikoli přijata na slovo. Ověření vedlo
k nálezu, který samotná kontrola neměla — rozlišovací roli `learning_source`
mezi větvemi H1b a H2 (4.2b) — a ten podstatně zlepšil kvalitu obou testů.

### Druhé kolo kontroly — první oprava byla neúplná

Opravené znění prošlo **druhým** nezávislým kolem, které mělo ověřit, zda jsou
opravy správné a zda nezavedly nové chyby. **Zavedly.** Nalezeno dalších
8 defektů, z toho 1 CRITICAL:

| # | Defekt zavedený/přehlédnutý v prvním kole | Oprava |
|---|---|---|
| **CRITICAL** | **Konstanta epochy v obou SQL testech byla o rok mimo** — `1755513089` je 2025-08-18, ne 2026-08-18. Protože `exit_ts ≈ 1,787e9`, `before_fix` by vyšlo **vždy 0** a `after_fix = n` v každé větvi. Tím by se **oba CRITICAL defekty prvního kola vrátily v plné síle**: falešný poplach „aktivní chyba v kódu" by se spustil bezpodmínečně a H1a test by byl opět nefalsifikovatelný. | konstanta opravena na `1787049089`, ověřeno `git log --format=%at -1 6131899` |
| MAJOR | Výčet větví H1b nebyl vyčerpávající — `signal_generator.py:913–914` posílá na tutéž cestu `learning_source="paper_bull_gate5_relaxed"`, což by SQL zařadilo jako neznámou příčinu (druhý falešný poplach téže třídy) | hodnota doplněna, větev přejmenována `THIRD_CAUSE` → `REVIEW_NEEDED`, výčet výslovně označen za otevřený |
| MAJOR | I2 řešil jen podpočet, ne dvojí započtení ani `trade_id IS NULL` vs. `COUNT(DISTINCT)` | 3.3 rozšířeno o podmínky (b) disjunktnost s pevnou precedencí a (c) korekce `D_window` |
| MAJOR | 9.4 nebylo aktualizováno a odporovalo opravenému 4.5, které samo citovalo | 9.4 sladěno s 4.5 |
| MODERATE | 4.2b bylo uvozeno jako `CURRENT_OBSERVED` a 4.5 tvrdilo „prokazatelně", ačkoli veškeré SQL je `NOT_RUN` | celá 4.2b označena `INFERENCE` se třemi důvody; „prokazatelně" odstraněno |
| MINOR | 6.2 neaktualizován spolu s 6.3 (`[50,7]` vs. `[50,8]`) | sjednoceno |
| MINOR | `SUM(exit_ts < …)` tiše zahazuje `exit_ts IS NULL` | doplněno `no_exit_ts` + kontrola součtu |
| MINOR | nesouhlasné počty stavu stromu; odkazy na neexistující „5.6.1" | sjednoceno |

Konstanta epochy i hodnota `paper_bull_gate5_relaxed` byly **nezávisle ověřeny
proti zdroji** (`git log --format=%at -1 6131899` → `1787049089`;
`signal_generator.py:913–914`), nikoli přijaty na slovo.

**Poučení, které patří do záznamu:** první kolo oprav prohlásilo „všechny
defekty opraveny", přestože obě CRITICAL opravy byly funkčně zrušeny ručně
dopočítanou konstantou. Ruční převod data na unixový čas byl chybou; správný
postup je vzít hodnotu z `git log --format=%at`. Tento report proto **netvrdí**,
že je nyní bezchybný — tvrdí pouze, že prošel dvěma nezávislými koly kontroly
a že všechny jejich nálezy byly opraveny a ověřeny proti zdroji.

---

*Část I vznikla bez SSH, bez otevření jakékoli databáze, bez síťového provozu a
bez úpravy jediného souboru mimo sebe sama. Její terminální výsledek byl
`PARTIAL` — jádro fáze A2 (row-level forenzika) bylo `NOT_RUN` z důvodu záměrné
hranice rozsahu.*

**→ Pokračuj Částí II níže. Uživatel následně SSH výslovně autorizoval a
row-level forenzika BYLA provedena.**

---
---

# ČÁST II — ŽIVÁ VERIFIKACE (read-only SSH, 2026-09-01 09:00–09:06 UTC)

## II.1 Status po živé verifikaci

```text
overall engineering status = PARTIAL          (nezměněno: strategie neřešena)
measurement remediation    = SUBSTANTIALLY_COMPLETE
strategy remediation       = NOT_RUN
REAL trading               = ABSOLUTE NO-GO   (nezměněno)
deployment                 = NOT_RUN          (nezměněno)
live verification          = DONE (read-only) (bylo NOT_VERIFIED)
```

**Fáze A2 je uzavřena.** `bucket=None` je plně vysvětleno, kvantifikováno a
rekonciliováno. **Fáze A1 má živá čísla pro všechny čtyři pohledy.**

**Zásadní strategický výsledek:** jediný „slibný" nález celého vstupního auditu —
`A_STRICT_TAKE` — **neobstál**. Viz II.7.

## II.2 Přístup a metoda (důkaz read-only)

| Položka | Hodnota |
|---|---|
| Autorizace | výslovná, od operátora, pouze pro SSH; všechna ostatní omezení zadání platí dál |
| Host | `root@78.47.2.198` (Hetzner) |
| Databáze | `/opt/cryptomaster/local_learning_storage/cache.sqlite`, 4 616 192 B |
| Způsob otevření | `sqlite3.connect("file:…?mode=ro", uri=True)` — **read-only URI** |
| `journal_mode` | `delete` (ne WAL) → **nevznikly žádné `-wal`/`-shm` soubory** |
| Skripty | poslány přes **stdin** (`ssh … 'python3 -I -S -B -' < skript`) → **na server nebyl zapsán žádný soubor** |
| Operace | výhradně `SELECT` a `PRAGMA table_info`/`journal_mode` |
| Zápisy | **0** |

> **Poznámka k lokálnímu artefaktu:** Část I odmítla dotazovat lokální
> `local_learning_storage/cache.sqlite` (172 KB) s tím, že je nereprezentativní.
> **Potvrzeno:** produkční databáze má 4,6 MB a 13 624 řádků; lokální kopie je
> vývojový artefakt. Odmítnutí bylo správné.

## II.3 Evidence tabulka (přesné dotazy a časy)

| # | Skript | Čas dotazu (UTC) | Co zjistil |
|---|---|---|---|
| L1 | `q1_contract.py` | 2026-09-01T09:01:20Z | schéma, dedupe invarianty, úplná bucket taxonomie, kandidáti na denominator |
| L2 | `q2_bucketnone.py` | 2026-09-01T09:02:15Z | `bucket=NULL` cross-tab, testy H1a/H1b/H2, profil a výkon |
| L3 | `q3_astrict.py` | 2026-09-01T09:03:38Z | `A_STRICT_TAKE` headline, **ρ (autokorelace)**, OOS split, týdenní/režimní split, 4 pohledy A1 |
| L4 | `q4_final.py` | 2026-09-01T09:04:41Z | denní NULL profil, **block bootstrap**, rekonstrukce 24h tabulky auditu |
| L5 | `q5_archive.py` | 2026-09-01T09:05:59Z | segmentace A/B/C s hranicemi odvozenými v SQL, obsah archivu, disk |
| L6 | inline JSON scan | 2026-09-01T09:06Z | **nalezen zdroj čísla 14 792** |

| L7 | `q6_verify.py` | 2026-09-01T09:25:17Z | ověření nálezů druhé kontroly: mezera 08-15/16, rozsah `%W`, segmenty A/B/C, `exit_reason` taxonomie, citlivost 24h okna |

### II.3b Doslovné příkazy a klíčové SQL (reprodukovatelnost, §8.10 zadání)

**Invokace (identická pro L1–L5, L7; skript jde přes stdin, na server se nic nezapisuje):**

```bash
ssh -i "$HOME/.ssh/hetzner_root" -o ConnectTimeout=15 root@78.47.2.198 \
    'python3 -I -S -B -' < <scratchpad>/qN_*.py
```

**Otevření databáze (ve všech skriptech identické):**

```python
con = sqlite3.connect("file:/opt/cryptomaster/local_learning_storage/cache.sqlite?mode=ro", uri=True)
```

**Klíčové dotazy doslovně:**

```sql
-- invarianty (L1)
SELECT COUNT(*), COUNT(DISTINCT trade_id) FROM closed_trades;
SELECT COUNT(*) FROM closed_trades WHERE trade_id IS NULL;
SELECT CASE WHEN bucket IS NULL THEN '<NULL>' WHEN bucket='' THEN '<EMPTY>'
            ELSE bucket END AS b, COUNT(*) FROM closed_trades GROUP BY b ORDER BY 2 DESC;

-- H1a (L2)
SELECT COUNT(*), SUM(learning_source='paper_evidence_collection'),
       SUM(exit_ts < 1787049089), SUM(exit_ts >= 1787049089), SUM(exit_ts IS NULL)
FROM closed_trades WHERE bucket IS NULL AND paper_source='paper_evidence_collection';

-- H1b/H2 split (L2)
SELECT CASE WHEN learning_source IS NULL THEN 'H2_candidate_prefix'
            WHEN learning_source IN ('strict_ev','paper_bull_gate5_relaxed')
                 THEN 'H1b_candidate_p0gate_pass'
            ELSE 'REVIEW_NEEDED:'||learning_source END AS branch,
       COUNT(*), SUM(exit_ts < 1787049089), SUM(exit_ts >= 1787049089)
FROM closed_trades WHERE bucket IS NULL AND paper_source IS NULL GROUP BY branch;

-- segmenty A/B/C, hranice odvozené v SQL, NE ručním převodem data (L5)
SELECT MIN(exit_ts), MAX(exit_ts) FROM closed_trades
  WHERE bucket IS NULL AND paper_source IS NULL;          -- -> W0, W1
SELECT COUNT(*), SUM(bucket IS NOT NULL) FROM closed_trades WHERE exit_ts < ?;   -- A
SELECT COUNT(*), SUM(bucket IS NOT NULL) FROM closed_trades
  WHERE exit_ts >= ? AND exit_ts <= ?;                                           -- B
SELECT COUNT(*), SUM(bucket IS NOT NULL) FROM closed_trades WHERE exit_ts > ?;   -- C

-- čtyři pohledy A1 (L3), pro každý WHERE z definice v II.6
SELECT COUNT(*), SUM(win), SUM(pnl_pct),
       SUM(CASE WHEN pnl_pct>0 THEN pnl_pct ELSE 0 END),
      -SUM(CASE WHEN pnl_pct<0 THEN pnl_pct ELSE 0 END),
       SUM(exit_reason='TIMEOUT'), SUM(exit_reason='SL'), SUM(exit_reason='TP')
FROM closed_trades WHERE <definice pohledu>;

-- mezera v obchodování (L7)
SELECT COUNT(*) FROM closed_trades WHERE date(exit_ts,'unixepoch')='2026-08-15';
```

**Definice ρ (lag-1 autokorelace), Python, řazeno podle `entry_ts ASC`:**

```python
rho = sum((x[i]-m)*(x[i+1]-m) for i in range(n-1)) / sum((x[i]-m)**2 for i in range(n))
Neff = n*(1-rho)/(1+rho)      # auditorova vlastní formule, EXTERNAL_AUDIT_v9
```

**Definice „konkurence" (překryv pozic):** `rows` řazeno podle `entry_ts`;
počítá se `entry_ts[i] < exit_ts[i-1]` — tedy vstup dřív, než skončil
bezprostředně předchozí obchod téhož symbolu a bucketu.

**Definice týdne:** `strftime('%Y-W%W', exit_ts, 'unixepoch')` (pondělí jako
první den). Rozsah každého týdne byl **dotazem ověřen**, ne dopočítán ručně
(viz II.7.4).

**Block bootstrap:** 4 000 převzorkování, `random.seed(20260901)`, souvislé
bloky délky {1, 10, 25, 50} losované s návratem, percentily [2,5 %; 97,5 %].

> **Odchylka od §3 zadání:** zadání požaduje, aby každý shell příkaz začínal
> `rtk`. Dotazy na produkční host jsou `ssh` invokace, které `rtk` neobaluje
> (`rtk` je lokální token-optimalizační wrapper pro lokální nástroje). Lokální
> příkazy v Části I `rtk` používají. Uvádím to jako **přiznanou odchylku**, ne
> jako přehlédnutí.

Skripty leží ve scratchpadu relace (`…\scratchpad\q1..q6`), mimo repozitář.

> **Živá databáze se během dotazů mění** (~37 uzavřených obchodů/hod).
> Součty napříč dotazy se proto liší o jednotky řádků (např. `COUNT(*)` 13 624
> v 09:01 vs. segmentový součet 13 626 v 09:06). Uvádím to explicitně, protože
> jinak by to vypadalo jako porušený invariant.

## II.4 A2 — denominator VYŘEŠEN

**Obě čísla vstupního auditu jsou správná. Měří ale různé věci.**

| Veličina | audit ~08:00Z | provenance | nyní | provenance |
|---|---|---|---|---|
| řádky v `closed_trades` | 13 587 | `REPORTED` | **13 624** (09:01:20Z) | `CURRENT_OBSERVED` |
| `lifetime_n` | 14 792 | `REPORTED` | **14 831** (09:06Z) | `CURRENT_OBSERVED` |
| rozdíl | 1 205 | `DERIVED_FROM_REPORTED` | **1 207** | `DERIVED` (smíšené časy) |

> **Provenance je per buňku, ne per řádek.** Hodnoty ve sloupci „audit ~08:00Z"
> tato relace **nepozorovala** — zůstávají `REPORTED`. Pouze pravý sloupec je
> `CURRENT_OBSERVED`. (Oprava: dřívější znění mělo jediný sloupec provenance pro
> celý řádek, čímž `REPORTED` čísla auditu formálně povyšovalo na
> `CURRENT_OBSERVED` — přesně to, co §1 zadání zakazuje.)

**Kde se číslo 14 792 nachází (`CURRENT_OBSERVED`, ale identita `NOT_VERIFIED`):**
hodnota `14 831` byla nalezena **ve dvou souborech**, oba v **zálohovém**
adresáři, nikoli na živé state cestě:

```
/opt/cryptomaster/server_local_backups/paper_adaptive_learning_state.json  .lifetime_n            = 14831
/opt/cryptomaster/server_local_backups/learning_state_phase1.json          .lifetime_metrics.trades_closed = 14831
```

> **Toto je *kandidát* na zdroj auditního čísla, ne prokázaný zdroj.** Že audit
> četl právě tento soubor (a ne živou state cestu, dashboard, či Firestore), je
> **`NOT_VERIFIED`** — je to `INFERENCE` z toho, že delta 14 831 − 14 792 = 39
> odpovídá hodinovému tempu uzávěrek. Dva soubory nesou tutéž hodnotu, takže ani
> mezi nimi nelze rozhodnout. (Oprava: dřívější znění tvrdilo „**nalezen zdroj
> čísla 14 792**" a cestu k zálohovému adresáři vypouštělo.)

**Proč se čísla liší — `INFERENCE`, nikoli zjištěný fakt:** `lifetime_n` se jeví
jako čítač v learning state nezávislý na obsahu tabulky, zatímco `cache.sqlite`
obsahuje pouze obchody od `2026-07-30T11:58:43Z`.

> **Otevřený rozpor, který tato hypotéza NEvysvětluje.** Kdyby šlo o skutečný
> „lifetime" čítač přeživší rotaci databáze, pak při provozu ~6 měsíců a
> 300–700 uzávěrkách/den by rozdíl musel být v desítkách tisíc — ne 1 205.
> Rozdíl 1 205 odpovídá spíš ~2–4 dnům provozu než měsícům. Buď tedy `lifetime_n`
> **není** skutečný lifetime čítač, nebo byl někdy resetován, nebo je jeho
> definice „uzavřeného obchodu" jiná. **Nevyřešeno, `NOT_RUN`** (souvisí
> s II.9 bodem 4 — příčina hranice 2026-07-30 je rovněž neznámá).
>
> Rozdíl se během relace posunul 1 205 → 1 207; **dva body při ~0,6 uzávěrky/min
> a 5minutovém odstupu odečtů nestačí** k rozlišení „konstantní posun" od
> „pomalu rostoucí nesoulad". Dřívější tvrzení, že je rozdíl „stabilní", je tímto
> staženo na `INCONCLUSIVE`.

> ### Oprava chyby Části I
> Část I (4.1) uváděla podíl `bucket=None` jako rozsah **„29,5–32,2 %"** a
> zakázala jeho kolaps na jedno číslo. **To bylo metodicky nesprávné.**
> Správná hodnota je **32,16 % (4 369 / 13 587)**, bez rozsahu. Denominator
> 14 792 **nesmí** být pro atribuční podíly použit vůbec: oněch ~1 205 obchodů
> navíc **nemá v databázi žádný řádek**, takže nemá ani bucket — počítat je do
> jmenovatele by je tiše zařadilo mezi „neatribuované", což je přesně ta silent
> imputation, kterou kontrakt zakazuje. Část I se tímto hedgem sama dopustila
> chyby, před kterou varovala.

**Důsledek pro `A_STRICT_TAKE` podíl:** správně **12,22 %** lifetime objemu
(1 665 / 13 624), nikoli rozsah „11,26–12,25 %". Drift vs. 24 h (1,01 %) je
**12,1×**.

**Pozor na míchání bází:** audit §2.1 uvádí lifetime `PF 0,667` a
`expectancy −0,0282`; nad `closed_trades` měřím `PF 0,7408` a
`expectancy −0,02337`. Není to spor — jsou to **různé báze** (learning state vs.
tabulka). Nesmí se kombinovat.

Exit distribuce auditu (TIMEOUT 74 % / SL 15 % / TP 11 %) je **konzistentní**
s měřením nad `closed_trades` (73,95 / 14,92 / 11,11 %), takže i ta z této
tabulky pochází. **Součet ale nedává 100 %:** `10 075 + 2 033 + 1 513 = 13 621`,
tedy o **3 řádky méně** než `13 624`. Dohledáno (`CURRENT_OBSERVED`, 09:25:17Z):

```
TIMEOUT 10085 | SL 2034 | TP 1513 | HARD_STOP_VOLATILITY 2 | DYNAMIC_TARGET_EXIT 1
```

Chybějící tři řádky jsou dvě `HARD_STOP_VOLATILITY` a jedna
`DYNAMIC_TARGET_EXIT`. Taxonomie `exit_reason` má tedy **5 hodnot, ne 3** —
uvedeno proto, že report jinde trvá na vyčerpávajících výčtech. (Absolutní počty
TIMEOUT/SL vzrostly mezi odečty 09:03 a 09:25, databáze je živá.)

### II.4b Rekonstrukce 24h tabulky auditu — souhlasí, rozdíl je hranicí okna

Vstupní audit §2.2 uvádí 24h rozklad. Rekonstrukce (`CURRENT_OBSERVED`):

| bucket | audit | moje okno 08:00→08:00 |
|---|---|---|
| `PAPER_STARVATION_DISCOVERY` | 459 | 457 |
| `C_WEAK_EV_TRAIN` | 181 | 183 |
| `<NULL>` | 44 | 44 |
| `A_STRICT_TAKE` | 7 | 7 |
| `P0_8_PLUS_EVIDENCE_COLLECTION` | 3 | 3 |
| **celkem** | **694** | **694** |

Celek souhlasí přesně, ale dva buckety se liší o ±2 při **nezměněném součtu** —
což nelze vysvětlit růstem databáze. Testoval jsem citlivost na posun hranice
okna (`CURRENT_OBSERVED`):

```
offset  +0s -> STARV=457 WEAK=183 total=694
offset +300s -> STARV=459 WEAK=181 total=694   <-- přesná shoda s auditem
offset +600s -> STARV=462 WEAK=178 total=694
```

**Vysvětleno: audit počítal okno posunuté o ~5 minut** (tj. ~08:05→08:05, ne
08:00→08:00). Při offsetu +300 s reprodukuji auditní tabulku **na řádek přesně**.
Žádná anomálie, žádný přepis bucketu. Auditní 24h tabulka je tímto nezávisle
potvrzena.

## II.5 A2 — `bucket=None` PLNĚ VYSVĚTLENO

### II.5.1 Invarianty a taxonomie (`CURRENT_OBSERVED`)

```text
COUNT(*)                 = 13 624
COUNT(DISTINCT trade_id) = 13 624
trade_id IS NULL         = 0        -> dedupe odstranil 0 řádků
exit_ts IS NULL          = 0
I1: N(BLENDED) == D_window          -> PLATÍ
I2: N(2)+N(3)+N(4) = 13 624         -> PLATÍ přesně
```

**Úplná taxonomie bucketů (vyčerpávající, `SELECT DISTINCT`):**

| bucket | n | podíl |
|---|---|---|
| `PAPER_STARVATION_DISCOVERY` | 5 629 | 41,32 % |
| **`<NULL>`** | **4 369** | **32,07 %** |
| `A_STRICT_TAKE` | 1 665 | 12,22 % |
| `C_WEAK_EV_TRAIN` | 1 279 | 9,39 % |
| `D_NEG_EV_CONTROL` | 649 | 4,76 % |
| `P0_8_PLUS_EVIDENCE_COLLECTION` | 33 | 0,24 % |
| **součet** | **13 624** | 100 % |

**Vyřešené otevřené otázky Části I:**
- `bucket = ''` → **0 řádků**. `bucket = 'UNKNOWN'` → **0 řádků**. Defenzivní
  predikát v 5.5 je tedy zbytečný, ale neškodný.
- `trade_id IS NULL` → **0 řádků**. Celá pasáž 3.3(b)/(c) o disjunktnosti a
  korekci `D_window` je **bezpředmětná** — správně nastolená, prakticky nulová.
- `C_NEG_EV_PROBE` → **0 řádků za celou historii databáze**, potvrzuje
  `_workspace/50`.
- **Taxonomie je vyčerpávající** (6 hodnot), `NOT_VERIFIED` z 3.3(a) je uzavřeno.

### II.5.2 Tříseg­mentový rozklad — jádro odpovědi

Hranice odvozeny **v SQL** (`MIN`/`MAX`), nikoli ručním převodem data:

| segment | okno (UTC) | n | `bucket` vyplněn | interpretace |
|---|---|---|---|---|
| **A** | 2026-07-30T11:58:43 → 2026-08-05T10:40:26 | 1 549 | **100,00 %** | atribuce funguje |
| **B** | 2026-08-05T11:13:11 → 2026-08-18T10:31:48 | **3 607** | **0,00 %** | **totální výpadek atribuce** |
| **C** | 2026-08-18T10:31:48 → dosud | 8 470 | 91,00 % | atribuce obnovena; zbylých 762 = K1 |

**Denní profil potvrzuje ostrý přechod** (`CURRENT_OBSERVED`):

```
2026-07-30 ..  2026-08-04   0,00 % NULL      <- atribuce OK
2026-08-05                 24,05 % NULL      <- zlom (11:13 UTC)
2026-08-06 ..  2026-08-14  100,00 % NULL     <- výpadek atribuce
2026-08-15, 2026-08-16     ŽÁDNÁ DATA        <- viz II.5.2b (65h stall)
2026-08-17                100,00 % NULL      <- výpadek pokračuje
2026-08-18                 60,61 % NULL      <- oprava nasazena (10:31 UTC)
2026-08-19 ..  2026-08-31   1,8–20,7 % NULL  <- pouze K1 (evidence collection)
2026-09-01                  0,00 % NULL
```

Okno výpadku atribuce je **12 kalendářních dnů, ale jen 10 dnů s daty**.

### II.5.2b Vedlejší nález: 65hodinová mezera v obchodování (identifikována)

Denní profil nemá řádky pro **2026-08-15 a 2026-08-16**. Ověřeno dotazem — nejde
o oříznutí výpisu, ty dny mají **nula uzavřených obchodů** (`CURRENT_OBSERVED`):

```
poslední uzávěrka před mezerou : 2026-08-14T13:57:08Z
první uzávěrka po mezeře       : 2026-08-17T06:57:57Z
délka mezery                   : 65,01 hodiny
```

Je to **největší mezera v celé databázi**; celkem existují jen 4 mezery > 6 h
(65,01 h / 18,00 h / 14,44 h / 6,12 h).

> **Toto NENÍ nový nález.** Odpovídá už zdokumentovanému incidentu
> `SKIP_SCORE_HARD` (~66 h tichý výpadek obchodování, root-caused a opraveno
> 2026-08-17) — délka i datum konce sedí. Uvádím to zde proto, že (a) Část II by
> jinak prezentovala souvislý 12denní narativ, který v datech není, a (b) je to
> nezávislé potvrzení onoho incidentu z jiného zdroje než z logů.
>
> **Důsledek pro metriky:** okno výpadku atribuce a okno obchodního stallu se
> **překrývají**. Jakýkoli „denní průměr" počítaný přes toto období je zkreslený
> dvěma nezávislými poruchami současně.

### II.5.3 Verdikty nad hypotézami Části I

| Hypotéza | Predikce Části I | Živý výsledek | Verdikt |
|---|---|---|---|
| **H1a** | K1 (762) = rerouted `P0_GATE`, `paper_source = learning_source = paper_evidence_collection`, celá post-fix | n=762, `ls_matches=762` (**100 %**), `before_fix=0`, okno 08-18T10:40 → 08-31T21:55, 14 dní | **POTVRZENA** |
| **H2** | K2 (3 607) = řádky zapsané před opravou atribuce | `before_fix=3605`, `after_fix=2`; obě „after" jsou **19 s** za časem commitu → hraniční artefakt proxy „commit ≈ deploy" | **POTVRZENA** a **zpřesněna**: výpadek je ohraničený interval 08-05T11:13 → 08-18T10:31, ne „od neznámého bodu" |
| **H1b** | strict-EV-passing větev `P0_GATE` produkuje netagované řádky i dnes, bez chyby | **0 řádků** s `paper_source IS NULL AND learning_source IS NOT NULL` | **VYVRÁCENA pro post-fix okno; `INCONCLUSIVE` pro okno výpadku** |
| „třetí příčina" | `REVIEW_NEEDED:*` větev | **0 řádků** | žádná neznámá příčina v post-fix okně |

> **Přesná hranice testu H1b — čtěte pozorně.** Test rozlišuje H1b od H2 podle
> `learning_source`. Uvnitř segmentu B (výpadek, 3 607 řádků) je ale
> `learning_source` NULL **u všech řádků bez ohledu na admission cestu** — proto
> jsou tam případné H1b řádky od H2 řádků **principiálně nerozlišitelné**.
>
> **Doložitelný závěr je tedy užší, než Část II původně tvrdila:**
> v **post-fix okně** (segment C, 8 470 řádků) prošla **každá** `P0_GATE`
> admission větví `reject_p0=True` — H1b tam neprodukuje nic. Pro okno
> 2026-08-05 → 2026-08-18 je H1b **`INCONCLUSIVE`**, nikoli vyvrácena.
> Formulace „nikdy nezavřela ani jeden obchod v okně databáze" byla overclaim
> a je tímto opravena.
>
> **H1b byla přesto chybná predikce a živá data ji v měřitelné části vyvrátila.**
> Statický řetěz kódu byl správný (větev existuje), ale její praktický dopad
> Část I nadhodnotila. Označení `INFERENCE` se ukázalo jako správná opatrnost.

**Konečný rozklad `bucket=None` (žádná imputace, součet přesný):**

```
K1  762  = paper_evidence_collection  -> rerouted P0_GATE, route ZNÁMA, bucket chybí by design
K2 3607  = totální výpadek atribuce   -> 2026-08-05T11:13 .. 2026-08-18T10:31, atribuce NEEXISTUJE
   ----
    4369  == 32,16 % z 13 587 (audit) / 32,07 % z 13 624 (nyní)
```

**Kategorizace podle kontraktu 4.2:**

| kategorie | n | odůvodnění |
|---|---|---|
| deterministically attributable | **762** (K1) | route jednoznačně určena `paper_source`+`learning_source`, potvrzeno 100% shodou |
| ambiguous | **0** | — |
| missing (trvale, z `closed_trades`) | **3 607** (K2) | atribuce nebyla nikdy zapsána |
| **součet** | **4 369** | `== reconciled_missing_bucket_total` ✅ |

### II.5.4 Výkon `bucket=None` — poprvé změřen

| populace | n | WR | net | PF | expectancy |
|---|---|---|---|---|---|
| ALL `bucket=NULL` | 4 369 | 37,26 % | −94,84 pp | 0,691 | −0,0217 pp |
| K1 (evidence) | 762 | 40,16 % | −20,19 pp | 0,849 | −0,0265 pp |
| K2 (výpadek) | 3 607 | 36,65 % | −74,65 pp | 0,568 | −0,0207 pp |

> **Odpověď na motivační otázku auditu** (*„mohla by v sobě skrývat další reálné
> obchody"*): **ano, obsahuje reálné obchody — ale jsou ztrátové.** Ani jedna
> podmnožina není skrytý zisk. Hypotéza, že `bucket=None` maskuje další
> ziskovou strategii, je **vyvrácena**. Část I správně varovala, že potvrzení
> hypotéz neotevře cestu ke „skrytému ziskovému objemu"; live data to potvrdila
> silněji, než Část I tvrdila.

## II.6 A1 — čtyři pohledy s živými čísly (`CURRENT_OBSERVED`, 09:03:38Z)

| | `BLENDED_ALL_CLOSED` | `REAL_SIGNAL_QUALIFIED` | `EXPLORATION_AND_CONTROL` | `UNKNOWN_ATTRIBUTION` |
|---|---|---|---|---|
| **definice** | vše (bez filtru) | `bucket='A_STRICT_TAKE'` | `bucket IN` (5 explor./control) | `bucket IS NULL OR '' OR 'UNKNOWN'` |
| **N** (= WR denominator) | 13 624 | 1 665 | 7 590 | 4 369 |
| **WR numerator** (wins) | 5 580 | 812 | 3 140 | 1 628 |
| **podíl** | 100 % | 12,22 % | 55,71 % | 32,07 % |
| **WR** | 40,96 % | 48,77 % | 41,37 % | 37,26 % |
| **gross win** | 910,04 | 210,32 | 487,65 | 212,07 |
| **gross loss** | 1 228,44 | 176,62 | 744,91 | 306,91 |
| **PF** | 0,7408 | 1,1909 | 0,6546 | 0,6910 |
| **net (pp)** | −318,39 | +33,71 | −257,26 | −94,84 |
| **net P&L basis** | `SUM(pnl_pct)` — součet p.b., **nesložený, nevážený velikostí** (viz 5.1); size-vážená varianta `NOT_RUN` | dtto | dtto | dtto |
| **expectancy** | −0,02337 | +0,02025 | −0,03389 | −0,02171 |
| **TIMEOUT/SL/TP** | 10075/2033/1513 (+3 jiné, viz II.4) | 850/603/212 | 5385/1114/1088 (+3) | 3840/316/213 |
| **symbol share** | `NOT_RUN` | SOL 858 / ETH 429 / ADA 378 (SOL = 101,9 % netto zisku, viz 6.1) | `NOT_RUN` | ETH 2792 / SOL 1025 / ADA 552 |
| **období** | 2026-07-30 → 2026-09-01 | dtto | dtto | 2026-08-05 → 2026-08-31 |
| **code identity (pre/post-fix)** | `NOT_RUN` | segA 696 (+35,63 pp) / segB 0 / **segC 969 (−1,92 pp)** — viz II.7.3(b) | `NOT_RUN` | K2 = pre-fix, K1 = post-fix (viz II.5.2) |

*WR numerators dopočteny z `N × WR`; `13 624 × 0,4096 = 5 580`,
`7 590 × 0,4137 = 3 140`, `4 369 × 0,3726 = 1 628`; `812` je přímo měřeno
(`SUM(win)`). Tyto tři jsou `DERIVED`, ne přímo dotazované.*

**Invariant I2:** 1 665 + 7 590 + 4 369 = **13 624** ✅ přesně.

**Kritická poznámka k slovu „lifetime":** databáze pokrývá **33 dní**
(2026-07-30 → 2026-09-01), ne ~6 měsíců provozu bota. Každé „lifetime" číslo
odvozené z `closed_trades` — včetně `A_STRICT_TAKE` „lifetime 1 665 obchodů" —
je ve skutečnosti **33denní okno**. Vstupní audit toto neuvádí. Pro
`RESEARCH_PIVOT_CHARTER` požadavek „stabilita v ≥ 2 režimech / více letech" je
to zásadní: **taková data zde neexistují.**

## II.7 `A_STRICT_TAKE` — VERDIKT: NENÍ EDGE

Část I si stanovila konkrétní falsifikační kritérium. Bylo změřeno a **vystřelilo**.

### II.7.1 ρ změřeno — kritérium Části I fires

Část I (6.3): *„Tvrzení „SOLUSDT splňuje WR > 50 %" přežije pouze při ρ ≲ 0,2."*

| populace | n | **ρ(win)** | ρ(pnl) | Neff | Wilson 95 % | verdikt |
|---|---|---|---|---|---|---|
| `A_STRICT_TAKE` vše | 1 665 | **+0,4248** | +0,3154 | 672,1 | [45,01 %; 52,54 %] | **protíná 50 %** |
| **SOLUSDT** | 858 | **+0,4943** | +0,2358 | 290,4 | **[48,33 %; 59,72 %]** | **protíná 50 %** |
| ETHUSDT | 429 | +0,3622 | +0,3409 | 200,9 | [40,98 %; 54,67 %] | protíná 50 % |
| ADAUSDT | 378 | +0,2828 | +0,3150 | 211,4 | [31,56 %; 44,53 %] | pod 50 % |

**ρ = 0,494 je dvojnásobek prahu, při kterém tvrzení umírá.** Nezávislé potvrzení
mechanismu: **57,5 %** SOL `A_STRICT_TAKE` obchodů (493 z 857) vstupuje dřív, než
předchozí skončí — masivně překryté, tedy nezávislé pokusy to nejsou.

### II.7.2 Block bootstrap — **pouze SOLUSDT × `A_STRICT_TAKE`** (n = 858)

> **Rozsah:** tento bootstrap byl spuštěn **výhradně na SOLUSDT** (4 000
> převzorkování, seed 20260901). Pro `A_STRICT_TAKE` jako celek bootstrap
> spuštěn **nebyl** (`NOT_RUN`). Následující výsledek proto **nelze** použít
> jako charterový verdikt nad celým bucketem — jen nad buňkou SOL.

| block | WR 95 % CI | net 95 % CI (pp) |
|---|---|---|
| 1 (iid, při ρ=0,49 nesprávný) | [50,70 %; 57,46 %] nad 50 | [+15,56; +53,37] > 0 |
| 10 | [46,94 %; 60,94 %] **protíná** | [+1,79; +64,31] > 0 |
| **25** | [44,24 %; 62,59 %] **protíná** | **[−5,29; +72,11] protíná 0** |
| 50 | [44,12 %; 62,59 %] **protíná** | **[−7,51; +77,75] protíná 0** |

Při realistické délce bloku **padají obě nohy cíle současně — pro SOLUSDT**.
Charterový práh *„cluster-bootstrap 95 % CI lower > 0"*
(`RESEARCH_PIVOT_CHARTER.md:45`) je pro tuto buňku **nesplněn**. Protože SOL je
jediná buňka, která cíl vůbec zdánlivě splňovala, je to dostatečné k zamítnutí
tvrzení — ale formálně jde o výrok o SOL, ne o `A_STRICT_TAKE`.

### II.7.3 Rozdělení v čase — zisk leží celý v první části

**(a) Chronologické půlení** (naivní, s vážnou výhradou níže):

| segment | n | WR | net | PF |
|---|---|---|---|---|
| 1. polovina, 07-30 → 08-18T12:04 | 832 | 50,84 % | **+33,19 pp** | 1,636 |
| 2. polovina, 08-18T12:04 → 09-01 | 833 | **46,70 %** | **+0,52 pp** | **1,004** |

> **Toto NENÍ čistý out-of-sample test — je konfundovaný.** `A_STRICT_TAKE` má
> **696** řádků v segmentu A (před výpadkem), **0** v segmentu B (výpadek) a
> **969** v segmentu C (po opravě). Hranice půlení (08-18T12:04:32) leží
> **93 minut po nasazení opravy atribuce**, takže „1. polovina" je z 84 %
> (696/832) předvýpadková populace. Rozdíl mezi polovinami je proto stejně dobře
> rozdílem **kódové identity** jako rozdílem času. Zápis „07-30 → 08-18" navíc
> implikuje souvislé pokrytí, které kvůli výpadku a 65h stallu neexistuje.
> Plný purged nested walk-forward je `NOT_RUN` (II.9).

**(b) Rozdělení podle kódové identity** (čistší, protože hranice je věcná):

| segment | okno | n | WR | net |
|---|---|---|---|---|
| **A — před výpadkem** | 07-30 → 08-05 | 696 | **53,45 %** | **+35,63 pp** |
| B — výpadek atribuce | 08-05 → 08-18 | **0** | — | — |
| **C — po opravě** | 08-18 → 09-01 | 969 | **45,41 %** | **−1,92 pp** |

> **Po opravě atribuce je `A_STRICT_TAKE` čistě ZTRÁTOVÝ** (969 obchodů, 2 týdny,
> WR 45,41 %, **−1,92 pp**). Veškerý vykazovaný zisk (+35,63 pp) pochází ze
> segmentu A — z prvních šesti dnů databáze. Toto je nejsilnější jednotlivý
> výsledek celé relace a **nezávisí** na volbě půlicího bodu.
>
> Segment B má nula `A_STRICT_TAKE` řádků triviálně — během výpadku neměl
> **žádný** obchod bucket, takže se do tohoto bucketu nemohl zařadit. Není to
> tvrzení o obchodní aktivitě.

Charterový práh *„OOS PF ≥ 1,20"* → **nesplněn** oběma způsoby dělení
(1,004, resp. PF < 1 v segmentu C).

### II.7.4 Časová koncentrace — dva dny

**Oprava proti dřívějšímu znění Části II:** označení `2026-W30` bylo popsáno jako
„2 dny". To bylo nesprávné — `strftime('%W')` týden 30 pokrývá v datech
**2026-07-30 až 2026-08-02, tj. 4 kalendářní dny** (ověřeno dotazem
`COUNT(DISTINCT date(...))` = 4). Ruční interpretace kalendářního týdne byla opět
chybná; níže proto **denní** data, ne týdenní.

**Denní rozklad (`CURRENT_OBSERVED`) — skutečná koncentrace:**

| den | `A_STRICT_TAKE` n | WR | net | SOLUSDT net |
|---|---|---|---|---|
| **2026-07-30** | 28 | **100,0 %** | **+20,98 pp** | — (0 SOL) |
| **2026-07-31** | 350 | 52,0 % | **+22,91 pp** | **+27,38 pp** |
| 2026-08-01 | 18 | 44,4 % | −0,86 | −0,53 |
| 2026-08-03 | 236 | 54,7 % | −4,07 | +1,12 |
| 2026-08-30 | 73 | 58,9 % | +11,67 | +4,85 |
| *ostatních 17 dnů* | 960 | — | **−16,92** | — |

```
07-30 + 07-31 = +43,89 pp   >  CELÝ lifetime zisk +33,71 pp
zbylých 20 dnů = -10,18 pp  (kumulativně ztrátových)
SOLUSDT: 07-31 samo = +27,38 pp = 79,7 % z celkových +34,34 pp
```

**Dva dny obsahují víc než celý vykázaný zisk; všechny ostatní dny dohromady
jsou ztrátové.**

> **Anomálie hodná zmínky:** 2026-07-30 má `A_STRICT_TAKE` **WR 100,0 %
> (28/28)** — a je to **první den databáze**. Stoprocentní denní WR na 28
> obchodech je krajně nepravděpodobný pod jakoukoli realistickou hypotézou.
> Pravděpodobnější vysvětlení je artefakt hranice dat (databáze začíná
> 07-30T11:58 a `A_STRICT_TAKE` první řádek 12:37 — možná neúplný import nebo
> ořez). **Příčina `NOT_RUN`.** Dokud není objasněna, měl by být 07-30 z každé
> výkonnostní statistiky vyloučen jako podezřelý — což by zisk snížilo o dalších
> 20,98 pp a `A_STRICT_TAKE` by se dostal hluboko do záporu.

Toto je **přesně vzorec selhání**, který `RESEARCH_LONGHORIZON_FINDINGS.md`
použil k zamítnutí donchian/xsec („všechen zisk v jednom roce"). Aplikováno
konzistentně, `A_STRICT_TAKE` padá stejně — jen na denní, ne roční škále.

### II.7.5 Souhrn proti charterovému evidence baru

> **Metodická výhrada, která platí pro celou tabulku.** Charterové prahy jsou
> definovány pro **purged nested walk-forward** (`RESEARCH_PIVOT_CHARTER.md`,
> bod 4). Ten **nebyl proveden** (`NOT_RUN`, II.9). Níže jsou tedy
> **in-sample analogie / proxy** těchto prahů, ne formální charterové verdikty.
> Část I (6.1) to stanovila správně a Část II to musí dodržet stejně.

| charterový práh (`RESEARCH_PIVOT_CHARTER.md:45–47`) | proxy výsledek | rozsah |
|---|---|---|
| OOS PF ≥ 1,20 | **FAIL** (1,004 při půlení; PF < 1 v segmentu C) | `A_STRICT_TAKE` |
| expectancy > 0 s rezervou +2–3 bps | **FAIL** (+0,06 bps; segment C záporný) | `A_STRICT_TAKE` |
| cluster-bootstrap CI dolní mez > 0 | **FAIL** (block ≥ 25 protíná 0) | **pouze SOLUSDT** |
| ≥ 200 OOS fills | **PASS** nominálně (833); Neff ≈ 290 pro SOL | `A_STRICT_TAKE` |
| stabilní v ≥ 2 režimech | **PASS** doslovně: BULL +24,10 (n=585) i BEAR +15,77 (n=932) kladné | `A_STRICT_TAKE` |
| žádný symbol > 50 % zisku | **FAIL** (SOL = 101,9 % netto zisku), in-sample | `A_STRICT_TAKE` |

**4 ze 6 prahů nesplněno, 2 splněny.**

> **Oprava proti dřívějšímu znění Části II**, které uvádělo „5 ze 6 nesplněno"
> a režimový práh hodnotilo jako „částečný FAIL". To bylo nekorektní ve dvou
> směrech: (a) charter požaduje doslova *„stable in ≥ 2 regimes"* a BULL i BEAR
> jsou obě kladné, tedy **splněno**; (b) „částečný FAIL" stál na RANGING (n=58)
> a QUIET_RANGE (n=90), tj. na vzorcích pod prahem `N < 200`, u nichž vlastní
> pravidlo tohoto reportu (§5.7) headline verdikt **zakazuje**. Nadhodnotit
> počet selhání je metric-gaming stejně jako ho podhodnotit — jen v opačném
> směru.

**Závěr (opatrně formulovaný):** `A_STRICT_TAKE` **není prokázaný edge** a
**není kandidát na posílení**. Padá na 4 ze 6 proxy-prahů vlastního evidence
baru projektu, jeho zisk je koncentrován do dvou dnů, po opravě atribuce je
záporný a jeho jediné cíl-splňující číslo se rozpadá při změřeném ρ = 0,49.

> **Formulační poznámka:** dřívější znění tvrdilo „`A_STRICT_TAKE` **není
> edge**". Data podporují „**edge není prokázán a padá na vlastním prahu**", ne
> důkaz neexistence. Směr rozhodnutí (NO-GO) je tím nedotčen, formulace je
> opravena — Část I (6.6) volila správnější znění a Část II ho tímto přebírá.

> **Toto je nejdůležitější zjištění celé relace a obrací závěr vstupního auditu.**
> Audit tvrdil: *„A_STRICT_TAKE … obraz je výrazně lepší … blízko cíli, ne od
> cíle vzdáleno"* a navrhoval na něm postavit linii B. Živá data ukazují, že
> jeho zdánlivá kvalita je vysvětlitelná (a) in-sample výběrem, (b) dvěma dny,
> (c) jediným symbolem a (d) předpokladem nezávislosti, který je při ρ = 0,49
> neudržitelný.

## II.8 Revidované decision packety

| | Část I | **Část II (platí)** | Důvod změny |
|---|---|---|---|
| **B1** admission threshold | `GO_FOR_RESEARCH` | **`NO-GO`** | Uvolnit práh znamená vyrábět více obchodů typu, který na vlastním evidence baru padá 5 ze 6 prahů. Zvýšilo by to objem ztrátové populace. |
| **B2** SOL koncentrace | `DEFER` | **`NO-GO`** | Otázka „přežije edge robustnost?" je **zodpovězena: ne.** ρ=0,494, OOS PF 1,004, 78,7 % zisku v jednom týdnu. Není co odkládat. |
| **B3** snížit starvation-discovery | `NO-GO` pro změnu | **`NO-GO` pro změnu** (nezměněno) | Precedenty self-blokovaných recovery bucketů platí dál. A1 kontrakt řeší měřicí motivaci bez dotyku logiky. |

**Nový packet B0 (nahrazuje prioritu B1/B2):**

| Položka | Obsah |
|---|---|
| **Hypotéza** | Systém **nemá** žádnou identifikovanou ziskovou populaci. Všechny čtyři A1 pohledy mají zápornou expectancy; jediný kladný (`A_STRICT_TAKE` +0,02 pp) je in-sample artefakt. |
| **Falzifikační test** | Najít **jakoukoli** předem specifikovanou podmnožinu, která projde charterovým barem na skutečně out-of-sample datech. |
| **Data provenance** | `closed_trades` — ale pozor: **33 dní historie**, což je pod charterovým požadavkem na víceleté/vícerežimové ověření. |
| **Risk boundary** | Žádná změna admission, sizingu, prahů. Žádný deployment. |
| **Rozhodnutí** | **`GO_FOR_RESEARCH`** — ale výzkum musí směřovat k **prodloužení historie a k nové informační třídě** (charter, sekce „Candidate directions"), ne k dalšímu prosévání současné signální cesty, která je vyčerpána. |

## II.9 Co zůstává `NOT_RUN` / `NOT_VERIFIED`

**`NOT_RUN` (nadále):**
1. Firestore cross-check — vyžaduje credentials, nebyly poskytnuty.
2. Rekonstrukce atribuce K2 z journalctl logů — retence journalu je s vysokou
   pravděpodobností kratší než stáří těchto řádků (08-05 až 08-18), ale nebylo
   ověřeno.
3. Purged walk-forward s embargem — chronologický half-split proveden, plný
   purged nested walk-forward ne (a při 33 dnech dat by měl nízkou vypovídací
   hodnotu).
4. Příčina hranice `2026-07-30T11:58:43` (rotace / reset / restore databáze).
5. Příčina zlomu atribuce **2026-08-05T11:13** — kód (`local_persistent_cache.py`)
   napovídá, že `save_closed_trade()` atribuci nezapisoval až do opravy 08-18,
   ale segment A (před 08-05) ji má vyplněnou na 100 %. **To si odporuje.**
   Nevysvětleno; `learning_archive.sqlite` má mtime `2026-08-05T10:41:49`, tedy
   83 sekund po posledním atribuovaném řádku — nápadná časová shoda, ale
   archiv **neobsahuje tabulku `closed_trades`** (jen `learning_archive_events`,
   5 022 řádků), takže hypotézu „import z archivu" nepotvrzuje ani nevyvrací.
6. Size-vážené P&L (`SUM(pnl_usd)`) — sloupec existuje, nedotazován.

**`NOT_VERIFIED` (nadále):**
1. Běžící produkční SHA vs. pracovní strom.
2. Přesný čas nasazení commitu `6131899` (empirická hranice 08-18T10:31:48 je
   horní odhad; čas commitu 10:31:29 je dolní).
3. Že `lifetime_n = 14 831` je počítáno stejnou definicí „uzavřeného obchodu"
   jako řádky v `closed_trades`.

## II.10 Nové nálezy mimo zadání (hlášeno, neřešeno)

1. **`shadow_excursion.sqlite` má 8,95 GB** a disk `/` je na **87 % (4,9 GB
   volných)**. mtime `2026-07-23`, tedy ~40 dní bez zápisu — pravděpodobně
   opuštěný artefakt. **Provozní riziko zaplnění disku.** Nezasahoval jsem
   (read-only relace); doporučeno k samostatnému posouzení.
2. **`learning_metrics` a `calibration_state` v `cache.sqlite` mají 0 řádků**;
   `learning_database.trades` má 86 řádků s `MAX(exit_ts) = 2026-06-26` a jeden
   řádek s `exit_ts` v roce 1970 (poškozený timestamp). Tyto tabulky jsou mrtvé.
3. **`bucket=NULL` produkce ustala** `2026-08-31T21:55:08`; 2026-09-01 má 0 %.
   Nevyšetřeno, zda jde o normální variabilitu evidence-collection cesty, nebo
   o zastavení té cesty.

## II.11 Counters — Část II

```text
real orders initiated by this session          = 0
private exchange calls initiated by this session = 0
production writes initiated by this session    = 0
deployment actions initiated by this session   = 0
SSH sessions (authorized, read-only)           = 6
SQL statements executed                        = SELECT / PRAGMA only
production DB writes                           = 0
files written on the production host           = 0   (skripty poslány přes stdin)
WAL/SHM files created                          = 0   (journal_mode=delete, mode=ro)
source patches                                 = 0
repository files modified                      = 1   (pouze tento report)
git commits / pushes                           = 0

live metrics                                   = CURRENT_OBSERVED (2026-09-01 09:00-09:06Z)
runtime content identity                       = NOT_VERIFIED
REAL trading                                   = ABSOLUTE NO-GO
Kolo 9 funding-carry                           = NO-GO (nezměněno, nedotčeno)
```

## II.12 Doporučené kroky po Části II

1. **Přestat stavět na `A_STRICT_TAKE`.** Body B1/B2 vstupního auditu jsou
   `NO-GO`. Jeho čísla jsou artefakt; opakovat je jako „slibná" by bylo
   metric-gaming.
2. **Opravit terminologii „lifetime"** — v dashboardu i reportech. Data pokrývají
   33 dní; dvě různé báze (13 624 řádků vs. `lifetime_n` 14 831) se nesmí mísit.
3. **Zavést A1 kontrakt jako report** (sekce 5 + II.6). Nyní má živá čísla a
   nulové obchodní riziko.
4. **Vyšetřit zlom atribuce 2026-08-05** (II.9 bod 5) — kód a data si odporují,
   což znamená, že rozumíme write path hůř, než jsme mysleli.
5. **Posoudit `shadow_excursion.sqlite` (8,95 GB) vůči 4,9 GB volného místa.**
6. **Zvážit source-side tagging `P0_GATE` cesty** — K1 (762 řádků, 9 % post-fix
   objemu) vzniká dál a je trvale neatribuovaná. Nezměněno oproti Části I,
   sekce 12 bod 8.
7. **Prodloužit historii** před jakýmkoli dalším edge-hledáním. Při 33 dnech
   nelze splnit charterový požadavek na vícerežimovou/víceletou stabilitu ani
   principiálně.

---

*Část II vznikla s výslovnou autorizací operátora pro read-only SSH. Do produkční
databáze nebylo zapsáno nic, na produkční host nebyl uložen žádný soubor, žádný
zdrojový kód ani konfigurace nebyly změněny. `REAL trading = ABSOLUTE NO-GO`
platí beze změny.*
