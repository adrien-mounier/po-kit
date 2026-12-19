# Chat discovery and incremental collection

Use this route during subject initialization and every daily review/collect with approved chat watches. It implements the PO's choice: complete metadata discovery once per new watch identity; subsequent message reads start at the last successfully settled collection cutoff. A health check or review completion does not settle source coverage.

## Discover and retain conversations

Use the chat connection of this machine when it exposes resumable conversation discovery and bounded message parameters. When it lacks them, say so and keep the watch: the conversation stays not covered. Never replace discovery by listing every conversation and opening them, and never claim the connection was upgraded.

Discovery resolves only approved active `people` watches. It reads conversation/member metadata, verifies exact individual-chat participants and keeps native IDs in the workspace's `state/chat-map.json`, bound to the account, connection identity and watch generation. It reads no message bodies and settles no message cursor. IDs belong in this adapter state, not new subject fields.

- `resolved`: reuse the verified native chat ID; do not enumerate all chats again. A read denial or missing chat leaves collection unavailable. Verify access/account before invalidating the mapping; neither a denial nor an expired session proves deletion.
- `no_conversation`: a complete metadata scan with verified participants found no current matching chat. Keep the person watched. Next invocation searches chats updated since that discovery's cutoff; it does not repeat the historical scan. This does not prove coverage of deleted chats or historical messages.
- `incomplete`: retain the continuation and resume it on a later invocation. Do not relabel a capped scan as absence. If participant lookup was incomplete, its cutoff stays unsettled and the same scan must be retried.
- `unavailable`/`ambiguous`: retain evidence and cursor, explain the gap. An unsupported incremental filter must stay unavailable; do not silently fall back to a full daily scan or ask the PO to create a chat.

Each invocation has a page budget per person. The initial scan may take multiple invocations; continuation prevents restarting the first pages. New or re-enabled watches have their own initialization. A completed mapping survives sessions.

Discovery also has a shared elapsed-time budget for the invocation. During a daily review pass the remaining preparation time, skipping discovery when none remains. Exhaustion retains the exact metadata page and marks discovery incomplete without settling any message cursor. Resolved mappings remain reusable. Do not make missing-chat discovery a prerequisite for discussing other sufficiently evidenced points.

## Collect the bounded interval

For mail and chat, use each readiness scope's `query_from` (settled cutoff, otherwise explicit seven-day initial catch-up) through the current preparation cutoff. Discovery across old chats does not authorize unlimited message-history reading. A chat last active in May can be discovered now and read only for the current collection period. Further historical analysis requires a separately bounded request.

Read a conversation's messages by its native ID, a fixed interval in UTC and resumable pages, keeping every parameter identical across pages. Take the messages modified within the interval, with native timestamp precision. Hard-deleted messages are not covered. Unsupported filter/order semantics fail without an unbounded historical fallback.

Follow every metadata/message page within the fixed interval, retain native message/version IDs, then use the existing scoped selector, per-source cap, proposal and settlement route. Receiving a page or finding no new messages does not advance a cursor by itself. A failed, capped or pending collection resumes from its last successful settled position; do not use the latest health/probe or briefing time. Read matched bodies only within the approved person/chat and period. Preserve pending work and deduplicate overlaps.

Initial discovery completion, successful bounded message reading and applied collection are three distinct claims. Daily review reports the actual coverage and its outstanding continuation. No source write or scheduled job is activated by this route.
