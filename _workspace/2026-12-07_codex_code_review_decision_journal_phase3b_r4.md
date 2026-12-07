# Codex code review — decision journal phase 3b (round 4)

- Date: 2026-12-07
- Tokens: 26 213
- Verdict: CHANGES_REQUIRED / PROTOCOL_CHANGES

---

CHANGES_REQUIRED  
PROTOCOL_CHANGES

| Bod | Stav | Zjištění |
|---|---|---|
| 4. Kořeny skenu | VADA | `mount_of` dekóduje escapované cesty a `mount_point` odmítá `root != "/"`. Nejdelší prefix ale může patřit překrytému mountu. Pokud `/mnt/db` původně obsahoval celý připojený souborový systém a `/mnt` pak překryje bind podadresáře, může sken pro viditelný `/mnt/db` přijmout `root="/"` ze skrytého záznamu. Sourozenecký žurnál tak může uniknout. Záznam v `mountinfo` vybrat podle `mnt_id` otevřené cesty. |
| 5. `finalize` | OK | Při chybě zálohy před `os.link` uklidí `_backup_into` pouze soukromý adresář. Cizí `dst` i jeho SQLite sidecary zůstanou zachovány. |
| Převzetí | OK | Poslední `start` vyžaduje neprázdný řetězec `instance_nonce`. Test pokrývá chybějící nonce v obou záznamech. |
| Protokol | VADA | `test_dbwatch_real_mainpid_change` očekává správnou dvojici nálezů, ale nastavuje `takeover` o sekundu zpětně. Pokud od `start` uplynula méně než sekunda, `dbwatch_verdict` skončí na `dbwatch_no_start_before_takeover` ještě před kontrolou `ambiguous_writer`. Zaznamenat skutečný čas převzetí po vytvoření watcheru a před uvolněním zapisovatele. |
| NIT | OK | První `one_pass()` vytvoří starý `drained`. Test ověřuje `no_fresh_drained` a po dalším průchodu `ready`. |

**Nové blokující vady:** výběr skrytého mountu v bodu 4 a čas převzetí v testu protokolu.

Testy v tomto review `NOT_RUN`. Zadání uvádí 35 úspěšných testů exportu. Serverový self-test dosud neproběhl.