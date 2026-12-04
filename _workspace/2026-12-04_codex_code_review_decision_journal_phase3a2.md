# Codex code review — decision journal phase 3a-2 (round 1)

- Date: 2026-12-04
- Tokens: 44 041
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

**Blokující vady**

1. `scripts/research/pdj_export.py:114–121` — Cizí zápis před R1 může dohled zpracovat až během průchodu po R2. Nález je v logu před `drained`, ale má `mono > drain_start_mono`, takže jej export přeskočí. Vyhodnotit všechny nálezy od převzetí až po pozici přijatého `drained` v logu. Vadný čas nebo neznámý druh nálezu musí dát `INSUFFICIENT_DATA`.

2. `scripts/research/pdj_export.py:115–125,302–307` — Pravidelné `drained` zakryjí desetiminutový výpadek heartbeatů. Navíc pozdní `drained` projde před kontrolou lhůty, i když `drain_end_mono` chybí nebo je v budoucnosti. Mezery měřit mezi skutečnými heartbeaty. Vyžadovat `t_last_read < drain_start ≤ drain_end ≤ nyní` a doložení záznamu do pěti minut od posledního čtení.

3. `scripts/research/pdj_export.py:294–297` — R1 skončí sekundu před koncem TRAIN okna, ale záloha žurnálu se pořídí až po něm. Export ji přesto přijme pro fit. Zaznamenat začátek i konec zálohy a oba ověřit proti TRAIN oknu.

4. `scripts/research/pdj_export.py:250–274` — Výpočet místa vynechává výzkumný žurnál a druhou kopii JSON a close DB při R2. Při velkém žurnálu tedy export projde i pod požadovanou rezervou. Počítat všechny pořizované kopie, ověřit místo před prvním zápisem a znovu před odloženou zálohou.

5. `scripts/research/pdj_export.py:147–152,250–262,322–326` — Předem připravený odkaz `meta.json.tmp` umožní přepsat soubor mimo archiv. Visící odkaz `decision_journal.sqlite` projde kontrolou `exists` a záloha může vytvořit DB jinde. Použít soukromý archiv pod ověřeným kořenem a výhradně vytvářené soubory bez následování odkazů. Stejně chránit vstup SQLite v `scripts/research/pdj_labels.py:35–38`, kde `resolve()` přijme i odkaz na živou DB.

6. `scripts/research/pdj_export.py:314–335` — Starší předané `T0` dovolí předčasnou finalizaci. Změnu R1 mezi exportem a finalizací navíc nový manifest posvětí. Před zálohou ověřit původní manifest, druh exportu a shodu `T0`. Lhůtu odvodit z ověřených metadat a `end_kind` ověřit pro příslušný běh v pořizované kopii.

7. `scripts/research/pdj_labels.py:106–116,123–130,158–162` — Chybějí části 0 a 1, ale poznámka writeru dokládá jen část 0. Štítek přesto zůstane známý. Párovat poznámky s jednotlivými chybějícími částmi a ověřit všechny dochované části včetně dekomprese a hashe. Nedoložená absence nebo poškození musí dát `unknown`.

8. `scripts/research/pdj_labels.py:163–169` — Při `raw_truncated` ponechá `got is None` známý štítek i tehdy, když dochovaný tick prokazuje cizí zdroj nebo dotyk v pásmu kotvy. Vyhodnotit průkazné rozpory i v neúplných datech. U úplných dat vyžadovat shodu digestu také tehdy, když uložený digest chybí.

9. `scripts/research/pdj_labels.py:153–156` — Kotva široká 100 ms projde kontrolou dvou celých čísel a při plochých cenách může potvrdit `0`. Ověřit `0 ≤ m1 − m0 ≤ 50 ms`, potvrzení kotvy a konečnou kladnou vstupní cenu. Při porušení vrátit `unknown`.

**NIT**

`tests/test_pdj_export.py:68–75` — Výchozí testovací log obsahuje heartbeaty přibližně hodinu do budoucnosti. Generovat jen záznamy dostupné podle simulovaných hodin a opožděné vyprázdnění fronty pokrýt samostatným případem.