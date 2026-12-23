Ticket ONB-238: the contract shows only a part of the customer's name
Opened by: the branch network, 22 April 2026. Severity: low.

**Description**: a customer who opened an account on the website brought us their contract. The last of their four names ends in the middle. They ask, rightly, whether the contract is valid. The onboarding on the phone uses the same contract, so you will have the same problem.

**Comments**

- the business analyst, 22 April: not the first time. I found three of them in the old complaints.
- the server developer, 23 April: we send the whole name. It comes back shorter. It is the old lady again, nothing we can change on our side, and nobody will touch her before 2028.
- the legal adviser, 23 April: the contract is valid, the number of the identity document is on it. But it is not polite. Please find something.
- the server developer, 24 April: there is a field that nobody uses, "second name line". What we put there is printed on the contract, under the name. So: the name as before, and the whole name again in the second name line when it is too long. Done for the phone and for the website.
- the UX designer, 24 April: should we tell the customer?
- the business analyst, 27 April: one sentence on the screen of the contract. I write it and send it for translation.
- the branch network, 29 April: tried it with a customer who has five names. All of them are there. They were moved. Thank you.
- the test team, 30 April: closed.
