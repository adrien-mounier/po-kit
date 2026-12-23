---
name: capture
description: Automatically capture new PO meeting notes and corrections, including alongside context, and meaningful work outcomes into evidence-backed records, preserving pending work and exploratory options.
---

# Capture updates

## Meeting notes: automatic capture

When the PO supplies actual new meeting notes, a debrief, minutes, a transcript or a correction, run this capture in the same turn without a separate save request. This applies with or without a named skill, including after `context`. Respect an explicit instruction not to save. A question about an existing meeting or a fictional/quoted example alone supplies no new meeting evidence.

Preserve the original supplied wording or attached source identity alongside the dated working synthesis. Compare the source and meaningful outcomes with existing notes, records and pending operations before writing: unchanged notes require no duplicate capture; a correction is a source of its own, which updates only the affected claims and leaves the source it corrects as it was. Preserve unknown subject association as a question instead of inventing a project identity.

Verify local file references stored in the register and state from the workspace. The original wording of the PO's notes is a raw source of the wiki, whatever their subject and wherever the session started. Save it unchanged, as UTF-8 without a byte order mark, under its date and subject, as `raw/2026-03-02-supplier-access.md`, by the first step of "Take in a source" in [the wiki](../po-kit-wiki.md), then run `wiki save`. Only while `raw/` is a folder of the PO's own does it go in `inbox/done/<this month>/`. A record's source names that file by its path from the workspace. Notes saved earlier in `inbox/done/` or in a project folder's `documentation/` stay there, and are read as before. Keep connector/native source references in their native form. A source link must find the saved evidence, not merely name a file in the agent's initial directory.

Before ending the turn, account for every material outcome: an applied fact/decision/adopted action, a reported promise with its evidenced scope, a pending recommendation, linked exploratory context, a retained question, or an explicit exclusion reason. A requested action is distinct from an accepted owner commitment. Keep dates, approvals and measured gains unknown when absent. Use the existing append/preview/scoped-apply and report-refresh workflow below. If capture fails, retain recoverable source notes and report the exact unfinished step; a draft file is not proof that a register update applied.

Completion: give the source link, exact applied IDs, proposed-only and unknown items, and any remaining capture failure. This is automatic routing within the active conversation; notes arriving outside it require a separately verified runner.

## Capture workflow

As meaningful conversation/source evidence arrives, use [automatic source setup](../po-kit-source-readiness.md) to retain newly identified people, keywords, tickets/queues and named conversations as suggestions. Mentions alone do not confirm a watch-list expansion; present the exact addition and access effect in the next daily review.

Retrieve the affected subject/records with [context](../context/SKILL.md), then follow [shared workflow](../po-kit-workflow.md). Keep the original wording, provenance and actual authority available in the raw source.

Classify internally against existing subjects, commitments, decisions, risks and benefits. Deduplicate by actual event/action and native/version provenance. Create independent atomic records when status, owner, decision or completion can evolve separately; otherwise update the relevant record with concise notes. Preserve previous conflicting evidence. Update subject next steps when an adopted change makes them obsolete; use supersession for a replaced decision/action. Brainstorming, a possible rebuild, provisional role or unexplained presentation request establishes no commitment or formal approval by itself.

Use the kit's operation/record definitions and source protocol. A reported deployment/access grant, technical readiness, authorised business acceptance and release approval are separate claims. Keep dates/owners/effort unknown when not established; unknown effort or an imported planning date must not become a delivery promise. Benefits retain stated measurements; scores remain reasoned proposals. Save unanswered consequential factual questions in the existing questions format, without guessing the factual answer.

For every record created or updated, read the workspace's `settings.json` objectives and check its existing links and those of its subject. A record contributes when its own `objectives` list or its subject's list names the objective number; reuse that inheritance without adding redundant direct links. Link a subject for a contribution shared by its work, or an individual record for a narrower contribution. Multiple objectives are permitted when each has an evidenced purpose; leave unrelated records unlinked.

Preserve existing objective numbers when updating a list; removal or replacement needs an explicit PO correction or a separately confirmed proposal. Use only numbers already defined in settings. An association explicitly stated or previously approved by the PO may be applied within that authority. A new association inferred by the agent, even when plausible, is a separate `interpreted: true` update with its evidence and rationale; keep it pending until the PO confirms it. Apply the authorised factual capture separately so a pending link does not block or silently approve it. Preserve unrelated pending operations through the shared workflow.

An objective link establishes contribution, not completion, skill mastery or promotion eligibility. Keep personnel assessments and remuneration outside this shared workspace. After applying objective links or changing linked evidence, regenerate `view objectives` through the workspace's launcher and report the applied versus pending links. Completion includes checking each affected record's objective contribution; an empty settings list, inherited link or justified absence of a link requires no maintenance question. This capture check does not authorise a retrospective sweep of untouched records.

Append an operations-only conversation draft with the helper's optimistic proposal hash, inspect its preview and apply explicitly authorised lines through `apply preserve`. For external collection, retain the complete kit collection envelope and actual selected coverage; settlement is separate from a conversation save. Existing pending work on another subject retains its own authority. If a new change overlaps held work, reconcile that precise conflict without soliciting a second approval for already established facts.

Report applied IDs and exact remaining status. During an active daily review, end register/day-plan saves with `-DeferMorning`: capture immediately, retain note corrections for the next coherent checkpoint and state **saved; page refresh pending**. Invoke [morning](../morning/SKILL.md) at that checkpoint, an explicit page request, completion or interruption, reusing eligible preparation. Outside a review, correct notes and refresh immediately after capture. Avoid restarting dialogue or repeating eligible collection. Completion means each meaningful outcome is applied, explicitly proposed, linked as exploratory context or retained as an unknown, with unrelated work preserved.

During an active daily review, capture completion returns to [meeting continuity](../daily/SKILL.md#keep-the-meeting-open). Report the saved result in commentary and resume the pending discussion; any page refreshed here remains an intermediate draft.

## Agreed day-plan progress

For confirmed meeting attendance or subject corrections, follow [meeting occurrence and subject evidence](../po-kit-meeting-context.md). Save the exact occurrence's status and explicit subject scope in its existing morning note, independently of follow-through fulfilment. Verify that panel's status and scoped commitments/decisions after regeneration.

Follow [day plan and captured progress](../po-kit-day-plan.md) when a plan exists for the event's day. Retrieve `dayplan show` and associate only explicit actual outcomes with existing block IDs. Save activity progress separately from commitment fulfilment: a completed chase does not close the incoming deliverable, starting a deck does not complete it, and a bundle retains unfinished items. Use evidence-backed, idempotent `dayplan progress` events and its optimistic hashes through the workspace's launcher. Full-commitment statuses derive from the saved register. Never infer Done or actual effort from elapsed or planned time, and never move remaining agreed time blocks during capture; replan with the PO.

The launcher verifies each save; `-DeferMorning` retains the review's refresh checkpoint instead of rendering each save. Correct morning notes and render at that checkpoint, or immediately outside a review. Read what the launcher prints after a save: when it says the save holds but the day page could not be written, the save is done, even though the command ended with success. Say **saved, page pending** to the PO, never run the save again, correct the cause the launcher gives and run `morning`. Report activity and operational save outcomes separately. Copied page requests alone are not evidence of a saved update.
