FIX_APPROVED

1. **Příčina.** Měření na kopii DB podporuje vysvětlení, že časté návraty ze SQLite do Pythonu při soupeření vláken o GIL vyčerpají časový limit. Dokončený dotaz v klidu zavolal callback 224×. Pod zátěží skončily tři pokusy po 90–177 kontrolách na limitu 1 s, zatímco bez callbacku dotaz doběhl za 0,37 s. Čekání na GIL při každém jednotlivém volání se přímo neměřilo.

2. **Oprava.** Při `100_000` krocích proběhly dvě kontroly a dotaz pod zátěží doběhl za 0,27–0,35 s. Pomalý dotaz SQLite přerušilo za 1,03 s. Limit 1 s tedy funguje jako průběžná kontrola. Mezi kontrolami může dotaz limit překročit, případně i doběhnout. Pomalé I/O nebo nákladné zpracování JSON tak může prodloužit tick i držení čtecí transakce. Naměřených přibližně 40 ms na blok není horní mez. SQL, strop 1000 záznamů i pravidla rozpočtu zůstávají stejná. Testy jsem posoudil čtením, jejich běh uvádí forenzní zpráva.

3. **`read_outcomes`.** Odložit ke společnému posouzení s nasazením artefaktu decision journalu. Tato cesta nevysvětluje chybu při otevření pozice. Pro vlastní dotaz a limit 0,5 s nejprve změřit četnost callbacků a dobu přerušení. Pokud měření odůvodní změnu, zahrnout ji do review artefaktu a přepočítat manifest.

4. **Nasazení.** Až po potvrzeném ukončení E2 běhu 2 a uložení výsledku. Pro samostatný krok ověřit úplné SHA-256 původního i opraveného souboru a připravit návrat k původní verzi. Po kopii a restartu ověřit režim PAPER a dokončování ticků. Účinek posoudit podle četnosti konkrétní chyby za srovnatelné provozní období.

**Blokující vady:** žádné.

**NIT:** Ve `forensics.md` opravit jednotku druhého testu. `_Clock(0.6)` znamená 0,6 s na volání. [test_paper_learning_budget_deadline.py:65](C:/Projects/CryptoMaster_srv/tests/test_paper_learning_budget_deadline.py:65)