## PRICINA

**Přetížení při `research-eval` je věrohodná hypotéza. Přímý souběh obou služeb v okamžiku timeoutu časová osa nepodporuje.** Autodeploy skončil v 17:46:42 UTC, tedy 74 sekund před otevřením pojistky v 17:47:56. `research-eval` tehdy běžel a skončil v 17:48:14. Stonkfly předchozí samostatné běhy autodeploy přežil. [Časová osa incidentu](/C:/Projects/CryptoMaster_srv/docs/codex_prompts/CODEX_DECISION_STONKFLY_TIMEOUT_CAUSE_2026-12-14.md:5)

Po odeslání požadavku čeká runtime na odpověď workeru **výchozích 30 sekund** podle monotónních hodin. V párovém režimu worker před odpovědí dokončí inferenci i checkpoint. Čekání na CPU, zápis checkpointu i doručení odpovědi se tedy mohou promítnout do stejné lhůty. Samotný `TimeoutError` neurčuje, která část ji vyčerpala. [Čekání na odpověď](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:342) · [Výchozí limit](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/config.py:68) · [Pořadí operací workeru](/C:/Projects/CryptoMaster_srv/src/services/stonkfly/runtime.py:101)

- **Autodeploy** při každém běhu prochází zdrojový strom pomocí `compileall`. Při dostupné aktualizaci může kompilovat také dočasný pracovní strom. Vybrané testy spustí při `RUN_FULL_TESTS=true` a dostupném pytestu, poté volá audit logů. Řádek `Listing 'src/services/stonkfly'...` dokládá průchod adresářem. Spuštění testů při incidentu z něj určit nelze. [Kompilace a testy](/C:/Projects/CryptoMaster_srv/scripts/hetzner_paper_train_deploy_and_audit.sh:217) · [Audit](/C:/Projects/CryptoMaster_srv/scripts/hetzner_paper_train_deploy_and_audit.sh:300)
- **Repozitář obsahuje `deploy/research_eval/run_eval.sh`.** Vytváří SQLite zálohu `cache.sqlite`, nad kopií počítá reporty a replay a celou kopii načte pro SHA-256. Podle měření měla tato DB **26,6 MB**. Čtení **12,5GB** `shadow_excursion.sqlite` tento skript nedokládá. Shoda se serverovým skriptem i historická CPU/I/O latence jsou `NOT_VERIFIED`. [Záloha a replay](/C:/Projects/CryptoMaster_srv/deploy/research_eval/run_eval.sh:28) · [Hash kopie](/C:/Projects/CryptoMaster_srv/deploy/research_eval/run_eval.sh:69) · [Velikosti DB](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_stonkfly_tag/verify_24h.md:33)

## OPATRENI

**Před během 14. 12. v 17:47 UTC schvaluji jedinou změnu `CPUWeight=20` pro `research-eval`.** Při soutěži o dvě vCPU sníží podíl CPU celé vyhodnocovací služby. Stávající `Nice=19` a `IOSchedulingClass=idle` již platí. Opatření lze použít bez restartu bota.

Soubor `/etc/systemd/system/cryptomaster-research-eval.service.d/90-cpu-weight.conf`:

```ini
[Service]
CPUWeight=20
```

Po `systemctl daemon-reload` ověřit `systemctl show cryptomaster-research-eval.service -p CPUWeight -p Slice -p DropInPaths`. Při plánovaném běhu ověřit hodnotu `20` také v `cpu.weight` aktivní cgroup služby. Porovnat SHA-256 serverového `run_eval.sh` s repozitářem.

Úspěch vyžaduje dokončený `research-eval`, pokračující `tick complete`, žádný nový `worker_error:TimeoutError` a nový kompletní pár frozen/plastic. Zaznamenat, zda výpočet páru skutečně probíhal během evaluace. Bez překryvu zůstane účinek opatření `NOT_VERIFIED`.

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-14 · Codex · Při timeoutu běžel `research-eval`, autodeploy skončil o 74 s dříve. Příčina prodlevy zůstává neověřená.  
Schválen `CPUWeight=20` pouze pro `research-eval`, bez restartu bota. Účinek ověřit při skutečném překryvu s výpočtem páru.