# Codex code review — decision journal phase 3a-1 (round 6)

- Date: 2026-12-04
- Tokens: 15 125
- Verdict: APPROVE_PHASE3A1

---

APPROVE_PHASE3A1

- **Chybějící log — OK.** `read_publications` při chybějícím souboru vyvolá `Insufficient("fit_publication_not_documented")`. CLI čte log uvnitř `run_safely`, který výjimku převede na `INSUFFICIENT_DATA` se stejným důvodem. Regresní test přímo ověřuje výjimku i důvod.
- **Časový rozsah zveřejnění — OK.** `evaluate` nejprve ověří včasné dokončení fitu. `publication_ok` poté vyžaduje shodný otisk a `completed_wall ≤ published_wall ≤ deadline`. Regresní test ověřuje odmítnutí záznamu jednu sekundu před dokončením.
- **`fsync` adresáře — OK.** Po `fsync` souboru a jeho uzavření `append_publication` synchronizuje rodičovský adresář logu. Na Linuxu jej otevře s `O_DIRECTORY`, na Windows synchronizaci adresáře přeskočí.

**Nové blokující vady:** žádné zjištěné v posuzovaných změnách.

Testy `NOT_RUN` podle zadání.