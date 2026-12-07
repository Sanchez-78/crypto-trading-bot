# Codex code review — decision journal phase 3c E4 (round 4)

- Date: 2026-12-07
- Tokens: 54 134
- Verdict: E4_REJECTED / RULE_B_APPROVED

---

E4_REJECTED  
RULE_B_APPROVED

**Blokující vady E4.4b**

- `scripts/research/pdj_e4.py:736` — jediný `FAN_MODIFY` může potvrdit dvě pozorovaná smazání žurnálu téže DB. `fan.drain()` může spojit několik čtení a podmínka `bool(main_db_writes[jkey])` zůstává pravdivá pro celou dávku. Self-test dokládá masky `0x302` a `0x2` při jednom commitu. Souhrn `_r7` neukazuje, zda byl některý zápis započten dvakrát. Každý pozorovaný zápis použít nejvýše jednou. Dávku, ve které nelze zápis jednoznačně přiřadit, označit `NOT_VERIFIED`. Přidat regresi se dvěma smazáními a jediným zápisem.
- `scripts/research/pdj_e4.py:761` — kontrola přeskočí žurnál přítomný na disku, když `open == false`. Právě tuto hodnotu vykazuje `_r7` pro obě DB, takže jejich koncový stav na disku z výsledku nelze ověřit. Zkontrolovat existenci obou žurnálů bez ohledu na `open`. Přítomný žurnál vyhodnotit jako `FAIL`, nedokončený sled událostí bez žurnálu jako `NOT_VERIFIED`.

Po opravě zopakovat celé okno E4. E2 má do přijetí výsledku stav `NOT_RUN`.

**Pravidlo (b)** přijímám. Cizí `FAN_MODIFY` blokuje export i při sloučené masce `0xa`. Samotné `0x8` dohled eviduje jako `foreign_rw_close` a připouští převzetí i export. Serverový self-test prošel 26/26, včetně čtení přes spojení otevřené pro zápis a následného cizího commitu. Identita služby před testem a po něm souhlasí.

**NIT** — žádné.