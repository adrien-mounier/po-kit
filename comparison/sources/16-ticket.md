Ticket ONB-244: load test of the deposit screen
Opened by: the tech lead, 29 April 2026.

**Goal**: know how many customers can make their first deposit at the same time.

**Result**: 600 customers in ten minutes without an error. The screen answers in less than two seconds.

**Comments**
- the tech lead, 29 April: the first run was wrong, my script still stopped itself at 50 calls per second. The payments API has taken 80 since its upgrade in March. Corrected and run again.
- the mobile developer, 30 April: so the deposit is not our bottleneck, the VID desk is.
