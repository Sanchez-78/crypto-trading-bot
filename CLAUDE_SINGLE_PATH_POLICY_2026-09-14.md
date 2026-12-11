# Single-path bot policy

Požadavek: bot nesmí získávat další strategické nebo obchodní větve.

## Kanonický tok

`signal -> canonical admission -> open_paper_position -> one close writer -> metrics`

Všechny zdroje signálů (`rde_take`, `training_sampler`, exploration a legacy
callery) mají být pouze metadata stejného toku. Nesmí existovat samostatné
rozhodování, které by obcházelo canonical admission nebo měnilo denominator.

## Pravidla

- jeden admission kontrakt s výsledkem `OPENED | BLOCKED`;
- jeden persistence acknowledgement pro open i close;
- jeden exit taxonomy a jeden metrics loader;
- source/regime/strategy jsou štítky, ne nové obchodní větve;
- žádné nové bypassy, allowlisty ani speciální fallback větve;
- změny se nejdříve ověří paper-only testem a shadow kohortou.

## Aktuální stav

Repo stále obsahuje několik historických call-siteů `open_paper_position()`.
V tomto kroku nebyla provedena riskantní refaktorizace; release gate zůstává
zavřený. Další implementace musí nejprve vytvořit production-linked RED test,
poté přesunout call-sitey pod jediný canonical wrapper a odstranit duplicity.
