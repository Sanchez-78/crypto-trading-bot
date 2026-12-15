## 1. Příčina

**Vnější soutěž o CPU přijímám jako nejpravděpodobnější spouštěč, se střední jistotou.** V 07:05:55 UTC, kdy se pojistka otevřela, běžela SSH kontrola, která opakovaně rozbalovala 167MB archiv a prohledávala 928MB syslog. Za 227 sekund spotřebovala 128 sekund CPU na dvouvCPU hostiteli. Poslední `research-eval` skončil už v 05:48:26 UTC. Oba jeho běhy s `CPUWeight=20` dokončily po 18 predikcích bez chyby. [Časová osa a měření](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_stonkfly_timeout2/evidence.md)

Mechanismus vypnutí je ověřený. Worker před odpovědí provede inferenci i checkpoint. Volající čeká podle monotónních hodin, při vypršení lhůty vyvolá `TimeoutError`, otevře pojistku a ukončí worker. Desetiminutový průměr CPU a spotřeba celé SSH relace neukazují, kolik z kritických 30 sekund worker čekal na CPU, checkpoint nebo doručení odpovědi. [Práce workeru](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:101) · [Čekání](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:284) · [Volání a obsluha chyby](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:342)

## 2. Obnova

**Schvaluji jediný řízený PAPER restart při plánovaném přechodu na cooldown 60 s kolem 11:37 UTC, při nule otevřených pozic.** Čekání stojí přibližně 4,5 hodiny sběru, tedy při dosavadní frekvenci asi 50 párů. Samostatný restart by přidal další mezeru ve sledování pozic a v měření ticků. Výpadek Stonkfly sám nemění počet otevření P0.8+, proto kvůli němu neposouvat 24hodinovou základnu. V reportu označit výpadek i interval SSH zátěže, který mohl ovlivnit p99 ticku. Chybějící páry zpětně nedoplňovat. [Podklady incidentu](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_stonkfly_timeout2/evidence.md) · [Preregistrace](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-14_stonkfly_paired_test_prereg.md)

## 3. Trvalé opatření

**Schvaluji (a) ihned, před změnou cooldownu.** Těžké kontroly spouštět v systémovém scope vedle služby bota. Celou pipeline včetně dekomprese umístit dovnitř scope, například pomocí této šablony:

```sh
systemd-run --scope --slice=system.slice -p CPUWeight=10 -p IOWeight=10 \
  nice -n 19 ionice -c3 sh -c '<celý kontrolní příkaz>'
```

Při první potřebné kontrole ověřit umístění a váhy aktivního scope. Používat časově omezený journal nebo předfiltrovaný soubor. Jediná změna prostředí při restartu v 11:37 UTC je samostatný drop-in cooldownu s tímto obsahem:

```ini
[Service]
Environment="PAPER_PROBE_SYMBOL_COOLDOWN_S=60"
```

Po restartu ověřit účinnou hodnotu `60` v procesu, režim PAPER, blokaci REAL, `tick complete`, absenci nového tracebacku, načtení checkpointu, nový úplný pár frozen/plastic a následný BTC tag. Objem vyhodnotit po 24 hodinách podle schválených kritérií. [Kritéria experimentu](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-14_codex_decision_verify_24h.md)

**(b) ponechat výchozích 30 s.** Env dovoluje až 120 s, ale hodnota vstupuje do podpisu konfigurace párového checkpointu. Přechod na 60 či 90 s by změnil jeho identitu a mohl změnit stáří i pokrytí párů dostupných před obchodem. **(c) odložit** kvůli širšímu dopadu na ostatní služby. **(d) odložit** do samostatného návrhu obnovy z ověřeného checkpointu po možném částečném zápisu stavu. [Konfigurace](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/config.py:68) · [Podpis a env](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/config.py:127) · [Identita checkpointu](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/paired_backend.py:104)

## 4. Monitoring

Ve stávajícím dohledu číst nové záznamy jednotky `cryptomaster.service` od posledního journalového kurzoru. Při `[STONKFLY_DISABLED]` ihned hlásit UTC čas a `reason`. Po restartu ověřit, že tentýž zdroj zachytil `[STONKFLY_INIT]`. Pro mezeru v retenci kontrolovat také aktuální `stonkfly_enabled` a `stonkfly_status` z existujících metrik. [Stav pojistky a metriky](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:568)

DECISION: obnovit Stonkfly při jediném PAPER restartu s cooldownem 60 s kolem 11:37 UTC; zavést (a) ihned a přírůstkový dohled nad pojistkou.

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-15 · Codex · Pravděpodobný spouštěč timeoutu č. 2 je CPU zátěž SSH kontroly. Schválen jeden PAPER restart s cooldownem 60 s kolem 11:37 UTC, bez posunu základny.  
Těžké kontroly ve scope s CPU/IO vahou 10. Pojistku hlídat přírůstkově, timeout ponechat 30 s.