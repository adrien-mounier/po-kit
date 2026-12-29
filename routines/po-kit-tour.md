# The tour

The PO's first daily review, held when the receipt of `prepare` says `"tour": true`. In about 15 minutes, it takes a new PO from nothing to an agreed day and their day page, on their own work.

**These six steps take the place of the daily routine's.** Of that routine, only "Keep the meeting open" and "Present and agree the day plan" hold here. Everything else it asks or offers starts at their second daily: document folders, gates, objectives, scores, the weekly, a new version of the kit.

## The questions

**Five at most, one at a time, each only when its step says so**: what they work on, the lines that wait, today's meetings, what to follow, the day plan. What their notes do not say is left out of the register, never asked for here nor guessed. What was skipped at the installation is not mentioned, but for the working hours you assume, in step 5.

An answer the PO gave ahead counts, a yes to what you will propose included. A question they leave for later is left: go on.

Keep each question through `dialogue waiting`, and each answer through `dialogue discussing --resolution "<the step>: <the answer>"`, as [day preparation](po-kit-day-preparation.md#fast-preparation-and-checkpoints) says: it is how an interrupted tour is taken up.

Give a date as the PO or a program gave it, without a day of the week you worked out yourself: the receipt of `prepare` names those of `today` and of the `next_days`. Speak the language the PO writes in. The day page and the help card are in the workspace's, `languages.default` in `settings.json`.

## Taken up after an interruption

The receipt's `dialogue` is where the tour stopped: the steps before the one it speaks of are done, whatever they left. When a question waits there, the PO's message may answer it; otherwise ask it again, as it is. Without a `dialogue`, start at the first step whose "Done when" does not hold.

Say in one line where you take it up. The notes are in `inbox/` until they are recorded, then in `raw/`: never ask for them again, and record nothing twice. On another day than the one it stopped on, steps 3 and 5 are about today: do them again.

## On the example

**Only when the receipt says `"practice": true`.** The tour is then the same, on the fictional note of `inbox/`, but for this:

- Your first line and your last answer say it: `This is the example: fictional work, in a folder apart from yours.`
- The PO gives nothing of theirs: leave steps 3 and 4, open none of their tools, and plan the day without a meeting.
- What they tell or paste of their real work is not recorded here: say that it goes in their own workspace, after the example.
- It has a small wiki: when the PO asks how this fictional work goes, answer from it, as "The wiki" of its `AGENTS.md` says.
- Your last answer offers to delete the example, as step 6 says.
- When the PO stops before the end, "show me on an example" takes it up from there: their "daily" is for their own work.

## 1. Their subjects

1. **Take the notes**: what the PO pasted or named, or else the files of `inbox/`. With none, ask: `What are the two or three things you are working on?` Their answer is then the note.
2. **Save a pasted text or an answer first**, as it stands but for a remark that rule 4 of `AGENTS.md` leaves out, under today's date and its subject, as `inbox/2026-03-02-supplier-portal.md`: an interruption then loses nothing.
3. **Choose one to three subjects, never more**, whatever number the notes name: those with something dated, decided or awaited soonest. A subject is a piece of work that lasts, not a task or a meeting. When the notes name others, add one question to `state/questions.json`, without `about`, for their next daily and not asked now: `Your notes also name <each of them>: shall I add them?`, recommended `Yes, at your next daily.`
4. **Write `state/proposal.json`**, the whole of it as below: first each subject, then what the notes state about it. What they say of the other subjects waits with these.

       { "collected_at": "2026-03-02T09:10:00+01:00", "sources_read": [ { "source": "notes", "cutoff": "2026-03-02T09:10:00+01:00", "items": 1 } ],
         "sources_not_covered": [ "mail", "tracker", "chat" ], "notes_processed": [ "2026-03-02-supplier-portal.md" ],
         "operations": [
           { "op": "create", "type": "subject", "interpreted": false, "fields": { "title": "Supplier portal", "kind": "product", "horizon": "now",
             "evidence_level": "fact", "source": { "where": "inbox/2026-03-02-supplier-portal.md", "read_on": "2026-03-02" } } },
           { "op": "create", "type": "commitment", "interpreted": false, "fields": { "title": "Send the sponsor the list of suppliers", "subject": "line 1",
             "date_of_fact": "2026-03-02", "owner": "the PO", "owed_to": "the sponsor", "due_date": "2026-03-04",
             "evidence_level": "fact", "source": { "where": "inbox/2026-03-02-supplier-portal.md", "read_on": "2026-03-02" } } },
           { "op": "create", "type": "decision", "interpreted": false, "fields": { "title": "Open to the suppliers of the north region first", "subject": "line 1",
             "date_of_fact": "2026-03-02", "status": "taken", "decided_by": "the sponsor",
             "evidence_level": "fact", "source": { "where": "inbox/2026-03-02-supplier-portal.md", "read_on": "2026-03-02" } } } ] }

   - A subject's `kind` is `product` and its `horizon` `now`, unless the notes say otherwise. It has a `next_step` when the notes state one.
   - An action, a promise or a delivery is a `commitment`. A choice made is a `decision` that is `taken`; a choice awaited is one that is `pending`, with `needed_from` and `needed_by`. A danger the notes name is a `risk`, its `severity` `urgent` when they say it cannot wait, `watch` otherwise.
   - A person or a date the notes do not give is left out. "Before 4 March" is due on 4 March: the date they gave, a plain fact. "I" is `the PO`. `date_of_fact` is the day the notes give, or today.
   - `"interpreted": false` is for what the notes say in so many words, as in any capture, decisions included; `true` for a line where you had to work out a person or a date.
   - These fields and no other: no effort, no objective, no estimate of yours.
5. Run `preview`, then `apply plain -DeferMorning`: the plain facts are recorded at once.
6. Take each note `apply` filed into [the wiki](po-kit-wiki.md), with `wiki save -DeferMorning`. What is due or awaited stands on its pages as its record alone, `[C-2026-001]`, never with its date. What the PO explains later in the tour goes there too, at once.
7. Show the PO what you drew from their notes: each subject, with its commitments and decisions under it, in their words. Name the subjects you left for later.

Done when the register holds one to three subjects, `inbox/` holds no note and each note filed is in the wiki.

## 2. The lines that wait

Only when `apply plain` printed `Waiting for the PO`: with none, go to step 3 and ask nothing. Show these lines, and ask in one question which to keep. `apply <numbers> -DeferMorning` records the ones they keep and drops the others; `apply preserve <numbers> -DeferMorning` records them and leaves the others for later.

Done when no line waits, or the PO left them.

## 3. Today's meetings

- **A calendar is connected**: read today's meetings, today only, from today to tomorrow, as the end of a search is left out, into `state/calendar.json`, as step 2 of the [morning routine](po-kit-morning/SKILL.md) says. Ask nothing.
- **None is**: ask `Any meetings today?` What the PO says goes in the day plan, never in `state/calendar.json`.

Done when you know today's meetings, or that there is none.

## 4. What to follow

Only when `connections.json` has `mail`, `tracker`, `chat` or `documents` in another mode than `off`.

**Until the PO's yes, open nothing in them: no search, no list, no test.** Propose what to follow, from the notes only, in one question for all the subjects, and say what it opens:

    May I follow this in your mail, seven days back?
    - Supplier portal: the tech lead, "supplier portal"
    I read only the mail you exchange with these people or that holds these words.

With a chat, following a person also reads the PO's whole one-to-one chat with them: say so. With documents, a word reads each document changed in these seven days that holds it: say so too. For a common word, as "budget", which opens more than the subject, propose a narrower one. For tickets, name the ticket numbers or the project the notes give; when they give none, ask for it in this same question.

- **On their yes**, read it as [automatic source setup](po-kit-source-readiness.md) and the [sources of the collect](po-kit-collect/sources.md) say:
  1. Record on each subject **all that your question named, as it named it**: a person known by their role is followed by their role. One line per subject, applied with `apply <numbers> -DeferMorning`:

         { "op": "update", "id": "supplier-portal", "interpreted": false, "source": { "where": "conversation with the PO", "read_on": "2026-03-02" },
           "fields": { "watch_list": { "people": [ "the tech lead" ], "keywords": [ "supplier portal" ] } } }
  2. Run `prepare --new`: its `requests.json` gives each search to make, from `query_from`, seven days back.
  3. Make each search, prove it, and give what it matched to `select`. **Open only what `select` returns under `selected`**: what is older stays closed.
  4. Record what you read as in step 1, but create no subject. Tell the PO what it adds, in three lines at most.

  **When lines of step 2 still wait in `state/proposal.json`, keep them**: they come first, as they are, in each proposal you write here, and point 1 applies yours with `apply preserve <numbers> -DeferMorning`.
- **On a no, or later**: run `readiness defer <readiness_id>` for the question on what each subject follows, in `state/questions.json`, and go on.

Done when what they agreed to is read, or left.

## 5. The day plan

1. Run `installquestions`, for the working hours to assume and those kept free: the rest it says is for their next daily. Say them with the plan, as `I assume you work 09:00 to 18:00, and I keep the first and the last hour free.`, so that the PO corrects them in a word.
2. Propose what is left of today, from now on, as [the day plan](po-kit-day-plan.md) says: the meetings, a break, a buffer, and one to three tasks drawn from what the PO owes or has to decide. What someone else owes is never the PO's task. A meeting of `state/calendar.json` is a block of kind `meeting`, its `calendar_key` that meeting's `start`, then `|`, then its `title`. A meeting the PO told you, with no calendar read, is a block of kind `task`, completion `activity`, success `The meeting was held.`; in an hour kept free, its `protected_time_exception` is what the PO said of it.
3. Run `dayplan preview` on it and correct what it refuses. Then show it as a table, and ask whether it suits them. On their yes, `dayplan agree ... -DeferMorning`. With a calendar connected, it gives a line for your last answer, that a yes to the plan can book the day: ask nothing about it.

When less than an hour is left to plan, the last hour kept free aside, or the PO wants no plan today, say that their next "daily" will plan the day, and go on.

Done when `state/day-plan.json` is agreed for today, or there is none to agree today.

## 6. The end

1. Write `state/morning.json`, with up to three actions to do first, each about a record you wrote:

       { "meetings": [], "first": [ { "record": "C-2026-001", "title": "Send the sponsor the list of suppliers", "why": "Due on 4 March." } ],
         "messages": [], "progress": {} }

2. Write the coverage of each source `connections.json` declares, `through` no later than the `cutoff` that `prepare` gave, and run `prepared` on it, then `finish complete`, as [day preparation](po-kit-day-preparation.md#coverage-and-completion-metadata) says:

       [ { "source": "notes", "status": "covered", "from": "2026-03-02T00:00:00+01:00", "through": "2026-03-02T09:10:00+01:00", "detail": "The note pasted today." },
         { "source": "calendar", "status": "off", "detail": "Not connected." }, { "source": "mail", "status": "off", "detail": "Not connected." },
         { "source": "tracker", "status": "off", "detail": "Not connected." }, { "source": "chat", "status": "off", "detail": "Not connected." } ]

   **Only `finish complete` ends the tour**: when the PO stops before, run `finish partial` and say that "daily" takes it up from there.
3. Run `morning`: it writes the day page, and makes the first backup when a place is set.
4. Open the day page in the PO's browser. One that does not open is no error: go on.

       uv run --no-project --python 3.12 python -c "import pathlib, sys, webbrowser; webbrowser.open(pathlib.Path(sys.argv[1]).as_uri())" "<workspace>/views/morning.html"

5. Give your last answer, in this order:
   - what they have now, in a few lines: the subjects, the plan, the hours you assumed, the line `dayplan agree` gave on booking the day, and what waits for their next daily;
   - the full path of the day page, `views/morning.html`, which should now be open in their browser, and that the first backup is made, only when a place is set: without one, say nothing of backups;
   - that you remember, in this one sentence: `I remember what you explain to me about how things work: ask me about it at any time.` On the example, this one in its place, its question as the help card has it: `In your own workspace, I remember what you explain to me about how things work. Try it here: ask me "how does a release go out?"`;
   - how to come back, not on the example: `From tomorrow, open a new conversation in the folder <workspace> and say "daily". For the weekly, the same, and say "weekly".`;
   - on the example only: that "daily", said in a new conversation opened in any folder, starts on their own work and makes their workspace, and `Shall I delete the example? You can also say "delete the example" any other day.`;
   - **the help card, whole and last**: [the English one](po-kit-help-card-en.md) or [the French one](po-kit-help-card-fr.md), copied as it is, in its code block. Nothing comes after it, not even a question.

Done when the PO has the help card. On the example, a yes that follows is for "delete the example" in [the routine that looks after the kit](po-kit/SKILL.md). On a no, or later, the example stays, and you do not offer it again.
