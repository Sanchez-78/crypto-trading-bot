E2_RUN_APPROVED

1. **Ano.** `umount -l /proc` běží až v novém mount namespace s `--propagation private`, takže odpojení `/proc` a jeho podřízených mountů se na hostitele nepřenese (`scripts/research/pdj_e2.py:692`, `:714–715`).
2. **Ano.** Díky `--pid --fork` připojuje shell nový procfs už v PID namespace replaye, což podle dodaného výsledku sondy potvrzuje PID 1 = `sh` a viditelnost čtyř procesů (`scripts/research/pdj_e2.py:693`, `:714–715`).

**Vady:** Žádná nová blokující vada ve třech zadaných třídách. `isolation_ok()` nadále zastaví replay při zapisovatelném mountu mimo běhový adresář (`scripts/research/pdj_e2_replay.py:57–60`).

**NIT:** V popisu diffu doplnit, že `TMPDIR` a `SQLITE_TMPDIR` nově míří do jediného povoleného zapisovatelného adresáře (`scripts/research/pdj_e2.py:701`).

**Běh 4 smí začít od baseline a musí zopakovat celou sekvenci včetně nového 40minutového záznamu.**