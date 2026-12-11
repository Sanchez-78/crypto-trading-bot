# Omezený PAPER průzkum a dokončené svíčky

Zadání: získávat více skutečných PAPER výsledků pro adaptaci i za cenu virtuálních
ztrát. Jde o experiment, nikoli potvrzení edge. REAL zůstává zakázán.

## Doložený problém

K 23. 10. 2026 06:05 UTC běžel původní proces od 21. 10.; portfolio mělo
123 uzavření, WR 31,7073 % a čisté P/L −0,95682 USD. Stonkfly mělo 433 přijatých
párů, ale žádný běžný BTC kandidát dosud nevyužil kontext.

Generátory odmítají většinu situací před routerem. V jednorázově zachycené historii
sedmi symbolů (22. 10., 1 000 minutových svíček/symbol, bez poslední neuzavřené)
prošly původním nákladovým pravidlem pouze dva kandidáty za přibližně 12 hodin
hodnotitelného období. Historický BBO chybí; replay používá výslovný scénář spreadu
3 bps. Není to backtest P/L ani měření dosažené frekvence obchodů.

Navíc poslední rozpracovaná svíčka vstupovala do výpočtu volume/range expansion
proti celým minulým minutám. Pevná fáze REST refresh mohla průrazové vstupy
systematicky podhodnocovat. Profil dokončených svíček tuto chybu odstraňuje.

## Jediná cesta

Existující CandleCache → dokončený snapshot → existující režim a tři nativní
generátory → StrategySignal → centrální cost/P0/learning/risk → finální kontrola
rozpočtu a živého quote → existující PaperTradeExecutor → close journal →
canonical SQLite → další rozhodnutí a existující Firebase bridge/outbox/quota.

Neexistuje nový executor, feed, runtime, cache, databáze ani systemd služba.
Stonkfly nadále pouze poskytuje validovaný frozen kontext pro BTC. Plastic je
oddělená research kontrola; neurální BUY/SELL samo neotevírá pozici.

## Výslovná změna admission pravidla

`PAPER_COST_EXPLORATION_ENABLED=true` povoluje samostatnému profilu PAPER evidence
vstup i při modelovaném záporném edge. Dosavadní veto kladného očekávaného edge
se tedy pro tento profil **mění**; nejde o nezměněnou cost gate.

Výpočet hrubého pohybu, nákladů, poplatků, P0 segmentace, risk, velikosti pozic a
exitů se nepřikrášluje. Počáteční omezení experimentu:

- známý native setup a kladný původní odhad hrubého pohybu;
- modelované all-in náklady nejvýše 20 bps, čistý odhad nejméně −15 bps;
- nejvýše 6 skutečných vstupů za klouzavou hodinu a 48 za 24 hodin;
- nejméně 30 minut mezi vstupy stejného symbolu napříč strategiemi;
- před každým open opětovná kontrola budgetu, stáří svíčky a nákladů podle quote
  starého nejvýše 5 sekund;
- stávající P0 evidence eligibility, learner a risk musí samostatně povolit vstup;
- `strict_ev=false`, `readiness_eligible=false`, REAL vždy OFF.

Limity jsou rozpočet experimentu, nikoli optimalizované obchodní parametry.
Generátory pouze vracejí více kandidátů volitelným argumentem
`include_cost_rejected`; samy nemají execution side effect. Výchozí chování zůstává
původní. Centrální router vyžaduje přesný profil, registraci evidence-only,
explicitní PAPER konfiguraci a skutečný callback původního learneru.

Učení zůstává chronologické a post-cost. Ztráty snižují pravděpodobnost dalších
admisí daného kontextu, kontrolní podíl a periodické sondy zachovávají průzkum.
Budget omezuje i warmup/control/probe. Prvních pět uzavření kohorty je warmup.
Žádná z těchto vlastností nezaručuje postupné snížení ztrát nebo kladný výsledek.

## Identita a restart

Příznaky jsou výchozím stavem vypnuté:

```
PAPER_COMPLETED_CANDLE_LEARNING_ENABLED=false
PAPER_COST_EXPLORATION_ENABLED=false
```

Dokončený cost-positive profil má `strategy_version=closed_bar_v2` a source
`<strategy_id>_closed_v2`. Omezený průzkum má `strategy_version=paper_probe_v2` a
source `<strategy_id>_paper_probe_v2`. Všechny tři strategie mají oddělenou evidenci
a staré výsledky se do nové kohorty nepřelévají. Historie ani learning state se
nemažou. ID obsahuje profil, strategii, symbol, stranu, režim a čas konce baru;
neural wake, retry a restart stejného vstupu nevytvoří nové ID.

Budget počítá otevřené pozice a immutable close journal v tomto pořadí a deduplikuje
trade_id. Zahrnuje pending, uncertain, quarantined i learning-skipped uzavření,
která nemusejí být v learnerově canonical projekci. Restart, nový den UTC nebo
změna learning kohorty jej nevynulují. Čtení je read-only, omezené počtem řádků a
časem; poškození/chybějící deník znamená zákaz nového průzkumného vstupu.

Dokončení svíčky vyžaduje `open_time+60s <= min(now, úspěšný fetch-start)` pod
stejným zámkem jako data. Cached částečný bar se nesmí dokončit pouhým plynutím
času. Neplatné, duplicitní nebo neseřazené timestamps jsou odmítnuty. Freshness
se měří od konce dokončeného baru; původní tolerance 90 sekund se nezvyšuje.

## Evidence, cloud a vypnutí

Podepsaný odhad zůstává v `ev_at_entry` a canonical `predicted_net_edge_bps`.
Při nákladové výjimce je `cost_edge_ok=false`, `cost_edge_bypassed=true` a důvod
`bounded_paper_cost_learning`. Existing bridge tyto skalární údaje předává pouze
novému research profilu; původní profily zachovávají svůj kontrakt. Nevzniká další
Firebase writer ani per-tick cloud zápis.

Pro návrat ke kladnému cost filtru stačí vypnout `PAPER_COST_EXPLORATION_ENABLED`
v existující službě a restartovat po standardním preflight. Vypnutí i completed
flag vrací původní datový profil. Stav pozic a close journal se zachovává.

## Validace a meze

Testy pokrývají skutečné generátory, minutovou hranici, cache rollover, P0/risk,
záporný odhad přes broker→close→learning→cloud projection, restart/dedup,
rolling budget a jeho finální kontrolu v `run_live_tick`.

Offline dostupnost kandidátů s průzkumným pravidlem dosáhla rozpočtu 48 příležitostí
na stejném vstupu. Toto je horní mez při zjednodušeném pacingu, před position/risk
konflikty a adaptivním odmítnutím. Živé počty, P/L, Stonkfly attribution a dopad
na CPU/RAM/quota se musí ověřit po nasazení. Rozhodující je dopředná post-cost
evidence, nikoli počet kandidátů nebo zelené testy.
