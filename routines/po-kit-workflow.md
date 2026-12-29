# Shared workflow

Read [workspace resolution](po-kit-workspace-resolution.md), the workspace's `AGENTS.md` and its references, and the PO's own `workspace-context.md` with what it says to read. These local rules override generic kit examples: current register authority, approval owners, source access, personal versus team capacity, organisational value and automation remain in force.

Reuse required instructions already read and retained in this session when unchanged; check/reread affected material after changes or compaction loses it. Load case-specific references when that case applies. Keep full selected records and source evidence in working files; print compact counts, changed IDs, diagnostics and exact paths. A truncation notice requires a targeted read of missing relevant content, not another full dump.

The routines live in the agent's skills folder. Use their full paths from a project session. A project folder is a subject's by its entry in `project_folders` of the workspace's `settings.json`; folder names are not identities. A session started anywhere else coordinates across subjects; a project session writes only its subject, and may read the material dependencies of the others. Technical execution needs an explicit task or existing authority.

## Local helper and commands

Run Python through `uv run --no-project --python 3.12 python`. The helper works on the workspace whose `tools/` holds it. Global arguments precede the command:

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py --from <initial-directory> context
uv run --no-project --python 3.12 python <workspace>/tools/review.py --subject mobile-onboarding context --history
```

Read full selected records, including notes. `--history` adds retained field history; use Git history/source evidence when needed. The helper separates applied records, relevant pending lines, other pending count, questions, calendar, source cursors and prior preparation. It does not certify fresh source truth or choose what deserves attention. Targeted search in the subject's project folder should follow the actual question; opening the whole source corpus is unnecessary.

All PO commands use the workspace's launcher, `<workspace>/tools/po.py`, by its full path. Helper/launcher calls hold the system's own lock on `state/operation.lock` throughout the operation, on Windows and on a Mac. Concurrent writers receive a clear running-operation error; crashes release the lock automatically. The residual ignored lock file cannot block later work. Run shared state edits sequentially; Git index locks retain their separate owner-check rule.

## Preserve pending operations

Prepare new conversation operations in an operations-only JSON draft, `state/capture-draft.json` in the workspace, and delete it once `append` has merged it. The draft's `line N` references name earlier creates within that draft. A mail, a ticket or a chat message its lines rest on is named in `messages`, beside `operations`, as step 4 of [reading the sources](po-kit-collect-sources.md) says, so that it is kept whole. Merge with the hash returned by context:

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py append <workspace>/state/capture-draft.json --expected-proposal-hash <hash-or-absent>
uv run --no-project --python 3.12 python <workspace>/tools/po.py apply preserve 6 7
```

`append` preserves the existing envelope/operations, offsets draft references, previews and restores the original bytes on validation failure. It returns the new line numbers; nothing is applied. Inspect that preview, map every selected line to explicit current authority and apply only those lines. The local `apply preserve` retains the rest, resolves references through applied identifiers or new pending line numbers and refuses dependencies/overlap with held work. Re-retrieve after each application: pending line numbers change.

An existing pending collection envelope is preserved without filing notes or advancing cursors. `apply preserve settle <lines>` settles the **whole collection** only when its bodies, classification and source coverage have been processed and that settlement is authorised. Unselected operations still stay pending. For a normal collect with no unrelated pending work, existing `apply plain`/`apply` semantics remain available. Never use ordinary `apply <numbers>` to preserve unrelated lines: it drops them. Keep older unresolved collection envelopes separate from new bounded collection drafts until their provenance/coverage can be reconciled; merging two cursors by taking their maximum is invalid.

## Recording authority

Source authorization may be an applied watch or an explicit bounded request in this conversation. Use [bounded mail retrieval](po-kit-mail-retrieval.md) to execute that request; distinguish one-off access from permanent watch changes and preserve unrelated pending proposals.

Explicit facts, decisions and adopted actions established by the PO may be recorded without a second administrative yes. Preserve the operation's true `interpreted` flag and run preview/tool validation. Unadopted recommendations, proposed scores and consequential ambiguity remain pending. A grouped acknowledgement supplies no missing owner/date, meeting outcome or third-party approval, and approves no unrelated pending work. Unknown occurrence dates stay explicit in notes; when the fixed schema requires `date_of_fact`, use the observation/report date and state that the underlying occurrence date is unknown.

Keep `state/questions.json` in the existing format and preserve unrelated questions. Factual recommendations may say to leave an answer unknown; they must not supply it. Remove a question only after its answer is applied or the PO dismisses it. Rich working context belongs in the wiki and its raw sources, not in a project folder, with author/native version, occurrence/source-as-of/read dates, unknowns and conflicting claims. Do not add operational categories or promote working evidence automatically.

## Completion and reporting

During an active daily review, use the [fast preparation/checkpoint contract](po-kit-day-preparation.md#fast-preparation-and-checkpoints). `po.py apply preserve ... -DeferMorning` and `po.py dayplan ... -DeferMorning` validate/save normally and mark report refresh pending. Explicit `morning` still renders. Update notes and render at a coherent checkpoint or closure, then verify the current register header. Outside a review, capture retains immediate refresh.

State exact applied IDs, proposed-only changes, retained unrelated work and material unknowns. Regenerate morning notes after capture and use the existing renderer through [the day page](po-kit-create-day-page/SKILL.md). A report is a draft. Generic `verify` does not validate the morning HTML; inspect renderer diagnostics and compare its register header against `git -C <workspace> rev-parse HEAD:register`.

No schedule, outbound message or broader source access is activated.
