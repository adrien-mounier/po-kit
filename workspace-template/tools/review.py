"""The daily's helper: local context and resumable preparation; register writes remain PO Kit operations.

    uv run --no-project --python 3.12 python <workspace>/tools/review.py [--from <folder>] [--subject <id>] <command>

It works on the workspace whose tools hold it. Its commands are proven by tests/test_workflows.py and,
for prepare (review_preparation.py) and the question that waits, tests/test_review_performance.py.
"""
import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from operation_lock import follow_parent, operation_lock
from source_readiness import COLLECTED, OLDER_OFFERED, Readiness, older_asked, sources_of
from time_zone import po_time


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def run(*args, env=None):
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if result.returncode:
        raise ValueError(result.stdout + result.stderr)
    return result.stdout.strip()


def stamp(value):
    if not value or not re.search(r"(?:Z|[+-]\d\d:\d\d)$", value):
        raise ValueError("A precise timestamp with UTC offset is required.")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"


@contextmanager
def lock(workspace):
    with operation_lock(workspace) as env:
        yield env


class Review:
    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()
        self.state = self.workspace / "state/daily-review.json"
        self.proposal = self.workspace / "state/proposal.json"
        self.settings = read(self.workspace / "settings.json")
        # A project folder is a full path or one from the workspace, tied to one subject.
        self.projects = [{"folder": (self.workspace / p["folder"]).resolve(), "subject": p["subject"]}
                         for p in self.settings.get("project_folders") or []]

    def git(self, *args):
        return run("git", "-C", str(self.workspace), *args)

    def now(self, at):
        """The moment given, or now, in the PO's time zone, with its offset: to the ten-millionth of
        a second as given, without trailing zeros."""
        moment = po_time(self.settings["timezone"], stamp(at) if at else None)
        fraction = (re.search(r"\.(\d+)", at)[1][:7] if at and "." in at else f"{moment.microsecond:06d}").rstrip("0")
        offset = moment.strftime("%z")
        return f"{moment:%Y-%m-%dT%H:%M:%S}{'.' + fraction if fraction else ''}{offset[:3]}:{offset[3:]}"

    def scope(self, origin, selected):
        ids = [p["subject"] for p in self.projects]
        registered = [read(p) for p in sorted((self.workspace / "register/subjects").glob("*.json"))]
        known = ids + [r["id"] for r in registered]
        ids = list(dict.fromkeys(ids + [r["id"] for r in registered if r.get("status") == "active"]))
        if selected:
            if any(s not in known for s in selected):
                raise ValueError("Unknown configured project.")
            return selected
        # A session started in a project folder, or under one, is that subject's; anywhere else it
        # covers every subject.
        location = Path(origin).resolve()
        matches = [p["subject"] for p in self.projects if location.is_relative_to(p["folder"])]
        return matches or ids

    def context(self, origin, selected, history):
        scope = self.scope(origin, selected)
        records = [read(p) | {"_path": str(p)} for p in sorted((self.workspace / "register").rglob("*.json"))]
        chosen = [r for r in records if r.get("id") in scope or r.get("subject") in scope]
        # Explicit citations/supersession links reveal material dependencies, not a guessed portfolio graph.
        related = set()
        for r in chosen:
            related.update(re.findall(r"\[([^\[\]]+)\]", json.dumps(r)))
            related.update(r.get(k) for k in ("supersedes", "superseded_by") if r.get(k))
        dependencies = [r for r in records if r["id"] in related and r not in chosen]
        questions = read(self.workspace / "state/questions.json", {})
        pending = read(self.proposal, {})
        targets = {r["id"] for r in chosen + dependencies}
        ops = []
        for n, op in enumerate(pending.get("operations", []), 1):
            if op.get("id") in targets or op.get("fields", {}).get("subject") in scope:
                ops.append({"line": n, "operation": op})
        review = read(self.state, {})
        baseline = review.get("register_commit")
        changes = None
        if baseline:
            changes = self.git("diff", "--name-only", baseline, "HEAD", "--", "register").splitlines()
        previous_changes = None
        if review.get("previous_register_commit"):
            previous_changes = self.git("diff", "--name-only", review["previous_register_commit"], "HEAD", "--", "register").splitlines()
        if not history:
            for r in chosen + dependencies:
                r.pop("history", None)
        return {
            "workspace": str(self.workspace), "scope": scope,
            "authority_paths": [str(self.workspace / "AGENTS.md"), str(self.workspace / "workspace-context.md")],
            "project_paths": [{"folder": str(p["folder"]), "subject": p["subject"]} for p in self.projects if p["subject"] in scope],
            "register_commit": self.git("rev-parse", "HEAD"), "register_tree": self.git("rev-parse", "HEAD:register"),
            "committed_records": chosen, "explicit_dependencies": dependencies,
            "relevant_questions": [q for q in questions.get("questions", []) if not q.get("about") or q["about"] in targets],
            "pending_operations": ops, "other_pending_count": len(pending.get("operations", [])) - len(ops),
            "proposal_sha256": digest(self.proposal), "pending_collection": {k: v for k, v in pending.items() if k != "operations"},
            "review": review, "changes_since_preparation": changes,
            "changes_since_previous_preparation": previous_changes,
            "last_applied_collect": read(self.workspace / "state/last-collect.json", {}),
            "connections": sources_of(read(self.workspace / "connections.json", {})),
            "calendar": read(self.workspace / "state/calendar.json", {}),
            "source_readiness": read(self.workspace / "state/source-readiness.json", {}),
        }

    def tour(self):
        from commands.installquestions import in_tour
        return in_tour(self.workspace)

    def begin(self, origin, selected, at, new):
        from commands.installquestions import keep_to_the_example
        keep_to_the_example(self.workspace)
        run(sys.executable, "-B", str(self.workspace / "tools/source_readiness.py"),
            "--workspace", str(self.workspace), "--now", self.now(at), "searches")
        prior = read(self.state, {})
        if prior and prior["status"] != "complete" and not new and self.tour():
            # The tour records the PO's first subjects as it goes, and is taken up on whatever day the PO comes back.
            new = (set(prior["scope"]) < set(self.scope(origin, selected))
                   or stamp(prior["preparation_cutoff"]).date() != stamp(self.now(at)).date())
        if prior and prior["status"] != "complete" and not new:
            if prior.get("scope") != self.scope(origin, selected):
                raise ValueError("The unfinished preparation has a different scope; use --new explicitly.")
            return prior | {"resumed": True}
        cutoff = self.now(at)
        if prior and stamp(cutoff) < stamp(prior["preparation_cutoff"]):
            raise ValueError("Preparation cutoff must not move backwards.")
        if prior:
            archive = self.workspace / "state/daily-review-history.jsonl"
            with archive.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(prior, ensure_ascii=False) + "\n")
        state = {
            "format_version": 1, "id": uuid.uuid4().hex, "status": "preparing",
            "scope": self.scope(origin, selected), "preparation_cutoff": cutoff,
            "previous_preparation_cutoff": prior.get("preparation_cutoff"),
            "previous_register_commit": prior.get("register_commit"),
            "register_commit": self.git("rev-parse", "HEAD"), "register_tree": self.git("rev-parse", "HEAD:register"),
            "source_cursors_at_start": read(self.workspace / "state/last-collect.json", {}).get("sources", {}),
            "coverage": [], "outcome_refs": [],
        }
        if prior.get("status") != "complete" and prior.get("dialogue"):
            state["dialogue"] = deepcopy(prior["dialogue"])
        write(self.state, state)
        return state

    def prepare(self, origin, selected, at, new, output, budget, example=False):
        from machine import read_record, skills_folder
        from register import is_practice
        from review_preparation import prepare
        if is_practice(self.workspace) and not example:
            skills = skills_folder(self.workspace)
            record = read_record(skills) if skills else None
            if record and record.workspace:
                raise ValueError(f"This is the example, a practice workspace. The PO's own workspace is {record.workspace.as_posix()}: hold their daily there. "
                                 "Only when the PO asked for the example in this conversation, run prepare again with --example.")
            if record:
                raise ValueError('This is the example, a practice workspace, and a "daily" is for the PO\'s own work. The PO has no workspace of their own yet: '
                                 'make it now, as "Set up my own PO workspace" of the routine po-kit-help says, without asking them to say anything more. '
                                 'Only when the PO asked for the example in this conversation, run prepare again with --example.')
        return prepare(self, origin, selected, at, new, output, budget)

    def dialogue(self, phase, question, question_id, resolution, older=None):
        state = read(self.state)
        if not state or state.get("status") == "complete":
            raise ValueError("Begin an unfinished review before recording its discussion checkpoint.")
        if older:
            # The names shown to the PO can be private, and the history keeps what the review holds.
            if not read(self.workspace / OLDER_OFFERED, {}).get(older):
                raise ValueError(f"No older document of '{older}' waits for the PO's answer.")
            question, question_id = older_asked(read(self.workspace / "register/subjects" / f"{older}.json")), f"older:{older}"
        previous = state.get("dialogue", {})
        if resolution and resolution.strip() and str(previous.get("question_id")).startswith("older:"):
            resolution = "Answered. The names are left out: readiness older takes them."
        if phase == "waiting":
            if not question or not question.strip() or not question_id or not question_id.strip():
                raise ValueError("Waiting needs the exact pending question and its interactive tool ID.")
            if previous.get("phase") == "waiting" and (previous.get("question_id") != question_id or previous.get("question") != question):
                raise ValueError("Resolve the pending question before replacing it.")
            state["dialogue"] = {"phase": phase, "question": question, "question_id": question_id}
        else:
            if previous.get("phase") == "waiting" and (not resolution or not resolution.strip()):
                raise ValueError("Retain the pending question until the PO answers or explicitly defers it.")
            state["dialogue"] = {"phase": phase, "resolution": resolution}
        write(self.state, state)
        return {"review_id": state["id"], "review_status": state["status"], **state["dialogue"]}

    def prepared(self, given):
        state = read(self.state)
        coverage = read(Path(given))
        if not isinstance(coverage, list):
            raise ValueError("Coverage must be an array.")
        required = set(sources_of(read(self.workspace / "connections.json", {})))
        names = [c.get("source") for c in coverage]
        if set(names) != required or len(names) != len(required):
            raise ValueError("State every configured source exactly once, calendar included.")
        # A scope the plan skips (a search never proven, or proven unsupported) was not read.
        skipped = {s["source"] for s in Readiness(self.workspace, state["preparation_cutoff"]).plan()["scopes"]
                   if s["status"] == "skipped" and set(s["subjects"]) & set(state["scope"])}
        # A source of the collect is read once a collect of it was applied after the previous preparation's
        # cutoff or, before a first preparation, on this preparation's day, as a morning's collect is; its
        # coverage then runs no later than that collect's cutoff, the latest when several count.
        previous = state.get("previous_preparation_cutoff")
        cutoff = stamp(state["preparation_cutoff"])
        reads = list(read(self.workspace / "state/last-collect.json", {}).get("sources", {}).items())
        reads += [(s["source"], s) for s in read(self.workspace / "state/source-readiness.json", {}).get("scopes", {}).values()]
        collected = {}
        for source, r in reads:
            if not (r.get("collected_at") and r.get("cutoff")):
                continue
            at = stamp(r["collected_at"])
            if (at > stamp(previous) if previous else at.astimezone(cutoff.tzinfo).date() == cutoff.date()) and \
                    (source not in collected or stamp(r["cutoff"]) > stamp(collected[source])):
                collected[source] = r["cutoff"]
        for c in coverage:
            if c.get("status") not in ("covered", "partial", "unavailable", "unmapped", "off", "pending") or not c.get("detail"):
                raise ValueError("Coverage needs status and factual detail: the status is covered, partial, unavailable, unmapped, off or pending.")
            if c["source"] == "notes" and "inbox" in str(c["detail"]).lower():
                raise ValueError("The PO reads this detail, and does not know the folder of the notes: write it for them, as "
                                 "'No new note.' or 'Two notes read.', and say it to them in the same words.")
            if c["status"] == "covered" and c["source"] in skipped:
                raise ValueError(f"{c['source']} has a scope that was skipped: record it partial, unavailable or unmapped, never covered.")
            if c["status"] in ("covered", "partial") and not (c.get("from") and c.get("through")):
                raise ValueError(f"{c['source']} is {c['status']}: give the from and the through of what was read, two times with their offset, "
                                 f"no later than {state['preparation_cutoff']}.")
            if c["status"] in ("covered", "partial") and c["source"] in COLLECTED:
                if c["source"] not in collected:
                    raise ValueError(f"{c['source']} was not collected {'since the previous review' if previous else 'today'}: "
                                     f"run the collect for {c['source']} now, "
                                     "as the next of selectbatch says: found and read is not collected. "
                                     "Only when that cannot be done, record it pending or unavailable with the reason.")
                if stamp(c["through"]) > stamp(collected[c["source"]]):
                    raise ValueError(f"{c['source']} was collected up to {collected[c['source']]}: "
                                     "record its coverage through that cutoff, not beyond it.")
            if c["status"] in ("covered", "partial"):
                if stamp(c["from"]) > stamp(c["through"]) or stamp(c["through"]) > stamp(state["preparation_cutoff"]):
                    raise ValueError("Invalid covered interval or interval beyond preparation.")
        state.update(status="prepared", coverage=coverage)
        write(self.state, state)
        return state

    def finish(self, status, at, refs):
        state = read(self.state)
        if status == "complete" and state.get("dialogue", {}).get("phase") == "waiting":
            raise ValueError("The PO must answer or explicitly defer the pending question before closure.")
        if status == "complete" and not state["coverage"]:
            raise ValueError("Record source coverage before completing a review.")
        finished = self.now(at)
        if stamp(finished) < stamp(state["preparation_cutoff"]):
            raise ValueError("Completion precedes preparation.")
        state.update(status=status, completed_at=finished if status == "complete" else None,
                     interrupted_at=finished if status == "partial" else None,
                     outcome_refs=list(dict.fromkeys(state["outcome_refs"] + refs)))
        # Preserve the preparation revision: capture after it is still a change for the next review.
        write(self.state, state)
        return state

    def append(self, draft, expected, env):
        if digest(self.proposal) != expected:
            raise ValueError("Pending proposal changed. Retrieve it again before merging.")
        new = read(Path(draft))
        if set(new) - {"operations", "messages"} or not new.get("operations"):
            raise ValueError("Use an operations-only draft, with the messages to keep whole beside them when there are some; "
                             "collection envelopes require the collect protocol.")
        old = self.proposal.read_bytes() if self.proposal.exists() else None
        proposal = read(self.proposal, {"operations": []})
        offset = len(proposal["operations"])
        incoming = deepcopy(new["operations"])
        for n, op in enumerate(incoming, 1):
            locations = [(op.get("fields", {}), "subject")]
            if op.get("op") == "update":
                locations.append((op, "id"))
            for obj, key in locations:
                match = re.fullmatch(r"line ([1-9]\d*)", str(obj.get(key, "")))
                if match:
                    ref = int(match[1])
                    if ref >= n:
                        raise ValueError("Draft line references must name an earlier draft create.")
                    obj[key] = f"line {ref + offset}"
        proposal["operations"].extend(incoming)
        if new.get("messages"):
            given = {message.get("where") for message in new["messages"]}
            proposal["messages"] = [*(message for message in proposal.get("messages") or [] if message.get("where") not in given),
                                    *new["messages"]]
        write(self.proposal, proposal)
        try:
            preview = run(sys.executable, "-B", str(self.workspace / "tools/po.py"), "preview", env=env)
        except Exception:
            if old is None:
                self.proposal.unlink()
            else:
                self.proposal.write_bytes(old)
            raise
        return {"new_lines": list(range(offset + 1, offset + len(incoming) + 1)),
                "proposal_sha256": digest(self.proposal), "preview": preview, "applied": False}

    def calendar_window(self, at):
        local = stamp(self.now(at))
        today = local.date()
        previous = today - timedelta(days=1)
        while previous.weekday() > 4:
            previous -= timedelta(days=1)
        last = today
        for _ in range(10):
            last += timedelta(days=1)
            while last.weekday() > 4:
                last += timedelta(days=1)
        return {"from": previous.isoformat(), "to": last.isoformat(), "read_at": local.isoformat(),
                "query_start": f"{previous}T00:00:00{local.strftime('%z')[:3]}:{local.strftime('%z')[3:]}",
                "query_end_exclusive": f"{last + timedelta(days=1)}T00:00:00{local.strftime('%z')[:3]}:{local.strftime('%z')[3:]}"}


def main():
    # What it prints is UTF-8 whatever the console, what it says when it stops included; and so is
    # what a program it starts prints.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    os.environ["PYTHONIOENCODING"] = "utf-8"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="origin", default=os.getcwd())
    parser.add_argument("--subject", action="append", default=[])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("context").add_argument("--history", action="store_true")
    begin = sub.add_parser("begin")
    begin.add_argument("--at")
    begin.add_argument("--new", action="store_true")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--at")
    prepare.add_argument("--new", action="store_true")
    prepare.add_argument("--output", type=Path)
    prepare.add_argument("--budget-seconds", type=int, default=300)
    prepare.add_argument("--example", action="store_true", help="The PO asked for the example, not for a daily on their own work.")
    dialogue = sub.add_parser("dialogue")
    dialogue.add_argument("phase", choices=["ready", "discussing", "waiting"])
    dialogue.add_argument("--question")
    dialogue.add_argument("--question-id")
    dialogue.add_argument("--older", metavar="PROJECT", help="In place of the two others: the question on the older documents of this project.")
    dialogue.add_argument("--resolution", help="Actual PO answer or explicit deferral; never elapsed time.")
    sub.add_parser("prepared").add_argument("coverage")
    finish = sub.add_parser("finish")
    finish.add_argument("status", choices=["complete", "partial"])
    finish.add_argument("--at")
    finish.add_argument("--ref", action="append", default=[])
    append = sub.add_parser("append")
    append.add_argument("draft")
    append.add_argument("--expected-proposal-hash", required=True)
    sub.add_parser("calendar-window").add_argument("--at")
    args = parser.parse_args()
    follow_parent()
    helper = Review(Path(__file__).resolve().parent.parent)
    with lock(helper.workspace) as env:
        if args.command == "context":
            result = helper.context(args.origin, args.subject, args.history)
        elif args.command == "begin":
            result = helper.begin(args.origin, args.subject, args.at, args.new)
        elif args.command == "prepare":
            result = helper.prepare(args.origin, args.subject, args.at, args.new, args.output, args.budget_seconds, args.example)
        elif args.command == "dialogue":
            result = helper.dialogue(args.phase, args.question, args.question_id, args.resolution, args.older)
        elif args.command == "prepared":
            result = helper.prepared(args.coverage)
        elif args.command == "finish":
            result = helper.finish(args.status, args.at, args.ref)
        elif args.command == "append":
            result = helper.append(args.draft, args.expected_proposal_hash, env)
        else:
            result = helper.calendar_window(args.at)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileExistsError, KeyError) as error:
        sys.exit(str(error))
    except Exception as error:
        # Any other error in one line too, as the register tool says it.
        from register import crashed
        sys.exit(crashed(error))
