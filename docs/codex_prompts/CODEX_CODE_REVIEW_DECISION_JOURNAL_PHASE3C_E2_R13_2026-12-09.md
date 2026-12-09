# Code review fáze 3c: E2 izolace replay, kolo 13 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** E2 běh 3 (`_workspace/2026-12-09_pdj_e2_result.json`) prošel základnou (100 intervalů, p99 63,8 s, bez `interrupted`), peak, capture (40 min, max mezera 0,33 s) i code. Pak skončil `E2_FAIL replay_failed … ABORT isolation_rw_mounts: ['/proc', '/proc/sys/fs/binfmt_misc', '/proc/sys/fs/binfmt_misc']`. Úklid je ověřen.

**Příčina** (ověřeno na serveru v soukromém `/tmp`, v odděleném mount namespace):
- `unshare --mount-proc` připojil nový rw `/proc` přes hostitelský.
- Hostitelský `/proc` s podmounty `autofs systemd-1` a `binfmt_misc` zůstal v `mountinfo` skrytý a rw.
- `remount,bind,ro` na ně nepůsobí a `umount` přes cestu hlásí „not mounted“.

**Ke čtení:** `git diff scripts/research/pdj_e2.py` (řetězec `ISOLATE` a `cmd` v `s_replay`), pro kontext `isolation_ok()` v `scripts/research/pdj_e2_replay.py`.

**Oprava:**
- Z `cmd` odstraněno `--mount-proc`.
- Na začátek `ISOLATE` (běží pod `set -e`) přidáno: `umount -l /proc`, pak `mount -t proc -o ro,nosuid,nodev,noexec proc /proc`.
- Před `exec` přidáno `export TMPDIR="$D" SQLITE_TMPDIR="$D"`, protože `/tmp` je uvnitř jen pro čtení.

**Ověření na serveru** (stejný `ISOLATE` a stejné volby `unshare` jako v `s_replay`, skutečná funkce `pdj_e2_replay.isolation_ok()`):
- `isolation_ok PASS`;
- rw zůstal jen adresář běhu;
- `/opt` je prázdný;
- `/tmp` je uvnitř ro, `tempfile.gettempdir()` ukazuje na adresář běhu;
- SQLite zapisuje v adresáři běhu.

U hostitele se nic nezměnilo: `binfmt_misc` 2 mounty, `/proc` rw, dočasný adresář smazán.

**Úkol:** ověř opravu a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele (zejména: může `umount -l /proc` v privátním namespace ovlivnit hostitele?);
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí začít běh 4. Podmínky stejné jako u běhu 3: základna ≥100 intervalů, 0× `interrupted`.

**Formát** (nejvýš ~300 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek a oprava.
3. `NIT`: nejvýš 3.
