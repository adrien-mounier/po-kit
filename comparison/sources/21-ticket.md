Ticket ONB-244: load test of the deposit screen
Opened by: the tech lead, 29 April 2026. Severity: none, this is work, not a bug.

**Goal**: know how many customers can make their first deposit at the same time, before the regions start.

**How**: a script plays customers who arrive one after the other, faster and faster, on the first test environment, at night. The website squad has been warned.

**Result**: 600 customers in ten minutes without an error. The screen answers in less than two seconds. At 900 customers, one in thirty waits more than five seconds, and nothing breaks.

**Comments**

- the tech lead, 29 April: the first run was wrong, my script still stopped itself at 50 calls per second. The payments API has taken 80 since its upgrade in March. Corrected and run again, the figures above are the good ones.
- the server developer, 29 April: at 900 our own server is the one that sweats, not the others. I can give it more memory, it takes an hour.
- the tech lead, 29 April: do it before June. And write it down, please, the last time nobody knew who had done it.
- the mobile developer, 30 April: so the deposit is not what will slow us down. The VID desk is: twelve agents for the whole country, somebody told me.
- the tech lead, 30 April: that one we cannot test at night.
