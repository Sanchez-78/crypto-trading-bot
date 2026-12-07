# Codex code review — decision journal phase 3b (round 1)

- Date: 2026-12-07
- Tokens: 39 875
- Verdict: CHANGES_REQUIRED / PROTOCOL_CHANGES

---

CHANGES_REQUIRED  
PROTOCOL_CHANGES

**Blokující vady**

- `pdj_dbwatch.py:107–117`, `pdj_export.py:141–145` — Po selhání `fanotify_mark` může dohled dál vydávat `drained`. Pokud `gap` vznikl před převzetím, exportér ho přeskočí a cizí zápis na nehlídané DB projde. Navíc mezi `stat(p)` a `mark(p)` může cesta označovat jiný inode. Obě DB otevřít, ověřit přes `fstat`, označit přes držené fd a teprve po úspěchu zveřejnit `start`. Při chybě ukončit dohled.
- `pdj_dbwatch.py:132–152`, `pdj_linux_copy.py:140–149` — Náhradní DB může být na provozní cestě po celou kopii a původní DB zpět před další desetisekundovou kontrolou. Kopírka ověří náhradní inode sama proti sobě, fanotify sleduje původní. Při každém pokusu porovnat držený inode s identitou označenou při převzetí. Obdobně může po restartu číselný PID z cache patřit cizímu procesu. Ověřovat identitu běhu služby včetně `ExecMainStartTimestampMonotonic` a odmítnout nejednoznačné události i `MainPID=0`.
- `pdj_dbwatch.py:49` — Krátký `os.write` může skončit přesně za úplným řádkem. Následující `finding` pak chybí, ale řádek `drained` je platný. Dopsat celý buffer ve smyčce a povolit `drained` až po úspěšném `fsync`.
- `pdj_dbwatch.py:175–191`, `pdj_linux_copy.py:98–102` — Chyba průchodu adresářem či čtení hlavičky může dát čistý sken navzdory horkému žurnálu. Stejně může chyba `stat` skrýt živého držitele DB. Ověřit pokrytí všech požadovaných mountů, propagovat chyby `os.walk` i čtení a u `/proc` tolerovat pouze zánik procesu či fd.
- `pdj_linux_copy.py:163–165`, `pdj_dbwatch.py:47` — `O_NOFOLLOW` připouští pevný odkaz. Nahrazený cíl kopie se otevře s `O_TRUNC` ještě před kontrolou a poškodí soubor mimo archiv. Stejná záměna cíle logu umožní připsat data jinam. Držet fd výhradně vytvořeného cíle, otevřít log vůči ověřenému adresáři a před zápisem ověřit typ, identitu a `st_nlink == 1`.
- `cryptomaster-research-export@.service:13`, `pdj_linux_copy.py:29–32`, `pdj_linux_selftest.py:17–21` — Produkční `python3 -I` vynechá adresář skriptu z importní cesty. Self-test ho ručně přidává, takže může projít i při nefunkčním `ExecStart`. Zajistit import z ověřeného adresáře a přidat smoke test skutečného vstupu s `-I` a `--help`.
- `pdj_linux_run.sh:10,22–26`, `pdj_linux_selftest.py:27–34` — Dvě selhání `systemctl show` překryje úspěch `tr` a dva prázdné snímky vyjdou shodně. Zachytit návratový kód přímo a vyžadovat `active`, kladný PID i čas startu. Počet procesů pod 50 nedokazuje izolaci. Porovnat inode PID a mount namespace s hostitelem a ověřit, že `/proc/1` patří novému PID namespace.
- `pdj_linux_selftest.py:105–118,183–197,248–266,349–356` — Commit probíhá ve stejném procesu, test změny `MainPID` hodnotu nikdy nezmění a `all()` připustí i prázdnou sadu. Vyžadovat přesný seznam případů. Doplnit druhý proces, oba okamžiky záměny adresáře, přelití s rollbackem i obnovu horkého žurnálu, pád zapisovatele pod aliasem, skutečnou změnu `MainPID`, přetečení fanotify a opožděné vyprázdnění fronty s kontrolou verdiktu exportéru.

**Rozhodnutí 1–3**

1. **Ano.** Startovní `nlink_changed` může dokumentovat vadný výchozí stav. Musí zároveň zabránit potvrzení převzetí. Samotný nález před `takeover_mono` tuto podmínku nevynutí.
2. **Odebrat zapisovatelné výjimky pro `-shm` i `-wal`** (`cryptomaster-research-export@.service:25–26`). Souborový bind může po obnově sidecaru držet starý inode. Použít SQLite backup s `mode=ro` nad adresářem připojeným pouze pro čtení a cílem v archivu. Při chybějících sidecarech nebo potřebě obnovy export odmítnout. Ověřit se souběžným WAL writerem.
3. **Ano.** Pátý soubor spouští `finalize` po `period_end` nad existujícím finálním archivem. Samostatný timer odpovídá tomuto druhému termínu.

**NIT** — Bez dalších připomínek. Serverový běh a testy `NOT_RUN` podle zadání.