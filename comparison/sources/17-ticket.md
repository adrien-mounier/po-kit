Ticket ONB-231: the app closes when the customer turns the phone during the deposit
Opened by: the test team, 8 April 2026. Severity: medium. Version: the one in test.

**Steps**: open the deposit screen, type an amount, turn the phone.
**Expected**: the amount is still there.
**Found**: the app closes. When it is opened again, the customer is back at the contract, already signed.
**Seen on**: four phones out of six. Not on the two older ones.

**Comments**

- the mobile developer, 8 April: found it. The screen is built again when the phone turns and forgets what it knew. One line to change, and a second one to be sure. Too late for this version, the freeze was last Thursday.
- the UX designer, 8 April: could we simply forbid turning the phone on that screen?
- the mobile developer, 8 April: we could, but people who enlarge the text turn their phone. You told us so after the talk on accessibility.
- the UX designer, 8 April: I did. I withdraw.
- the test lead, 9 April: next version then. A reminder for those who plan with the old calendar: since the beginning of April we go out on the Wednesday, not the Tuesday, because the payments platform now does its maintenance in the night from Monday to Tuesday and is slow in the morning after. Still every second week, and the freeze stays on the Thursday at noon.
- the mobile developer, 9 April: noted. Fix merged.
- the test team, 14 April: tested on eight phones, turned them until we were dizzy. Closed.
