# Host security priority – 2026-09-15

Nezávislý WR50 verdikt řadí host security před další ladění WR.

## Read-only ověření

- SSH přihlášení s klíčem proběhlo a vrátilo hostname `ubuntu-4gb-nbg1-1`.
- Pokusy o vzdálené `systemctl`/`ss`/HTTP příkazy v tomto běhu vrátily
  `exit 1` (pravděpodobný forced-command/omezený SSH účet); aktuální stav
  služby proto zůstává `NOT_VERIFIED`.
- Nebyl proveden restart, změna firewallu, změna systemd, deploy ani zápis.

## Priorita

Před WR tuningem je nutné nezávisle ověřit a následně schválit:

1. dashboard bind/auth a veřejné porty;
2. běh služby pod non-root účtem a systemd sandboxing;
3. diskovou kapacitu, log retention a stav SQLite/WAL;
4. host SHA versus release artefakt;
5. rollback a staged deployment.

WR50 merge/deploy zůstává oddělený gate. Cíl WR >50 se nesmí řešit
změnou denominatoru ani obcházením těchto bezpečnostních kontrol.
