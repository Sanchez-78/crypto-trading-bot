# Codex code review — decision journal phase 2a (round 1)

- Date: 2026-12-04 12:33
- Commit reviewed: e81b513
- Tokens: 49 696
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

**Blokující vady**

1. `build_artifact.py:312,348,355–369` — Po otevření pozice se zapnutým flagem a restartu s vypnutým flagem zůstane `research` v načtené pozici. Všechny tři gettery jej zpřístupní a běžný close i `TIMEOUT_NO_PRICE` jej přes `**pos` předají do `closed_trade` a `prepare`. Odstraňovat výzkumné klíče z provozních kopií podle jejich přítomnosti. Flagem řídit pouze sběr a odeslání.

2. `build_artifact.py:88,172–182` — Oba moduly bota importují žurnál mimo ochranný obal i při vypnutém flagu. `ImportError` tak vyřadí pipeline nebo executor. Při zapnutém flagu má stejný účinek `OSError` z `os.urandom(16)`. Inicializovat hooky v chráněném bloku až po kontrole flagu. Při selhání identity nebo importu ponechat bot provozuschopný.

3. `build_artifact.py:191,276–283` — Hlídač může během `fsync` přečíst zvýšené `_OPEN_SEQ`. Pokud uložení následně selže, executor čítač vrátí, ale vzorek `health` už může dokládat neexistující otevření. Pod zámkem přiřadit pozici kandidátní `_OPEN_SEQ + 1` a čítač čtený hlídačem zveřejnit až po úspěšném uložení.

4. `build_artifact.py:208–210,236–239` — Při selhání `os.replace` zůstane jako poslední vlastní inode evidován dočasný soubor. Příští uložení pak označí původní, nezměněný JSON za cizí zápis. Inode získat před výměnou a `_PDJ_LAST_STATE_INO` aktualizovat až po jejím úspěchu.

5. `build_artifact.py:112–120,142–146` — Značka dostane `signal_id`, ale `decision_namespace` chybí ve značce i ve výsledku pokusu. Dvě strategie se stejným `signal_id` tak nemají v žurnálu úplnou rozhodovací identitu podle A2. Uložit `decision_id` a přesný `decision_namespace` odvozený stejným pravidlem jako v executoru.

6. `build_artifact.py:261–263` — Executor přebírá `extra["research_ref"]` přímo do provozně ukládané pozice. Například `boundary_mono_ns=float("nan")` způsobí při `json.dump(..., allow_nan=False)` selhání uložení a zamítne jinak přípustné otevření. Zkopírovat jen čtyři očekávaná pole s ověřenými skalárními typy. Vadnou referenci uložit jako `None`.

7. `paper_decision_journal_v1.py:1663–1675,1699–1701` — Druhý SIGTERM během `shutdown` může znovu vstoupit do stejné obsluhy a spustit druhé čekání. Při instalaci mimo hlavní vlákno zase aktivace pouze zvýší čítač a sběr pokračuje bez obsluhy. Instalovat obsluhu v hlavním vlákně před příjmem ticků, při neúspěchu sběr zastavit a opakovaný signál obsloužit bez dalšího `shutdown`.

**NIT**

`tests/test_paper_decision_journal_hooks.py:43–58` — Test porovnává dekódované objekty po odebrání proměnlivých polí. Shodu serializovaných bajtů uvedenou v názvu neověřuje. Se zafixovanými hodinami lze porovnat přímo obě hodnoty z SQLite.

Testy `NOT_RUN` — scénáře zapisují soubory do `tmp_path`, zadání požaduje kontrolu bez zápisu.