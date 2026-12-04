# Codex code review — decision journal phase 2a (round 2)

- Date: 2026-12-04
- Commit reviewed: c37db90
- Tokens: 43 209
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| bod | stav | poznámka |
|---|---|---|
| 1 | OK | Obě cesty uzavření odeberou `research` před `prepare`. Všechny tři gettery klíč skryjí. Mapový getter zachová původní objekt u pozic bez `research`. |
| 2 | VADA | Selhání importu nebo `os.urandom` už nevyřadí bota. Žurnál ale může pokračovat ve sběru s vypnutými hooky executoru. |
| 3 | OK | Pozice dostane kandidátní `open_seq` pod zámkem. Hlídač uvidí zvýšený čítač až po úspěšném uložení. |
| 4 | OK | `_PDJ_LAST_STATE_INO` se aktualizuje až po úspěšném `os.replace`. Selhání výměny zachová poslední vlastní inode. |
| 5 | OK | Značka i pokus přebírají všechna tři pole identity z téže funkce jako executor. Pipeline identitu získá před otevřením. |
| 6 | VADA | Kontrola typu `int` propustí i hodnotu, na které selže zápis provozního JSON. |
| 7 | OK | Při instalaci mimo hlavní vlákno se sběr zastaví před napojením ticků. Opakovaný SIGTERM během `shutdown` se vrátí a první obsluha předá signál původní obsluze. |

**Nové blokující vady**

- **Bod 2.** Při jednorázovém selhání `os.urandom(16)` zůstane `_PDJ_ON=False`. `activate_runtime()` přesto zaregistruje `_pdj_counters` a napojí tickový hook. Po úspěšném PAPER otevření tak hlídač dál dostává `paper_open_seq=0` a `proc_nonce=None`, zatímco událost otevření chybí. Před registrací čtečky ověřit připravenost executoru. Při selhání zastavit žurnál s důvodem a ponechat PAPER obchodování v provozu. [build_artifact.py:209](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:209) · [paper_decision_journal_v1.py:1705](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1705)
- **Bod 6.** Jinak platná reference s `boundary_mono_ns=10**5000` projde `_pdj_ref`. Při výchozím limitu převodu celých čísel `json.dump` vyvolá `ValueError`, executor nastaví stav `FAILED` a vrátí `paper_state_save_failed`. Načíst každé pole jednou, ověřit typ i rozsah odpovídající čítači či časové značce a při překročení uložit `ref=None`. [build_artifact.py:245](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/build_artifact.py:245) · [paper_trade_executor.py:808](C:/Projects/CryptoMaster_srv/_workspace/decision_journal_20261204/server_copy/paper_trade_executor.py:808)

**NIT**

Porovnání dekódovaných objektů po odebrání proměnlivých polí nedokládá shodu bajtů. Zůstává neblokující. Se zafixovanými hodinami lze porovnat přímo uložené hodnoty. [test_paper_decision_journal_hooks.py:43](C:/Projects/CryptoMaster_srv/tests/test_paper_decision_journal_hooks.py:43)

Testy `NOT_RUN` podle zadání.