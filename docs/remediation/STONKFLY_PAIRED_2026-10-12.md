# Stonkfly: párové měření v jediném PAPER procesu

Změna navazuje na sjednocený engine z 8. října. Nemění P0 prahy, sizing,
náklady ani pravidla běžících strategií. Neprokazuje ziskovost.

## Skutečný tok

`Binance WS → existující cache → canonical PAPER evaluator → Stonkfly offer`
`→ queue velikosti 1 → jediný neural worker → frozen + plastic`
`→ StrategySignal → společný signal_router → REJECT_SHADOW_ONLY`
`→ stávající shadow SQLite → stávající metrics publisher/outbox/quota → Firebase`.

PAPER rozhodování a učení uzavřených skutečných PAPER obchodů nadále používá
existující executor, durable close journal, adaptive learner a Firebase bridge.
Neuronální experiment neotevírá pozice a jeho výsledky nekontaminují portfolio.

## Experiment a stav

Opt-in `STONKFLY_PAIRED_ENABLED=true` se zapíná současně s
`STONKFLY_ENABLED=true`, `STONKFLY_VARIANT=frozen`, `STONKFLY_MODE=shadow`,
`STONKFLY_REWARD_MODE=disabled`, `STONKFLY_RESOURCE_PROFILE=hetzner_4gb_v1`.
Výchozí oba enable příznaky zůstávají false. Symbol je BTCUSDT, interval 300 s,
frame 320×180 RGB, původní model/decoder a stávající 2GiB worker limit.

Jeden ověřený connectome/kernel střídá dvě úplné oddělené neuronální historie.
Obnovují se všechna mutable pole, cursor, spike count, frozen flag a váhy
plastic edges. Ostatní graph váhy jsou podle pinned zdroje po konstrukci neměnné.
Žádné dvě plné connectome instance neběží současně. Frozen vypíná plasticity;
plastic zapíná skutečný upstream learning mechanismus, bez externí odměny.

Nové evidence identity jsou `stonkfly_frozen_paired_v1` a
`stonkfly_plastic_paired_v1`. Původní `stonkfly_frozen_v1` / `stonkfly_plastic_v1`
zůstávají samostatné. Staré výsledky ani checkpointy se nepřepisují.

Obě větve dostávají stejný frame a následné cenové ticky. Registrace páru a
zpracování ticku mají společnou bránu mimo WS callback. Pokud inference nebo
persistence selže, experiment se vypne; hlavní PAPER proces pokračuje.
Pokud SQLite potvrdí jen první prediction před chybou druhého zápisu, report
pár označí jako neúplný. Nezahrne jej do počtu srovnatelných párů.

## Checkpoint a provenance

Oba stavy se atomicky ukládají v jediném hashovaném NPZ přes CheckpointStore
pod externím `checkpoints/paired_intrinsic_v1/`. Manifest váže source/config/model,
dataset, graph plastic edges a společnou sekvenci. Čtení používá
`allow_pickle=False`; velikost, ZIP/NPY hlavičky, shapes, dtypes, indexy a hodnoty
se kontrolují před předáním native kernelu. Mismatch znamená vypnutí Stonkfly.

Každá prediction obsahuje identitu strategie, vstupní hash, předchozí checkpoint,
pair_sequence a `experiment_protocol=paired_intrinsic_v1`. Runtime kontroluje
navazující sekvenci i provenance. Checkpoint musí být potvrzen před publikováním
páru. Pád po checkpointu před evidencí může způsobit mezeru v observations;
restart staré inference neopakuje a nevyrábí chybějící evidence.

Změna podepsaného zdroje/configu není automatická migrace checkpointu. Při
mismatch jej nemažte ani nepřeznačujte: je nutná dokumentovaná migrace nebo
samostatně identifikovaný nový experiment. Vypnutí párového experimentu:
`STONKFLY_PAIRED_ENABLED=false`; úplné vypnutí: `STONKFLY_ENABLED=false`, následně
restart pouze existující `cryptomaster.service` v bezpečném maintenance okně.

## Metriky a ověření

Stejný souhrnný Firebase dokument obsahuje počty párů, čas celého páru včetně
checkpointu, per-variant counts/label, difference_hz, gate_spikes, KC_spikes,
changed_edges a mean_efficacy; dále dosavadní queue/error/stale/resource metriky.
Raw neuron arrays zůstávají v lokálním checkpointu. Nevzniká nový cloud writer.

Existující `scripts/stonkfly_research.py --benchmark` při vypnutém runtime a
zapnutém paired flagu provede konečný offline resource test: páry kontrolních
frame, restart obou historií a pokračování, poté dvě sekvenční samostatné
reference. Vyžaduje přesnou shodu neural scalars. Fixture testy tento skutečný
benchmark nenahrazují. Serverový benchmark před aktivací běží po Linux testech,
při nulových otevřených pozicích a zastavené původní službě, aby se modely
nepřekrývaly v RAM. Selhání obnoví původní službu a konfiguraci.

## Omezení učení a ekonomického hodnocení

`reward_mode=disabled` je záměrný: současné observe API nemá decision-specific
delayed reward. PnL předchozího rozhodnutí nelze korektně aplikovat na libovolný
nový frame. Live KC aktivita dosud byla nulová; samotné zapnutí plasticity není
důkaz skutečné změny vah. Reportuje se skutečný changed_edges, nikoli „learning
success“. Žádná externí odměna nesmí obcházet P0.

OBSERVE paths nejsou hypothetical trades podle skutečného PAPER exit lifecycle:
postrádají plný cost/geometry/context snapshot a přesné terminální ticky.
Proto tento release netvrdí live attributable reward ani closed hypothetical
P/L. Chybí korektní outcome/replay/durable attribution protokol a důkaz edge.
SELL zůstává prediction label, bez implicitního futures SHORT.

Samostatná oprava offline dynamic evaluatoru používá `context.current_price`
při přeskočení SL/TP stejně jako broker. First-cross barrier model zůstává
explicitním offline modelem; research CostBreakdown a brokerovo zaokrouhlování
nadále nejsou totožné účetní konvence.

Další evidence target: plné časově zarovnané frozen/plastic observations,
validní causal hypothetical outcomes a nejméně aktuálních 30 uzavřených
post-cost výsledků na P0 segment při EV>0, PF≥1.2 a timeout≤60 %. Splnění těchto
čísel samo o sobě automaticky nezapíná Stonkfly execution. Současný výsledek je
`NOT_EVALUATED`, nikoli kladný edge.
