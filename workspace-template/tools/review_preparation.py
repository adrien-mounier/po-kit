"""One preparation pass of the daily review, review.py prepare; it reads no source and settles nothing.

The work machine's pass also read the tracker through its own tracker checks, which stay on that
machine (spec #46): here the tracker's approved scopes are in requests.json beside the mail's and the
chat's, for the agent to read through its own connection.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter


def prepare(helper, origin, selected, at, new, output, budget):
    from review import read, write, stamp
    from wiki_folders import left_halfway, weekly_check
    from register import is_practice
    from source_readiness import Readiness
    if not 1 <= budget <= 3600:
        raise ValueError("Preparation budget must be 1 to 3600 seconds.")
    # Validate the working output before begin changes any preparation metadata.
    area = helper.workspace / "state/daily-review"
    output = Path(output or area).resolve()
    if not output.is_relative_to(area):
        raise ValueError("Preparation artifacts belong under the workspace's state/daily-review/.")
    started = perf_counter()
    deadline = datetime.now(timezone.utc) + timedelta(seconds=budget)
    state = helper.begin(origin, selected, at, new)
    scope = helper.scope(origin, selected)
    cutoff = state["preparation_cutoff"]
    directory = output / state["id"]
    context = helper.context(origin, selected, False)
    # begin already refreshed once; plan uses the retained capability/cursor state.
    plan = Readiness(helper.workspace, cutoff).plan()
    plan["scopes"] = [s for s in plan["scopes"] if set(s["subjects"]).intersection(scope)]
    window = helper.calendar_window(cutoff)
    tasks = []
    mapping = read(helper.workspace / "state/chat-map.json", {}).get("entries", {})
    for item in plan["scopes"]:
        task = {k: item[k] for k in ("id", "source", "field", "value", "generation", "identity", "query_from", "search_days", "reason") if k in item}
        task.update(query_through=cutoff, status=item["status"], subjects=item["subjects"])
        if stamp(item["query_from"]) > stamp(cutoff):
            task.update(status="skipped", reason="This scope is newer than the resumed preparation cutoff; prepare --new to read it.")
        if item["source"] == "chat" and item["field"] == "people":
            entry = mapping.get(item["id"], {})
            # These are hints only: the chat connection verifies account identity/access.
            task["discovery_status"] = entry.get("status", "undiscovered")
        task["metadata_path"] = str(directory / (item["id"] + "-matches.json"))
        tasks.append(task)
    files = {"context": directory / "context.json", "source_plan": directory / "source-plan.json",
             "calendar_window": directory / "calendar-window.json", "requests": directory / "requests.json"}
    for name, value in (("context", context), ("source_plan", plan), ("calendar_window", window), ("requests", tasks)):
        write(files[name], value)
    today = stamp(helper.now(at)).date()
    elapsed = round(perf_counter() - started, 3)
    summary = {
        "review_id": state["id"], "status": state["status"], "resumed": state.get("resumed", False),
        # An agent gets the day of the week of a date wrong: it is given, for today and the ten days after.
        "today": f"{today:%A %Y-%m-%d}", "next_days": [f"{today + timedelta(days=n):%A %Y-%m-%d}" for n in range(1, 11)],
        "cutoff": cutoff, "previous_cutoff": state.get("previous_preparation_cutoff"), "scope": scope,
        "register_tree": context["register_tree"], "proposal_sha256": context["proposal_sha256"],
        "record_ids": [r["id"] for r in context["committed_records"]],
        "changes_since_previous_preparation": context["changes_since_previous_preparation"],
        "pending_operations": len(context["pending_operations"]), "other_pending_count": context["other_pending_count"],
        "questions": len(context["relevant_questions"]), "source_tasks": dict(Counter(t["status"] for t in tasks)),
        "artifacts": {k: str(v) for k, v in files.items()},
        "preparation_elapsed_seconds": elapsed, "local_preparation_seconds": elapsed, "preparation_budget_seconds": budget,
        "preparation_deadline": deadline.isoformat(),
        "remaining_budget_seconds": max(0, round(budget - elapsed, 3)),
        "external_reads_performed": False, "collection_settled": False,
        "next": "Read the context. Batch the reads of requests.json through this machine's connections, then selectbatch, and do what its next says. Record actual coverage before closure.",
    }
    if helper.tour():
        summary["tour"] = True
        summary["dialogue"] = state.get("dialogue")
        summary["next"] = ("This daily review is the PO's tour, the first of this workspace. Read po-kit-tour.md, beside the routines, "
                           "and follow it from the first of its steps that is not done.")
        if is_practice(helper.workspace):
            summary["practice"] = True
            summary["next"] += ' This is a practice workspace: what that file says under "On the example" comes first.'
    due = weekly_check(today.isoformat())
    if due and due <= today.isoformat() and not helper.tour():
        summary["wiki_check_due_since"] = due
        # Offered, not made: within a daily, an agent skipped the pages that disagree, or took a true statement for an error (#151).
        summary["next"] += (' End your final summary with this line, in the PO\'s language, and never make that check yourself during the review: '
                            'The wiki\'s weekly check is due: say "check the wiki".')
    halfway = left_halfway()
    if halfway:
        summary["left_halfway"] = halfway
        summary["next"] = ("First finish the items left halfway, left_halfway: take in each of these raw sources as po-kit-wiki.md says, beside the routines, its one line to the PO included. Then: "
                           + summary["next"])
    write(directory / "summary.json", summary)
    return summary
