# Codex: zabránit opakování timeoutu Stonkfly (2026-12-14)

Česky, max. ~500 slov, read-only. Nejdřív `docs/agents/SHARED_STATE.md` a `_workspace/2026-12-14_codex_decision_verify_24h.md`.

## Fakta ze serveru (read-only, 2026-12-14)
- Pojistka Stonkfly se otevřela 2026-12-11 v 17:47:56 UTC (`worker_error:TimeoutError`). V tu chvíli běžel `cryptomaster-research-eval.timer` (spouští se v 05:47 a 17:47 UTC; služba končila 17:48:14) a krátce předtím `cryptomaster-autodeploy.timer` (každé 2 h, např. 09:49, 11:49; služba končila 17:46:42). V 17:46:32 je v syslogu `bash[...]: Listing 'src/services/stonkfly'...` (výstup compileall).
- Stonkfly přežil samostatné běhy autodeploy (09:49–15:49), první běh research-eval v 17:47 ne.
- Server: 2 vCPU, RAM 3,8 GB, swap 0, load ~3–4. Žádný OOM ani chyba kernelu, WAL 0.
- `cryptomaster-research-eval.service`: `Nice=19`, `IOSchedulingClass=idle`, `ExecStart=/bin/bash /opt/cryptomaster_research/run_eval.sh`, `TimeoutStartSec=20min`.
- `cryptomaster-autodeploy.service`: `Nice=0`, `IOSchedulingClass=best-effort`, `ExecStart=/opt/CryptoMaster_srv/scripts/hetzner_paper_train_deploy_and_audit.sh`.
- `cryptomaster.service`: `Nice=0`, bez CPUWeight.
- Bot byl restartován po schválení Codexem, aby se Stonkfly znovu zapnul.

## Rozhodni
1. `PRICINA`: je souběh obou služeb dostatečné vysvětlení? Ověř v kódu (`run_eval.sh` není v repu; `scripts/hetzner_paper_train_deploy_and_audit.sh` ano), co tyto skripty dělají (compileall, testy, čtení velkých SQLite?) a čím mohou zdržet worker Stonkfly déle než jeho timeout (cituj timeout z `src/services/stonkfly/runtime.py`).
2. `OPATRENI`: nejmenší změna před dalším během dnes v 17:47 UTC, bez editace `src/services/stonkfly/`. Např. drop-in pro autodeploy (`Nice=19`, `IOSchedulingClass=idle`, `CPUWeight=20`), `CPUWeight` pro research-eval, posun časovače, aby se služby nepotkaly, nebo `CPUWeight=1000` pro `cryptomaster`. Napiš přesné soubory drop-in a ověření. Pokud nic nepomůže bez restartu bota, řekni to.
3. `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 řádky).
