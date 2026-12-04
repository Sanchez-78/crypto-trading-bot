# Codex code review — decision journal phase 2b (round 1)

- Date: 2026-12-04
- Commit reviewed: 35e3d37
- Tokens: 44 818
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

**Blokující vady**

1. [build_artifact.py:664](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:664) — Když `time.monotonic_ns()` při sběru auditu vyhodí výjimku, přeskočí se přiřazení nového `sl`. Vnější `except` vrátí `None` a pozice zůstane se starým stopem. Chránit pouze sběr auditní trojice, původní přiřazení provést i při jeho selhání a chybu hooku ohlásit po uvolnění zámku.

2. [build_artifact.py:405](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:405) a [ř. 414](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:414) — Audit čte `decision.action` a vyhodnocuje argumenty `_pdj_note` mimo ochranný obal, i při vypnutém flagu. Pokud například selže druhé čtení `signal.signal_id` po úspěšném `decide`, `evaluate` místo původního návratu vyhodí výjimku do routeru. Číst auditní pole jen při aktivním sběru, uvnitř ochranného obalu. Zachovat původní `return decision`.

3. [build_artifact.py:300](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:300) — Po úspěšném otevření se argumenty auditu sestavují v obchodním `try`. Výjimka například při auditním `result.get("trade_id")` přesměruje již otevřenou pozici do větve `open/error` a přeskočí `opened.append(result)`. Přesunout sestavení payloadu do chráněného hooku. Zachovat základní záznam 2a s identitou a kotvou i při selhání doplnění `eval_pre`, `learning` nebo `entry_quote`.

4. [paper_decision_journal_v1.py:889](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:889) — Volitelná `boundary_late` čeká na sdílený zámek ještě před kontrolou poloviční kapacity. Pokud zámek zůstane obsazen po celý timeout, odmítnutý pokus vyvolá `_fault("lock_timeout")` a zastaví i sběr pro B. Pro volitelnou značku použít neblokující získání zámku a při neúspěchu započítat přeskočení.

**NIT**

- [build_artifact.py:213](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:213) — `_pdj_r0 = r` ukládá odkaz. Při revalidaci vracející stejný objekt je `eval_post=None` a při změně na místě by `eval_pre` obsahoval nové hodnoty. Kopírovat skaláry před revalidací a po jejím úspěchu nezávisle na identitě objektu.
- [p0_8_plus_live_pipeline.py:330](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/server_copy/p0_8_plus_live_pipeline.py:330) — Výjimka z `get_last_quote` zanechá kandidáta bez konečného záznamu. Zapsat `quote/error` a původní výjimku znovu vyvolat, aby se zachovalo chování pipeline.

Testy `NOT_RUN` podle zadání.