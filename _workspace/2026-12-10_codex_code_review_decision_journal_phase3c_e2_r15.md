VERDIKT: E2_RUN_APPROVED

Všechny tři vady z kola 14 jsou opravené. V posuzovaných rozsazích jsem nenašel novou vadu.

1. Záporná hodnota kteréhokoli z čítačů `max`, `oom` a `oom_kill` vyvolá `ValueError` před uložením vzorku. `check_memory` ji při vstupní kontrole převede na `NotRun` a během běhu na `Fail`. [pdj_e2.py, ř. 293](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:293) · [ř. 530](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:530)
2. `check_memory` uloží platné čítače do `mem_last` a vyhodnotí růst OOM před čtením `memory.stat`. Pokud toto čtení selže, přírůstek zůstane zachován pro report a `Fail` uvede oba důvody i při vstupní kontrole. [pdj_e2.py, ř. 531](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:531) · [ř. 537](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:537)
3. I při volání `check_memory(NotRun)` vyvolá růst `oom` či `oom_kill` nebo platný vzorek s `S > 448 MiB` výjimku `Fail`. Přesně 448 MiB splňuje limit. [pdj_e2.py, ř. 542](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:542) · [ř. 1053](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:1053)

Regresní testy pokrývají všechny tři opravy. Kód a testy jsem ověřil čtením. Výsledek `16 passed` pochází ze zadání, pytest jsem znovu nespouštěl. [test_pdj_e2_memory.py, ř. 95](C:/Projects/CryptoMaster_srv/tests/test_pdj_e2_memory.py:95)