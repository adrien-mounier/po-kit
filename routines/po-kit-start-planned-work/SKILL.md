---
name: po-kit-start-planned-work
description: Start a work block of the day plan - the one the PO names, at once, or else the one planned for this hour once they said yes - sum up its project and begin the work, and note at its end what was done. Use when the PO says "let's start", "start my 10 o'clock" or "let's work on what I planned", names a task of their plan to work on now, or in French "on commence", "on travaille sur ce que j'ai prévu", "on y va" or "je commence ma session de 10 h", and when such a session ends. The day itself, its review or its page, opens with po-kit-start-daily or po-kit-create-day-page.
---

# Start planned work

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace and read its local context.

A **session** is one work block of the day plan the PO agreed. It needs the plan alone: a calendar is read for one thing, a session the PO moved in it.

## 1. Know which one

When the entry of `calendar` in `connections.json` has `"writes": true`, the plan is booked in the PO's calendar, where they may have moved a session: first read it again into the calendar snapshot, as step 1 of [the day page](../po-kit-create-day-page/SKILL.md) says. Otherwise read no calendar.

Run `dayplan session` through the workspace's launcher, with the hour when the PO named one: `dayplan session 11:00`. It says which session fits that hour, or the nearest one with the meeting that stands there, then the others of the day; take its word for it, never count the hours yourself.

**When the PO named the work or its hour, and one session alone fits what they said, that is their yes**: go to step 2 now, without asking. Your first line says which it is, as `The budget cut for the sponsor, planned at 10:00.`

Otherwise, as on "let's start" alone, ask, in the PO's language:

    Start what? At 10:00 you planned "Budget cut for the sponsor". Is that the one?

When the session it names first is not of this hour, say when it ended or starts, and list the others with their times. **End your turn on that question, even when one session alone is left**: until they answer, open nothing on the project, draft nothing and save nothing.

With no plan for today, or no session left in it, say so and ask what they want to work on, unless they said it. That is the session: it has no block, and the plan stays as it is.

Done when the PO named the work, or said yes to it.

## 2. Open it

All of this in one message, the one that follows their yes:

1. **The project in a few lines**, from its records, those `dayplan session` names first, and from the pages of the wiki that bear on it, cited as [a question on a project](../po-kit-ask-about-project/SKILL.md) says. For a session that prepares a meeting, add what `brief` gives on it, as [meeting occurrence and project evidence](../po-kit-meeting-context.md) says.
2. **What the session must produce**: the block's own words. Without a block, propose it in one sentence.
3. **The work itself**: a first draft, or the one question it cannot start without. When the block names a file that does not exist yet, write the draft there now: it is a draft, and needs no other yes. When that file exists, change nothing in it before the PO said yes to what you would change. Where a routine does that work, as the steering pack, the weekly or a ticket, follow it.

As the work goes, [capture](../po-kit-capture.md) keeps what the PO decides, promises or explains.

## 3. Close it

The session ends when what it must produce is there and the PO agrees, or when they stop. Before your last message:

1. **In the register**, by [capture](../po-kit-capture.md): each thing decided, promised or done.
2. **On the plan**, as "Capture during the day" of [the day plan](../po-kit-day-plan.md) says: one `dayplan progress` event on the block, `done` when what it must produce is there, otherwise `in_progress` with what is left. A block whose completion is `records` takes no event: it is done once its commitments are. A session without a block has nothing to note here.

Then tell the PO what was done, where it is noted and what is left.

**When nothing was done, say so**, note no progress, and offer to plan it again: later today, by a re-plan, or another day, in that day's daily.
