# Nasazení opravy read_outcomes (soubory 2026-12-18 12:08 UTC, restart 2026-12-22 10:50:24 UTC)

**Schválení:** Codex r2 `APPROVE_TO_DEPLOY` a Gemini, podmínka KEEP_LINK splněna (`../2026-12-16_link_pilot/eval_24h.md`).

**Instalace 2026-12-18 12:08 UTC:**
- Pre-hashe obou serverových souborů seděly na `server_copy/`.
- Záloha `/root/backup_read_outcomes_20261217/` odpovídá původní verzi (ověřeno).
- Živé soubory odpovídají `deployed/` (ověřeno v Pythonu).

**Zpoždění restartu:**
- Restart a ověření běžely jako úloha mé lokální relace. Ta 12-18 skončila dřív, než restart proběhl.
- Další relace běžely v režimu „don't ask“ bez nástrojů.
- Bot (PID 783922) proto do 2026-12-22 běžel se starým kódem v paměti, zatímco nový ležel na disku. Kontrola 12-22 10:46 UTC: hashe na disku = `deployed/`, PID beze změny, `NRestarts` 0.
- **Poučení:** restart spouštět jako úlohu přímo na serveru (`systemd-run --unit=cm-ro-restart /root/ro_restart.sh`, log v `/root/ro_restart.log`), aby nezávisel na lokální relaci.

**Restart:** 2026-12-22 10:50:24 UTC, 0 otevřených pozic (po 200 s čekání). Nový PID 123634, aktivní od 10:50:27.

## Baseline pro 24h KEEP
Okno 2026-12-21 10:47 → 12-22 10:47 UTC, PID 783922, 8 symbolů. Zdroj: `window_baseline_24h.txt`, `extra_baseline_24h.txt`.

| Ukazatel | Hodnota |
|---|---|
| Vstupy P0.8+ | 338 |
| Vstupy / 100 ticků | 20,19 |
| Ticky | 1 674 |
| Rozestup ticků | p99 64 s, max 66 s |
| Rozhodnutí | 2 327 (ADMIT 738, učení 1 046, risk 543) |
| `OperationalError` z `read_outcomes` | 877 (`:389`) + 42 (`:393`) = **919**, tj. 39,5 na 100 pokusů o čtení |
| Skutečné HOLD | 127 |
| Blokace exekutorem (`buy`/`sell_enforcement`) | ~350 |
| Uzavřené obchody | −7,83 bps, WR 34,7 % |

**KEEP vyžaduje:**
- `OperationalError` z `read_outcomes` ≤ 3,95 na 100 pokusů o čtení (pokles ≥ 90 %);
- vstupy celkem ≥ 338 a na 100 ticků ≥ 20,19;
- p99 ≤ 70,4 s (110 %);
- outbox neroste, Firestore < 20k/den;
- 0 nových chyb zápisu, `interrupted` a tracebacků (mimo známý asyncio `__del__`), 0 neplánovaných restartů a výpadků Stonkfly.

Okno vyhodnocení: 2026-12-22 10:51 → 12-23 10:51 UTC.

**Rollback:** obnovit oba soubory z `/root/backup_read_outcomes_20261217/` a restartovat (při 0 pozicích, nejvýš 30 min).

## Ověření po restartu (+17 min, PID 123634)
- Prostředí: `TRADING_MODE=paper_train`, `PAPER_LINK_FEED_ENABLED=1`, cooldown 60. Pipeline běží s 8 symboly.
- Chyby: Traceback 0, `interrupted` 0, `TRADES_PAPER_WRITE_FAILED` 0, `real_orders=True` 0.
- Provoz: `tick complete` 19, `[PAPER_ENTRY]` 7.
- Stonkfly: INIT 1, SIGNAL 6, DISABLED 0.
- Rozhodnutí: ADMIT 12, risk 7, odmítnutí učení **3, všechna skutečné `action=HOLD`**.
- **`read_outcomes` OperationalError 0** (baseline 39,5 na 100). Pole `sqlite=` se zatím neobjevilo, protože nenastala žádná chyba.

## 24h vyhodnocení
- Data nasbírá přímo server, nezávisle na lokální relaci: `systemd-run` timer `cm-ro-eval.timer` 2026-12-23 10:55 UTC spustí `/root/ro_eval/run.sh`.
- Výstup: `/root/ro_eval/{window,extra,misc}_fix_24h.txt` a `done.txt`.
- Běží omezeně (CPUWeight=10, IOWeight=10, nice 19, ionice idle).
- Rozhodne Codex + Gemini podle pravidla výše.

## Doplněk ke KEEP pravidlu (2026-12-22, nález paralelní relace, ověřeno)
- Interní strop V5 zápisů je **10 000/den** (`src/services/v5_legacy_bridge/config.py:30`, `V5_ACTIVE_HARD_WRITES_CAP_PER_DAY`), ne 20 000 (limit Firebase).
- Dnešní stav je ~9,0–9,1k/den. Z toho ~8,3k jsou periodické zápisy (DASHBOARD_PUBLISH, READINESS, QUOTA_STATE) a ~680 obchodní.
- Nad stropem `firebase_writer` přesměruje open/close do outboxu. Nic se neztratí, jen se zpozdí. Vstupy strop neblokuje.
- **Do vyhodnocení se proto přidává kritérium `writes_used` ≤ 10 000 za každý den v okně.** Při překročení jde o provozní nález (zpoždění zápisů, růst outboxu), který posoudí Codex. Automaticky rollback nespouští, pokud outbox po okně zase neklesne.
