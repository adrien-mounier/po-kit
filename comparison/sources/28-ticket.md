Ticket ONB-263: deposits refused on Tuesday evening
Opened by: customer support, 10 June 2026. Severity: high.

**Description**: between 18:10 and 18:50 on 9 June, customers who made their first deposit got "Something went wrong, try again later". Fourteen calls. Two customers tried five times.

**Comments**

- the server developer, 10 June: our server is fine. We were refused by the payments API: too many calls, although we were nowhere near 80.
- the tech lead, 10 June: I went downstairs. After their breakdown of 2 June, Core Flows brought the limit down to 65 calls per second. It is there to stay, the new machines did not keep their promises. They had sent a mail, to an address that nobody has read since April.
- the tech lead, 10 June: and that evening the website had a promotion on savings, which took nearly all of it. So we got the crumbs.
- the mobile developer, 11 June: I can make the app try again by itself after a minute and a bit, before it shows an error. Most customers would see nothing.
- the PO, 11 June: yes please. And could the website squad tell us about its promotions?
- the tech lead, 11 June: I have asked for a shared calendar. Do not laugh.
- the server developer, 12 June: I have put our squad's address on their list, and taken off the old one.
- the test team, 16 June: the new attempt works, tested with the limit set to nearly nothing. Closed with the version of 17 June.
