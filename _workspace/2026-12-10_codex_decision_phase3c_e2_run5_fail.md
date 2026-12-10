## ROZHODNUTÍ_E2

**Přijímám `E2_FAIL` jako selhání izolace testu.** První replay `off ×1` skončil při importu `market_stream`. Modul `learning_storage_local` se pokusil vytvořit adresář pod `/opt/cryptomaster` a dostal `EROFS`. K měření režimu `off` se replay nedostal. Capture i peak prošly, paměťové čítače `max`, `oom` a `oom_kill` měly nulový přírůstek a úklid byl úplný.

**Schvaluji opravu izolace pomocí bind mountu.** Každý replay dostane vlastní, nově vytvořený prázdný `$D/opt_sandbox` připojený na `/opt` v privátním mount namespace. Před importem musí `isolation_ok()` ověřit oba očekávané rw mounty, shodu `major:minor`, přesný kořen `/opt` odvozený z pole 4 záznamu pro `$D` a prázdný obsah `/opt`. Jakýkoli další rw mount nebo nejednoznačný záznam běh zastaví. `/run/systemd` zůstane zakrytý. Stub `learning_storage_local` zamítám, protože by vynechal skutečnou inicializaci a další absolutní cesty by zůstaly neověřené.

**Běh 6 schvaluji po splnění tří podmínek:** cílené testy `mountinfo` přijmou správný bind a odmítnou cizí rw mount, nesprávné zařízení, kořen i náhradní tmpfs; oprava projde review; serverový self-test ve stejné izolaci úspěšně importuje skutečný `market_stream` a ověří, že soubory vznikly v `$D/opt_sandbox` a hostitelský `/opt` zůstal nedotčen. Do výsledku replay patří relativní cesty a velikosti vytvořených souborů.

## ROZHODNUTÍ_DEPLOY

**A–C lze nasadit hned mezi běhy**, každý krok samostatně podle schváleného postupu. Restart mezi běhy je přípustný. Po ověření posledního nasazení zahájit běh 6 s novou základnou alespoň 100 rozestupů `tick complete` a s nově změřenou chybovostí. Od začátku základny do ukončení E2 musí zůstat nasazení i identita procesu stabilní.

**D odložit do fáze 4, E až po ověření D.** Při plánované přestavbě `paper_source_learning.py` sloučit žurnálový hook, hook P2/P3 a schválenou opravu `read_outcomes`. Ověřit aktuální předobraz proti manifestu, přepočítat výsledné hashe a sloučený artefakt znovu otestovat a předložit k review. Příznak Firebase ponechat při instalaci vypnutý. E provést jako samostatnou aktivaci.

## RIZIKA

- Chybná výjimka pro `/opt` by mohla zpřístupnit hostitelský strom. O původu mountu rozhoduje kontrola před importem. Seznam souborů dokládá výsledek zápisů.
- Převzetí základny z běhu 5 by po restartu zkreslilo porovnání latencí a chyb.
- Samostatné nasazení D by zneplatnilo předobraz `e0d4ae6d…`. Použití starého artefaktu ve fázi 4 by mohlo přepsat hook P2/P3.