---
name: po-kit-change-settings
description: Change a setting of the kit for the PO - connect a tool such as the calendar, the mail or the ticket tool, their working hours, where the backups go, or keep the remarks about people the wiki leaves out by default. Use when the PO says "connect my calendar" or names a tool to connect, asks which tools you can read, says "my working hours are", "change a setting" or "keep my remarks about people", or no longer wants these kept, or in French "connecte mon agenda", "mes horaires sont", "change un réglage" or "garde mes remarques sur les personnes".
---

# Change the settings

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md`: the headings named below are there, and hold the rules of each command. Then do the one thing the PO asked. **When they said only its word, that is the request**: act on it, without asking what they mean.

Unless a line below says otherwise, give the PO all that a command prints, line by line, in their language: neither summed up nor cut, and nothing about their workspace that it does not say. What it tells you to do or to run is for you. When it refuses, its reason is your answer, as in a practice workspace, which refuses the backup.


## "connect my calendar"

Or any other tool, or which tools you can read: follow [connected tools](../po-kit-connected-tools.md). **A PO who names a tool or its kind has said yes to it**: when one tool connected to you is that one, as the only calendar, connect it now, without asking which, and run `installquestions answered tools` at once; then name the others you recommend.

## The working hours, or where the backups go

- **The hours**: run `installquestions answered working_hours` with their periods, as `installquestions answered working_hours 09:00-12:30 13:30-18:00`. It writes the settings itself: do not touch `settings.json`. For the margins alone, `installquestions answered working_hours margin 30`, or `margin 0`.
- **The place of the backups**: write it in `settings.json` as "The backup" in `AGENTS.md` says, show the PO the line that changed, then run `installquestions answered backup`.

## Another setting

"The settings" lists them all. Change the one the PO asks for, and nothing else in the file; when their words fit none, say so.

## The remarks about people

Rule 4 of `AGENTS.md` leaves out the remarks about a person's performance or career while `workspace-context.md` does not hold this line. The register tool reads it too, word for word, in either language:

    Keep remarks about a person's performance or career in my wiki and its raw sources, and show them only when I ask about that person.

    Garder dans mon wiki et ses sources brutes les remarques sur les performances ou la carrière d'une personne, et ne les montrer que lorsque je pose une question sur cette personne.

When the conversation shows that the PO already saw the line and said yes to it, go to step 2.

1. **The PO wants them kept.** Write nothing yet. Give them the line of their language, word for word, and what it means: these remarks are then in their backups too, which are not encrypted; the person concerned may have a right to see them; what was left out until now does not come back. Ask for their yes to that line, and **end your turn there**: the wish is not that yes.
2. **On their yes**, add that line alone at the end of `workspace-context.md`, made when there is none, as UTF-8 without a byte order mark. Then run `wiki check`: it says that remarks about people are kept, or the line is not the exact one.
3. **The PO no longer wants them kept.** Show the line that goes, and take it out on their yes. The remarks kept until then stay in the wiki, under their mark: say so, and offer "forget that" for them.
