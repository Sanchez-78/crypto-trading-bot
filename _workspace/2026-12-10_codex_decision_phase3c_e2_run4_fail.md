VERDIKT_BEH4: ANO

Přijímám `E2_FAIL`. Běh 4 zastavilo platné pravidlo `memory_limit_event:max` během kroku `capture`. `memory.peak` dosáhl přesně 512 MiB, `max` vzrostl na 1, `oom` i `oom_kill` zůstaly na 0. Úklid proběhl a bot zůstal aktivní se stejným PID. Výsledek nedokládá chybu bota ani žurnálu. Růst souborové cache je věrohodné vysvětlení. Velikost `capture.jsonl` i složení paměti v okamžiku zastavení zůstávají neověřené.

ROZHODNUTÍ: A

1. Pro celou testovací cgroup platí pevný `memory.max=536870912`. Před zátěží ověřit limit, uložit výchozí `max`, `oom`, `oom_kill` z `memory.events` a ověřit čitelnost všech pěti níže uvedených klíčů `memory.stat`. Nesplněná vstupní podmínka znamená `NOT_RUN`.
2. Při každém `tick()` včetně kontrol před krokem a po něm číst oba soubory. Jakýkoli přírůstek `oom` nebo `oom_kill` proti výchozí hodnotě znamená okamžitý `E2_FAIL`. Přírůstek `max` pouze zaznamenat.
3. Z jednoho čtení `memory.stat` vypočítat v bajtech `S = anon + kernel + shmem + file_dirty + file_writeback`. První vzorek s `S > 469762048` (448 MiB) znamená okamžitý `E2_FAIL`. Přesně 448 MiB je přípustných. Při sledování znamená nečitelnost souboru, chybějící povinný klíč nebo neplatná hodnota okamžitý `E2_FAIL` s uvedením příčiny. Povinné hodnoty jsou nezáporná celá čísla.
4. Do reportu uložit limit a práh, výchozí a poslední platné čítače i jejich rozdíly, `memory.peak`, nejvyšší pozorované `S` s jeho pěti složkami a krokem měření. Při zastavení zachytit důvod a dostupné hodnoty před úklidem. Ostatní stop pravidla platí i při capture a replay.

BEH5: POVOLEN_PO_REVIEW

Jeden nový běh stejným postupem po výslovném `E2_RUN_APPROVED` v kole 14. Review má ověřit samostatný růst `max`, růst každého OOM čítače, přesnou hranici 448 MiB i překročení o jediný bajt a selhání při vadných vstupních údajích. Běh 5 začíná novou základnou a novým záznamem.

**Rizika.** Součet `S` je konzervativní ukazatel tlaku. Část paměti jádra lze uvolnit a špinavé stránky lze zapsat. Vzorkování může minout krátkou špičku. Pevný limit proto zůstává rozhodující ochranou i při zápisech SQLite během replay.