# Note, 22 January 2026: the systems, as the tech lead drew them for me

The tech lead filled a whiteboard. I took a picture, it is unreadable, so here is what I remember.

- **The app** talks to our own server, and our server talks to everybody else. The app never talks to another system by itself.
- **The ledger** is where the accounts live. It is older than most of the team, and everybody calls it "the old lady". It is closed for its own work every night from 1:00 to 3:00; an account opened in between waits until the morning. It keeps 35 characters for the name of a customer, first names and family name together, and cuts the rest without telling anyone.
- **The text messages** leave through an outside company, 6 cents each. The app's own notifications cost nothing, so use these whenever you can.
- **The payments** go through the payments API, which belongs to another team. The tech lead will write to me about it, "because you will promise something".
- **The statistics** arrive the next day around 10:00. Whoever looks at them at 9:00 sees two days ago and panics.

We have three test environments. The third one is shared with the website squad and is broken every other week.

The squad: the tech lead, two mobile developers, one server developer, the UX designer, the business analyst (half of their time, the other half is for the website). The test team is not ours, we share it with two other squads. The architect comes when called.

What worries the tech lead: the number of outside suppliers in the journey. Each of them has its own opening hours, its own contract and its own way to fail. What worries me: I counted eleven names on that whiteboard.

To do: ask for the ticket tool again. Ask who decides about the look of the emails.
