# Audit `shadow_excursion.sqlite` + modely vstupu a výstupu (2026-11-30, jen čtení, rev. 2)

Navazuje na plán `_workspace/2026-11-30_wr_pl_plan.md`, kroky 2–4. Cíl operátora: aspoň kladné P/L.

Rev. 2 zapracovává audit Codexu `_workspace/2026-11-30_codex_audit_exit_preentry_counterfactuals.md`
(CHANGES_REQUIRED, viz §5).

Vše jen čtením (`mode=ro` + `query_only`), skripty streamované na server.

**Měřicí okno ani epocha se nečetly**, kromě počtu řádků a pokrytí polí. Výsledky obchodů jsou jen z obchodů
**před epochou**:
- `entry_ts` i `exit_ts` < 1795441124.188168;
- tři zdroje `*_paper_probe_v2` s predikcí, n = 4 201, 23. 10. – 23. 11.;
- FIT = prvních 60 % (2 520), mezera 1 h, VALIDATE = 1 671 (16.–23. 11.).

## 1. `shadow_excursion.sqlite` nelze spárovat s PAPER obchody epochy

Skript `scripts/research/shadow_excursion_coverage_audit.py`, výstup `_workspace/2026-11-30_shadow_excursion_coverage_audit.json`.

- Spárováno **0 z 2 095** obchodů epochy (symbol + směr, ±5 s). V epoše není žádné pozorování se směrem BUY/SELL.
- Obsah databáze (12,2 GB; maximální `rowid` cest 73,6 mil., počet řádků se neměřil):
  - `dev_fade_shadow`: 208 613 pozorování z 18.–23. 7. 2026, horizont 300 s. Starý režim
    `PAPER_DATA_COLLECTION_ONLY`, ve kterém se pozice neotevírají.
  - Stonkfly: 22 470 pozorování, všechna `OBSERVE` (bez směru), horizont 600 s. `stonkfly_frozen_v1` od 2. 10.,
    párové série od 13. 10. do 30. 11.
- Příčina: `_on_signal_created` zapisuje cesty jen při `PAPER_DATA_COLLECTION_ONLY`, a tehdy se neobchoduje
  (`src/services/paper_trade_executor.py:4808`).
- **Brzký exit v +60 s a pohyb po původním stopu jsou na současných datech `NOT_VERIFIED`** (Codex souhlasí).
  Potřebují nový zápis cesty pro skutečné PAPER pozice, tedy změnu kódu až po okně a po review.

## 2. Filtr před vstupem z ukládaných příznaků: bez kandidáta

Skript `scripts/research/preentry_filter_train.py` (rev. 2), výstup `_workspace/2026-11-30_preentry_filter_train.json`.

**Příznaky:**
- `learning_source`, symbol, směr, režim, hodina UTC;
- `predicted_gross_move_bps` a rezerva predikce (hrubá − čistá);
- z tagů politiky (obě verze prefixu, v1 4 158 a stonkfly_v1 43 obchodů): `policy_action`, `policy_mean_net_bps`,
  `policy_n`, `policy_context_n`, `policy_probability`.

Spread, volatilita ani krátkodobý pohyb se k obchodu neukládají.

**Postup:** metrika je průměr ponechaných obchodů minus výchozí průměr. Jedno pravidlo z 38 se **vybralo jen na FIT**
a jednou vyhodnotilo na VALIDATE.

- **Vybráno: „jen SELL“** (vyřadit BUY).
  - FIT +0,86 bps.
  - VALIDATE +0,74 bps, 95% interval přes 8 UTC dnů **[−0,40; +1,69]**.
  - Ponechaný průměr −7,28 bps, interval [−9,63; −5,43].
  - **Zlepšení není doložené a ponechaná politika je dál ztrátová.**
- Popisně (ne k rozhodnutí):
  - Žádné z 38 pravidel nemá ponechaný průměr na VALIDATE nad −7,27 bps.
  - „Bez BNB“ +0,34; po výběru z rodiny pravidel to není doložené.
  - Vyřazení `trend_cost_aware_paper_probe_v2`: FIT +0,67, VALIDATE **−1,23** bps na ponechaný obchod.
    Bez doplnění uvolněných míst by odečtení jeho ztráty zlepšilo součet o ≈ 5,8 bps na původní obchod, ale skutečná
    místa se doplňují (Codex). Rozhodnutí o segmentu potřebuje párové srovnání politik na novém období.
- `policy_action` ve VALIDATE je ze **100 % CONTROL** (1 671/1 671, průměr −8,01). Ve FIT je ADAPTIVE −7,71 proti
  CONTROL −9,48 při n = 358.

## 3. Výstupy: modely s plněním na hladině

Skripty `scripts/research/lower_tp_counterfactual_train.py` a `scripts/research/tighter_stop_bounds_train.py`
(rev. 2), výstupy `_workspace/2026-11-30_lower_tp_counterfactual_train.json` a
`_workspace/2026-11-30_tighter_stop_bounds_train.json`.

**Přidaná těsnější bariéra.** MFE a MAE jsou extrémy cen, které bot viděl během skutečného držení. Pokud MFE ≥ L,
přidaný TP na L by ho zachytil. Pokud |MAE| ≥ S, zachytil by ho přidaný stop na S.

**Omezení podle auditu Codexu:**
- Není to přesný replay. První vzorek za hladinou může skočit dál.
- U trendové větve může dřív rozhodnout hard stop nebo trailing (`dynamic_trend_exit_v1.py:198, 246`).
- Přepsané obchody počítají náklad 9,0 bps. Ověřený rozsah zaznamenaných nákladů je 8,995–9,005.
- WR nepřepsaných obchodů je z uloženého `outcome`.

| Varianta (FIT / VALIDATE průměr čistých bps) | FIT | VALIDATE | WR VALIDATE |
|---|---|---|---|
| Skutečnost | −9,31 | −8,01 | 28,9 % |
| Nižší TP L = 6…30 | −10,6 až −11,4 | −9,8 až −11,8 | ≤ 46,5 % |
| Užší stop S = 12, plnění na hladině | −7,67 | −6,26 | 23,5 % |
| Užší stop S = 12, skluz 4 bps | −9,74 | −8,40 | 23,5 % |
| TP L + stop S, „TP vždy dřív“, výběr na FIT (S = 6, L = 18) | −5,17 | **−4,33** | 41,2 % |

**Závěr:**
- Nižší TP je ve všech scénářích horší.
- Užší stop pomáhá jen při ideálním plnění a se skluzem 4 bps efekt mizí.
- Kombinovaný model je optimistický: pořadí „TP dřív“, plnění přesně na hladině, žádné priority trendu, stejné
  vstupy. **Ani on nepokryje náklad.** Nejde ale o obecnou horní mez (Codex).
- **Plošné ladění TP/SL nemá oporu.** Parametry se nemění (Codex: neschválil by).

## 4. Co z toho plyne

1. Laděním současné cesty, tedy vstupním filtrem z dnes ukládaných příznaků ani TP/SL, se podle těchto dat kladné
   P/L nedosáhne. Vstupy samotné nemají dost hrubého pohybu na náklad 9 bps.
2. Další kroky (pořadí podle Codexu):
   1. **Po okně a po review:** pasivně zaznamenávat stav při rozhodnutí u všech způsobilých kandidátů, včetně
      odmítnutých kvótou. Ukládat:
      - `decision_id` / `trade_id`, čas rozhodnutí a kotace;
      - bid/ask/spread, výnos a volatilitu za 60 s;
      - důvod přijetí nebo odmítnutí a počáteční geometrii.
      Před 2. 12. předregistrovat štítek (60 s: MFE < +5 a −10 bps), příznaky a vynechání nejrizikovější pětiny podle
      prahu z FIT. Vyhodnotit na novém 28denním bloku párově proti základu.
   2. **Jedna předregistrovaná hypotéza nad knihou sběrače**, například znaménko směru × imbalance posledního
      hotového snímku. Kontrola duplicit, mezer a místní dostupnosti. Výsledky nejdřív ~7. 1. 2027.
   3. **1s cesta skutečných PAPER pozic** přes `trade_id` do ≥ 900 s, s prvním překročením hladin, kotací, mezerami a
      změnami stopu. Nejdřív přehrát základ, potom jediná varianta exitu v +60 s.
3. Maker exekuce zůstává odložená, dokud nebude model fronty, plnění a nepříznivého výběru.

## 5. Co opravila rev. 2 (audit Codexu)

- Parser tagů přijímá i `paper_source_learning_stonkfly_v1:` (dřív zahodil 43 platných tagů). Přidané příznaky:
  `policy_n`, `policy_context_n`, `policy_probability` a rezerva predikce.
- WR na hranici +5 bps: přepsané obchody s modelovým nákladem 9,0, nepřepsané podle uloženého `outcome`. Dřív
  zaokrouhlení rekonstruovaného nákladu počítalo L = 14 jako výhru.
- Filtr: výběr jednoho pravidla jen na FIT, VALIDATE jednou. FIT obchody musí skončit před začátkem VALIDATE,
  celý vzorek před epochou (`exit_ts`).
- Kombinace TP+SL: mřížka jen s bariérami těsnějšími než původní (S ≤ 25, L ≤ 30). Bod se vybírá na FIT.
  Výsledek je popsaný jako optimistický model, ne obecná horní mez.
- Opraveny faktické údaje: CONTROL 99,8–100 % (dřív „98 %“), Stonkfly od 2. 10., `rowid` není počet řádků.
