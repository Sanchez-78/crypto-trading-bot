E2_RUN3_START_APPROVED

1. Ano. Od 8. 12. 2026 09:54:26 do 9. 12. 2026 10:09:16 UTC běžel `MainPID 191470` bez restartu a za celých 24 h 14 min 50 s měl 0 výskytů `OperationalError('interrupted')`.

2. Běh 3 smí začít s kódem schváleným v kole 12. Jednosymbolová značka může snížit p99 základny a zpřísnit limit, ale každou mezeru mezi po sobě jdoucími značkami `tick complete`, která překročí `2×p99`, watcher nadále zachytí.

3. Ano. Orchestrátor smí zahájit capture až poté, co v nové živé základně PID 191470 ověří alespoň 100 intervalů `tick complete` a 0 výskytů `interrupted`. Při takové základně první následný výskyt `interrupted` vyvolá `new_error_line`.