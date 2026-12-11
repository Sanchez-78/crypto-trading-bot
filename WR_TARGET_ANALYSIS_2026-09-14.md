# WR >50 analýza (paper-only)

## Zjištění

Lokální databáze obsahuje 472 uzavřených obchodů. V posledních 100:

- `training_sampler`: 18/60 WIN = 30,0 %
- `rde_take`: 30/40 WIN = 75,0 %
- agregovaně: 48/100 = 48,0 %

Kanonické zdroje za celý lokální snapshot mají 229/412 WIN = 55,58 %,
ale jde o smíšené období a nikoli o live/post-fix kohort.

## Bezpečný závěr

Největší pozorovaný pokles WR přichází z `training_sampler` v recent-100.
Pouhé odstranění tohoto zdroje by zvýšilo vykazovaný WR, ale současně by změnilo
denominator a zastavilo sběr tréninkové evidence. Taková změna nesmí být
provedena jako dashboardový trik ani bez versionovaného experimentu.

## Doporučený experiment

1. PAPER-only shadow kohorta se stejnými signály a immutable attribution.
2. Randomizované/časově oddělené porovnání `training_sampler` vs. `rde_take`.
3. Předem stanovené minimum vzorku, confidence interval a max-loss cap.
4. Teprve po čistém kohortu rozhodnout, zda snížit admission rate
   `C_WEAK_EV_TRAIN`, upravit TP/SL nebo změnit segmentové cooldowny.
5. Dashboard musí zobrazovat all-source WR i source-scoped WR odděleně.

## Stav

Nebyla provedena změna admission prahů, denominatoru ani live konfigurace.
Nebyl proveden deploy, restart nebo REAL order. Cíl WR >50 proto zůstává
experimentální acceptance criterion, nikoli garantovaný stav.

Požadavek na jednoduchý bot je závazný: další práce nesmí přidávat větve.
Zdroje signálů budou pouze štítky v jednom canonical admission toku.
