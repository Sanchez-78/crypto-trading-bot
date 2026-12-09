READ_OUTCOMES_DECIDED

1. Skryté výskyty `interrupted` jsou věrohodné. Na kopii DB při zátěži selhaly 2 ze 3 pokusů, ale z 357 produkčních `P0_REJECT_PAPER_LEARNING` nelze určit jejich počet. Samostatnou změnu logování nedoporučuji, protože `p0_reason` rozliší `OperationalError` od běžného zamítnutí, ale neurčí příčinu výjimky.

2. Doporučuji zvýšit interval kontroly na `100_000` kroků a limit na `1.0` s. S řidší kontrolou prošly všechny tři pokusy, ale i bez kontrol trval dotaz při zátěži až `0.45` s, těsně pod současným limitem `0.5` s. Index nepřidávat.

3. E2 běh 3 ponechat na schváleném artefaktu za dosavadních vstupních podmínek. Opravu zahrnout až do nasazení decision journalu, před ním přestavět a ověřit upravený artefakt i manifest. Výsledek E2 běhu 3 platí pro testovanou verzi.

**Konkrétní změny**

- `src/services/paper_source_learning.py` — v `read_outcomes()` nastavit `deadline = time.monotonic() + 1.0` a druhý argument `connection.set_progress_handler()` na `100_000`.