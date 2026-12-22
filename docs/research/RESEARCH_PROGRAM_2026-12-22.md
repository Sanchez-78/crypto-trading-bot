# Program: research → shadow implementace → validace (zadání uživatele 2026-12-22)

Zdroj: master prompt uživatele (research kontext ze 22. 11. 2026), vložený 2026-12-22.

## Pravidla programu (výtah; v konfliktu platí přísnější pravidlo)
- **Jediný bot:** jediný kanonický bot `/opt/cryptomaster` a `cryptomaster.service`. Žádný nový bot, služba, větev ani V5.
- **Jen PAPER:** REAL disabled, s fail-closed pojistkou na nejnižší exekuční vrstvě.
- **Kontinuita:** zachovat continuity, learning loop a otevřené pozice. Nic nemazat a neresetovat.
- **Firestore:** interní cap kódu je 20 000 reads a **10 000 writes/den** (`v5_legacy_bridge/config.py:29-30`). Raw ticky do Firestore nepatří.
- **Buckety:** zachovat izolaci bucketů a limit 300 s u `C_WEAK_EV_TRAIN`, pokud platí. Horizonty 15/60/240 min jen v izolovaném research shadow.
- **Nové modely a filtry:** `shadow_only=true`, `can_affect_admission=false`. Cost-edge 0,23 % je benchmark a nemění se bez OOS důkazu a souhlasu uživatele.
- **Žádné halucinace:** co není ověřené, nést značku `NEOVĚŘENO`. `GO_LIVE` nikdy.

## Fáze

| Fáze | Obsah |
|---|---|
| P0 | Audit reality, baseline, bezpečnost a observabilita (strukturované záznamy rozhodnutí, stale feedy) |
| P1 | Jednotný cost engine; shadow gate STATIC_BASELINE vs DYNAMIC_NET_EV; horizonty 5/15/60/240 jen v shadow |
| P2 | CUSUM události, triple barrier, meta-model (NO_TRADE → EV → logistická regrese → XGBoost), purged walk-forward |
| P3 | Ablace: TS momentum, mean reversion 1–4 h, order flow z aggTrade/bookTicker (ne L2 OFI) |
| P4 | Validace (purged WF, holdout, stress, block bootstrap) → `GO_SHADOW` / `NO_GO` / `INSUFFICIENT_EVIDENCE` |

## Hypotézy H1–H8
| Hypotéza | Obsah |
|---|---|
| H1 | Náklady a frekvence |
| H2 | Time-series momentum |
| H3 | Cost-aware ML gating |
| H4 | CUSUM + triple barrier + meta-labeling |
| H5 | Režimová adaptace |
| H6 | Order flow a mikrostruktura |
| H7 | Mean reversion |
| H8 | Funding/basis (jen backlog) |

Zdroje viz zadání. Citovat jen to, co skutečně dokládají; nedostupné zdroje označit `NEOVĚŘENO`.

## Co už existuje (k ověření v P0, nepřebírat naslepo)
- `docs/agents/SHARED_STATE.md`: E1/E2 NO_EDGE; Codex: „no edge“; offline momentum test čeká na data peer session; recorder order-booku a likvidací běží od 2026-11-30.
- `_workspace/*`: cost model PAPER, P0.8+ pipeline s kontrolou net edge v bps, `paper_source_learning` (adaptivní politika z lokální SQLite), Stonkfly shadow a spárovaný preregistrovaný test.
- Firestore: ~9 000 V5 zápisů denně, z toho ~8 300 periodických (dashboard / readiness / quota ≈ 2 770 každý) a ~680 obchodních (12-21).
