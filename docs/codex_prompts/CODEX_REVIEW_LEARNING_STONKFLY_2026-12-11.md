# Codex: revize celého procesu učení + zapojení Stonkfly (2026-12-11)

Česky, max. ~900 slov. Nic neměň; smíš spouštět read-only Python. Šetříme kredity Claude: analýzu, návrh i rozhodnutí dělej ty, Claude jen provede.

## Nové zadání uživatele (závazné)
„Jelikož reálně neobchodujeme, ztráta je pouze imaginární, chci co nejvíce obchodovat, aby se mohl robot učit. Zkontroluj celý proces učení a zajisti zlepšování, hlavně jak zapojit a využít Stonkfly.“ → Tvůj krok 1 (`PAPER_DATA_COLLECTION_ONLY=1`) uživatel **zamítl**. Cíl: maximum PAPER obchodů s čistým učebním signálem (známé pravděpodobnosti, kontrolní rameno). REAL zůstává zablokovaný. `src/services/stonkfly/` je hashovaný – needitovat; Stonkfly nevypínat.

## Živý stav (server, syslog 2026-12-11 00:00–07:15 UTC, MainPID 1464589)
- Env: `PAPER_LEARNING_CONTROL_FRACTION=1.0`, `PAPER_ADAPTIVE_EXPLORATION_ENABLED=true`, `PAPER_PROBE_HOURLY_ENTRIES=30`, `PAPER_PROBE_DAILY_ENTRIES=480`, `PAPER_PROBE_SYMBOL_COOLDOWN_S=300`, `PAPER_PROBE_MIN_NET_BPS=-25`, `PAPER_MAX_POSITIONS=50`, `PAPER_MAX_POSITION_AGE_S=900`, `PAPER_STONKFLY_CONTEXT_ENABLED=true`, `STONKFLY_ENABLED=true`, `STONKFLY_MODE=shadow`, `STONKFLY_DIRECTION_MODE=observation_only`, `STONKFLY_PAIRED_ENABLED=true`, `STONKFLY_VARIANT=frozen`, `STONKFLY_SYMBOLS=BTCUSDT`, `STONKFLY_REWARD_MODE=disabled`.
- `tick complete` 531×, z toho `0 opened` 432×. Důvody blokace kandidátů: `probe_cooldown` 274, `probe_p_too_low` 130, `probe_score_too_low` 73. Skutečně ~300 obchodů/den (epocha), tedy pod denním rozpočtem 480.
- Stonkfly: `[STONKFLY_SIGNAL]` 154× (frozen i plastic paired), vždy `label=BUY stale=True`; `[STONKFLY_CONTEXT] rejected type=ValueError` 28× (zpráva výjimky se neloguje). V epoše (od 2026-11-23) jen 7 obchodů s kontextem Stonkfly (cohort `paper_source_learning_stonkfly_v1`), všechny CONTROL, −4,7 bps.
- Výsledky: `_workspace/2026-12-10_epoch_report/report.md` (n=5 359, −7,4 bps, gross +1,5; kontexty se liší χ² p=0,011, stálost ρ=0,32, odhad učení vs výsledek ρ=−0,01; walk-forward výběr kontextu nejlépe −3,4 bps). `_workspace/2026-12-10_win_size/codex_win_size.md` = NO_EXIT_FIX.

## Kód (čti cíleně)
`src/services/paper_source_learning.py` (decide ř. ~290–340, evaluate ~420–460, control_fraction ~90), `src/services/paper_neural_context.py` (celý ~300 ř.: kde vzniká ValueError, co je `stale`, podmínky použití kontextu), `src/services/paper_learning_budget.py` (rozpočty, cooldown, p/score prahy), `src/services/p0_8_plus_live_pipeline.py` / `p0_8_plus_shadow_evaluator.py` (kde se tvoří kandidáti a důvody `probe_*`), `src/services/stonkfly/config.py` + `runtime.py` jen čtení (co měří, proč stale, proč jen BUY, frozen vs plastic, reward disabled).

## Otázky
1. `DIAGNOZA_UCENI`: celý tok vstup → rozhodnutí → výsledek → učení; co dnes reálně učí (nic, protože CONTROL=1?), kde se ztrácí signál.
2. `STONKFLY`: příčina `ValueError` a `stale=True` (konkrétní řádky), proč jen BUY; co by Stonkfly reálně mohl přinést (kontext pro kohorty / směr / reward-learning plastic varianty), co je bezpečné zapnout bez editace `src/services/stonkfly/` (env), a jak měřit jeho přínos (spárovaný test frozen vs plastic vs bez kontextu).
3. `OBJEM`: jak bezpečně zvýšit počet PAPER obchodů (env hodnoty: cooldown, hodinový/denní rozpočet, prahy p/score, max pozic, další symboly) a co by to rozbilo (DB zápis, `interrupted`, Firebase kvóta, CPU 4 GB serveru).
4. `ZLEPSOVANI`: jak nastavit učení, aby se skutečně zlepšovalo a šlo to prokázat (např. CONTROL 0,2–0,5 + ADAPTIVE s předem daným kritérium, nebo jiný učící algoritmus — Thompson/bandit na kontextech včetně Stonkfly kontextu), s kritériem GO/STOP.
5. `PLAN`: číslovaný seznam pro Claude — nejdřív změny jen env (drop-in), pak případné změny kódu (soubor, funkce, co), každý krok s ověřením. Pozor: nasazování s restartem bota je teď v pořádku (E2 neběží).
