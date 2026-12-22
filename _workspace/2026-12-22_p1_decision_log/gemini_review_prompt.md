Jsi nezávislý recenzent kódu (Python, obchodní bot, jen PAPER). Pokus se změnu ZAMÍTNOUT.
Přiložené soubory:
- codex_design.md je schválený návrh.
- artifact_lf.diff je diff modulu src/services/p0_8_plus_live_pipeline.py.
- tests.diff obsahuje nové testy (32 passed lokálně).

Vědomé odchylky od návrhu:
1. cost_breakdown má všechna pole null. Router rozklad nevrací a _revalidate_paper_probe jsem nerozšiřoval, aby se neměnila signatura. final_cost_bps a final_net_bps se plní z kandidáta vráceného revalidací, jen pokud se objekt změnil.
2. Zástupné nuly z routeru se poznají podle `not admitted and cost==0.0 and net==0.0`, ne podle seznamu kódů.
3. quote_age_ms má navíc volání time.time(), jen při zapnutém příznaku.

Zkontroluj tyto body:
(a) Změnilo se chování při vypnutém i zapnutém příznaku? Patří sem pořadí, počet volání open_paper_position, `continue` uvnitř try/finally i výjimky.
(b) Může selhání logování zablokovat tick?
(c) Je replay deterministický?
(d) Jsou testy dostatečné?
(e) Jsou odchylky přijatelné?
(f) Jaký je objem syslogu?

Odpověz česky, nejvýš 400 slov. Verdikt: APPROVE_CODE, nebo CHANGES_REQUIRED se seznamem přesných oprav. Co z příloh nelze ověřit, označ NEJISTE. Na konci uveď ZAPIS_DO_SDILENE_PAMETI.
