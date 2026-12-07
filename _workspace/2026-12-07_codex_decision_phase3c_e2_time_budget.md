E2_TIME_BUDGET_DECIDED

**Volba (a).** Limit 7 200 s začíná vstupem do `replay` po dokončení 40minutového `capture`. Čas se měří monotónně a běží bez přerušení až do dokončení `stress`. Překročení limitu ukončí běh jako `E2_FAIL load_over_2h`. Všechna ostatní stop pravidla platí po celou dobu E2, včetně `peak` a `capture`.

**Rizika**

1. Odhad 88 minut pro `replay` a `stress` ponechává 32 minut rezervy. Pomalejší exporty ji mohou vyčerpat.
2. `capture` zapisuje na disk ještě před spuštěním časomíry. Pokles volného místa pod rezervu 10,25 GiB musí zastavit běh už během sběru.