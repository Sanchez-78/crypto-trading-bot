# Codex code review — decision journal phase 3a-1 (round 5)

- Date: 2026-12-04
- Tokens: 16 726
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Poznámka |
|---|---|---|
| Zápis výsledku | OK | `finally` chrání serializaci, `fsync`, `link` i `replace`. Regrese vyvolá chybu v `json.dump` a ověří, že adresář zůstane prázdný. |
| Doklad včasného zveřejnění | VADA | Fit na Linuxu změří `published_wall` po `link` a `fsync` adresáře. Pád před prvním připsáním ale může zanechat parametry bez souboru logu. `read_publications` pak vyvolá `FileNotFoundError`, který `run_safely` nezachytí. CLI má vrátit `INSUFFICIENT_DATA` s důvodem `fit_publication_not_documented`. Test předává `[]` přímo a čtení souboru obchází. Opožděný záznam i cizí otisk pokrývá. |
| Staré verze parametrů | OK | `params_fingerprint` kontroluje všechny požadované klíče před jejich načtením. Regrese pro chybějící `completed_wall` očekává `params_incomplete`. |

**Nové blokující vady**

- `publication_ok` kontroluje jen horní mez času. Pro včas dokončený fit přijme i shodný otisk s `published_wall < completed_wall`. Doklad má splnit `completed_wall ≤ published_wall ≤ deadline`. Doplnit regresi pro zveřejnění před dokončením.
- `append_publication` při prvním zápisu vytvoří log a provede `fsync` souboru. Chybí následný `fsync` jeho rodičovského adresáře. Po výpadku systému tak může zmizet celý doklad i po návratu `FIT_DONE`.

Testy `NOT_RUN` podle zadání.