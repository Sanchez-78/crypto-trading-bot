# Claude prompt — CryptoMaster cesta k cíli: measurement-first follow-up

## 0. Účel a závazná hranice

Navazuj na `BOT_COMPLETE_AUDIT_AND_PATH_TO_GOAL_2026-09-01.md`. Cíl je poctivě
ověřit, zda bot dosahuje `WR > 50 %` **a** kladného paper P&L, bez
metric-gamingu. Audit uvádí, že blended výsledek cíle nyní nesplňuje, zatímco
`A_STRICT_TAKE` je slibný, ale malý a koncentrovaný vzorek.

Tato relace je report/research-only. REAL trading zůstává absolutní `NO-GO`.
Pozitivní výsledek nesmí sám o sobě povolit deployment, změnu execution logiky,
position sizing ani uvolnění admission prahů.

Primární pořadí práce:

1. A2 — forenzně vysvětlit `bucket=None`.
2. A1 — navrhnout transparentní oddělené metriky real-signal vs. exploratory.
3. Teprve po evidenci připravit decision packet pro B1/B2/B3; žádný source patch
   ani nasazení v této relaci.

## 1. Vstupní tvrzení (REPORTED, nikoli nově ověřená)

Z auditního dokumentu přebíráš pouze jako `REPORTED`:

- recent-100 WR přibližně 21–25 %, lifetime PF 0,667 a záporná expectancy;
- lifetime `A_STRICT_TAKE`: 1 665 obchodů, WR 48,8 %, PF 1,191, kladné P&L;
- `A_STRICT_TAKE` je silně koncentrován v SOLUSDT;
- `bucket=None` tvoří 4 369 z 13 587 historických obchodů (32,2 %);
- posledních 24 h obsahuje 44 netagovaných obchodů z 694;
- většina objemu pochází z exploratory/control bucketů;
- funding-carry Kolo 9 je NO-GO a Kolo 10 je samostatná probíhající práce;
- žádné historické/live číslo se nesmí povýšit na `CURRENT_OBSERVED`, pokud nebylo
  v této relaci bezpečně a reprodukovatelně ověřeno.

## 2. Povolený a zakázaný rozsah

Povolené read-only vstupy:

- tento audit;
- `RESEARCH_PIVOT_CHARTER.md`;
- `RESEARCH_FUNDING_CARRY_FINDINGS.md`;
- `RESEARCH_LONGHORIZON_FINDINGS.md`;
- explicitně relevantní research/evidence dokumentace a statické SQL/schema
  definice, pouze pokud jsou dostupné v pracovním stromu.

Povolený nový artefakt:

- `CLAUDE_BOT_AUDIT_A2_A1_REPORT_2026-09-01.md`.

Bez výslovného nového povolení nesmíš editovat `src/**`, `bot2/**`, dashboard,
systemd, research skripty, runtime data, auditní vstupní dokument, databáze,
WAL/SHM, ani produkční konfiguraci. Neprováděj deployment, SSH, exchange/private
API, real order, migration, cleanup runtime dat, git commit/push nebo destruktivní
git operaci. Nehádej význam `bucket=None` a nedoplňuj historické NULL atributy.

Pokud jediný důkaz vyžaduje produkční host nebo credential, uveď `NOT_RUN` nebo
`NOT_VERIFIED`; neobcházej hranici.

## 3. Bezpečnost a command discipline

Každý shell příkaz musí začínat `rtk` a používat `python -I -S -B`, pokud je
Python nezbytný. Nepřebírej `dict(os.environ)`. Nepiš do runtime cest, `.env`,
credentialů, SQLite/WAL/SHM ani cache mimo explicitně povolený dočasný research
cache.

Neimportuj aplikační runtime moduly jen kvůli pohodlnému výpočtu. Preferuj
statické čtení, izolovaný analytický skript a syntetické fixtures. Veřejná HTTP
data jsou povolena jen pokud jsou nezbytná, URL a interval jsou předem uvedené,
requesty jsou bounded a výsledek je reprodukovatelně manifestován. Pokud síť není
dostupná, výsledek je `NOT_RUN/INCOMPLETE_DATA`, nikoli nulová hodnota.

## 4. Fáze A2 — forenzika `bucket=None`

Nejdříve zafixuj analytický kontrakt:

- přesný zdroj řádků, deduplikace podle canonical trade identity a precedence
  mezi stores;
- denominator: všechny closed rows po dedupe, zvlášť řádky bez bucketu;
- rozlišení `NULL`, prázdného řetězce, neznámé hodnoty a `paper_evidence_collection`;
- žádné přepsání missing attribution na `exploration` nebo `A_STRICT_TAKE`.

Pro každý `bucket=None`/missing row zjisti pouze z existujících atributů:

- symbol, side, entry/close čas, exit reason, source/paper_source;
- admission route/reason, regime, TP/SL profile, strategy/bucket metadata;
- caller/path marker, pokud je skutečně persistován;
- zda stejná trade identity existuje v jiném store s úplnější atribucí.

Výstup musí mít:

- count po dedupe a cross-store reconciliation;
- tabulku kategorií: deterministically attributable / ambiguous / missing;
- konkrétní source/call-path hypotheses označené `INFERENCE`, ne jako fakt;
- seznam řádků, které zůstávají `unqualified` a nesmí vstoupit do strict-signal
  metrik bez explicitního pravidla;
- invariant `sum(categories) == reconciled_missing_bucket_total`.

Zakázané závěry: „bucket=None je určitě A_STRICT_TAKE“, „bucket=None je určitě
explorace“ nebo „NULL lze bezpečně doplnit podle nejbližšího bucketu“.

## 5. Fáze A1 — transparentní metriky

Navrhni reportovací kontrakt, nikoli implementaci dashboardu. Minimální pohledy:

1. `BLENDED_ALL_CLOSED` — všechny reconciled closed rows, s explicitním podílem
   unknown/unqualified.
2. `REAL_SIGNAL_QUALIFIED` — pouze explicitně kvalifikované non-control bucket(y),
   včetně přesné definice.
3. `EXPLORATION_AND_CONTROL` — learning/discovery/control bucket(y).
4. `UNKNOWN_ATTRIBUTION` — `bucket=None`, NULL/unknown source a neřešitelné řádky.

U každého pohledu uveď N, WR denominator, gross win/loss, PF, expectancy, net
P&L basis, timeout/SL/TP rozklad, symbol share a období. U malých vzorků uveď
confidence interval/effective N a nepoužívej headline „splněno“.

`A_STRICT_TAKE` nesmí být označen jako prokázaný edge jen na základě lifetime
agregátu: musí být uvedena symbolová koncentrace, kalendářní/regime split,
out-of-sample hranice a citlivost na náhodu. Reportovací oddělení metrik nesmí
měnit admission ani obchodní chování.

## 6. Decision packet pro B1/B2/B3

Tato relace smí pouze rozhodnout, zda je další výzkum oprávněný:

- B1 admission threshold: nejprve shadow/backtest nebo A/B evidence; žádné live
  uvolnění prahu bez předem definovaného holdoutu, cost modelu a rollbacku.
- B2 SOL koncentrace: nejprve ověřit, zda edge přežívá purged walk-forward,
  jiné roky/regimes a concentration cap; žádné zvýšení sizingu.
- B3 starvation discovery: nejprve doložit, že snížení objemu nezpůsobí nový
  starvation/stall stav; žádná změna recovery mechanismu.

Každý packet musí obsahovat hypotézu, falsifikační test, acceptance threshold,
data provenance, risk boundary a explicitní `GO_FOR_RESEARCH | DEFER | NO-GO`.

## 7. Metodika a anti-metric-gaming pravidla

- Neměň denominator, bucket taxonomy, costs, exit rules ani období kvůli lepšímu
  výsledku.
- Každá metrika má numerator, denominator, časové okno a dedupe pravidlo.
- Unknown/missing rows se vykazují, neodhazují.
- Odděluj pre/post-fix, code/config identity a live vs. research data.
- Nepřeváděj syntetický nebo backtestový výsledek na live evidence.
- Jeden symbol nesmí být skrytě prezentován jako robustní multi-symbol edge.
- Funding-carry Kolo 10 zůstává oddělené; jeho pozitivní výsledek neruší Kolo 9
  NO-GO bez splnění jeho vlastního auditu.

## 8. Povinná struktura výsledného reportu

`CLAUDE_BOT_AUDIT_A2_A1_REPORT_2026-09-01.md` musí obsahovat:

1. status a scope;
2. source/data identity a provenance (`REPORTED`, `CURRENT_OBSERVED`,
   `NOT_VERIFIED`, `NOT_RUN`, `INCOMPLETE_DATA`);
3. přesný analytický kontrakt a dedupe;
4. bucket=None reconciliation a invarianty;
5. čtyři metrické pohledy A1;
6. A_STRICT_TAKE concentration/robustness caveat;
7. decision packets B1/B2/B3;
8. oddělení Kolo 9/Kolo 10 funding-carry;
9. limity a neověřené otázky;
10. přesná command/evidence tabulka;
11. counters a bezpečnostní status;
12. doporučené další kroky.

Status nahoře musí být konzistentní:

```text
overall engineering status = PARTIAL
measurement remediation = REPORT_ONLY | PARTIAL
strategy remediation = NOT_RUN
REAL trading = ABSOLUTE NO-GO
deployment = NOT_RUN
live verification = NOT_VERIFIED
```

## 9. Acceptance / done gate

Hotovo je pouze tehdy, když:

- `bucket=None` má úplný denominator a žádné silent imputation;
- všechny čtyři pohledy mají explicitní N a definice;
- A_STRICT_TAKE je prezentován s concentration/effective-N caveat;
- žádný pozitivní výsledek nepovoluje REAL/deployment/source patch;
- Kolo 9 NO-GO zůstává zachováno;
- report rozlišuje `NOT_RUN`, `INCOMPLETE_DATA` a `NOT_VERIFIED`;
- přesné příkazy a jejich výsledky jsou reprodukovatelné;
- nebyly editovány produkční/research skripty ani runtime artefakty;
- finální report projde druhou statickou kontrolou po všech opravách.

Pokud nelze získat úplná data, terminální výsledek je `PARTIAL` s decision
packetem, nikoli předstírané uzavření cíle.

## 10. Povinný český handoff

Na konci odpověz česky: stav cíle, stav bucket=None, čtyři metrické pohledy,
A_STRICT_TAKE caveat, rozhodnutí B1/B2/B3, Kolo 9/Kolo 10 status, přesné
NOT_RUN/NOT_VERIFIED položky, změněné soubory, příkazy, bezpečnostní counters a
potvrzení `REAL trading = ABSOLUTE NO-GO`.

```text
real orders initiated by this session = 0
private exchange calls initiated by this session = 0
production writes initiated by this session = 0
deployment actions initiated by this session = 0
research/runtime writes = NOT_VERIFIED
live metrics = NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```
