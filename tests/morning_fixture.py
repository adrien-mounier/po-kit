"""The fictional workspace of the day page's tests: two subjects, five commitments, a calendar of
two meetings and a day plan, in the kit's own workspace. Every source is off or a file."""
import json
import subprocess
import sys

from helpers import KIT_ROOT, new_workspace

# The tests import the day page's tools from the template: leave no bytecode in it for installs.
sys.dont_write_bytecode = True
MORNING = KIT_ROOT / "workspace-template" / "tools" / "morning"
if str(MORNING) not in sys.path:
    sys.path.insert(0, str(MORNING))

NOW = "2026-11-25T10:50:00+07:00"
SUBJECT = "sample-credit-service"
OTHER = "document-assistant"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def operation(kind, title, **fields):
    """One line of a proposal that creates a record, from a fictional conversation."""
    values = dict(title=title, subject=SUBJECT, date_of_fact="2026-11-17", evidence_level="reported",
                  source={"where": "fixture conversation", "read_on": "2026-11-17"})
    if kind == "subject":
        values.pop("subject")
        values.pop("date_of_fact")
        values.update(kind="product", horizon="later", clearance="pending")
    if kind == "decision":
        values["status"] = "pending"
    values.update(fields)
    return dict(op="create", type=kind, interpreted=True, fields=values)


def register(ws, *args, success=True, now=NOW):
    """Runs the register tool of the workspace directly, as the tests of the kit do."""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(ws / "tools/register.ps1"), *map(str, args), "-Now", now],
                            capture_output=True, encoding="utf-8", errors="replace")
    if (result.returncode == 0) != success:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout + result.stderr


class Fixture:
    def __init__(self, test):
        self.ws = new_workspace(test)
        self.root = self.ws.parent
        settings = json.loads((self.ws / "settings.json").read_text(encoding="utf-8"))
        settings.update(timezone="SE Asia Standard Time")
        write(self.ws / "settings.json", settings)
        connections = json.loads((self.ws / "connections.json").read_text(encoding="utf-8"))
        connections["calendar"] = {"mode": "file"}
        write(self.ws / "connections.json", connections)
        self.git("add", "-A")
        self.git("commit", "-qm", "Fixture settings")
        self.proposal(operations=[operation("subject", "Sample credit service", notes="Fictional subject."),
                                  operation("subject", "Document assistant", notes="Fictional subject.")])
        self.reg("apply")
        self.proposal(operations=[
            operation("commitment", "Provide the dataset", owner="Alex", owed_to="the PO", date_of_fact="2026-11-25", due_date="2026-11-25"),
            operation("commitment", "Confirm test scope", owner="the PO", owed_to="Architecture lead", date_of_fact="2026-11-25", due_date="2026-11-25"),
            operation("commitment", "Prepare the steering deck", owner="the PO", date_of_fact="2026-11-25", due_date="2026-11-27"),
            operation("commitment", "Prepare hosting cost input", owner="the PO", date_of_fact="2026-11-25"),
            operation("commitment", "Prepare capacity input", owner="the PO", date_of_fact="2026-11-25")])
        self.reg("apply")
        self.calendar = {"read_at": "2026-11-25T09:30:00+07:00", "from": "2026-11-24", "to": "2026-12-09",
                         "meetings": [{"start": "2026-11-25T11:00:00+07:00", "end": "2026-11-25T12:00:00+07:00", "title": "Architecture review", "status": "accepted", "attendees": ["Alex", "Pat"]},
                                      {"start": "2026-11-25T14:00:00+07:00", "end": "2026-11-25T14:45:00+07:00", "title": "Weekly PO review", "status": "accepted", "attendees": ["Pat"]}], "absences": []}
        write(self.ws / "state/calendar.json", self.calendar)
        write(self.ws / "state/morning.json", {"meetings": [], "messages": [{"text": "Which scope should we use?", "source": "mail", "from": "Alex", "where": "fixture mailbox", "sent": "2026-11-25T09:00:00+07:00"}],
                                               "progress": {}, "first": []})
        write(self.ws / "state/questions.json", {"questions": []})
        write(self.ws / "state/backlog-alerts.json", {"contradictions": [], "duplicates": [], "not_ready": [], "stale": []})
        self.git("add", "-A")
        self.git("commit", "-qm", "Synthetic daily evidence")
        self.plan_file = self.root / "synthetic-plan.json"
        self.plan = plan()
        write(self.plan_file, self.plan)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.ws), *args], check=True, capture_output=True,
                              encoding="utf-8", errors="replace").stdout.strip()

    def proposal(self, **value):
        write(self.ws / "state/proposal.json", value)

    def reg(self, *args, success=True, now=NOW):
        return register(self.ws, *args, success=success, now=now)

    def launch(self, *args, success=True, at=NOW):
        """Runs a command through the workspace's launcher, as the agent does."""
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(self.ws / "tools/po.ps1"), *map(str, args), "-Now", at]
        result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
        if success and result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        if not success and not result.returncode:
            raise AssertionError("Expected a failed fixture operation: " + result.stdout)
        return result

    def show(self):
        return json.loads(self.launch("dayplan", "show").stdout)

    def agree(self, path=None, at=NOW):
        path = path or self.plan_file
        shown = json.loads(self.launch("dayplan", "preview", path, at=at).stdout)
        return self.launch("dayplan", "agree", path, "--candidate", shown["candidate_hash"],
                           "--expected-plan", shown["expected_plan"], "--source", "Fixture PO acceptance, 25 November", at=at)

    def progress(self, *events, success=True):
        given = self.show()
        path = self.root / "synthetic-outcomes.json"
        write(path, {"events": list(events)})
        return self.launch("dayplan", "progress", path, "--expected-plan", given["plan_hash"],
                           "--expected-progress", given["progress_hash"], success=success)

    def complete(self, record_id, *options, success=True):
        """The PO says a commitment is done: a proposal, applied through the launcher, which writes
        the page again once the save is verified."""
        self.proposal(operations=[dict(op="update", id=record_id, interpreted=False,
                                       source={"where": "Explicit fixture outcome", "read_on": "2026-11-25"},
                                       fields={"status": "done", "notes": "The complete fixture deliverable was provided."})])
        return self.launch("apply", *options, success=success)


def event(block="chase", status="done", identifier="fixture-chase-1"):
    return {"event_id": identifier, "block_id": block, "status": status,
            "note": "Follow-up sent; the dataset is still awaited." if block == "chase" else "The deck draft has been started; the deck is not complete.",
            "source": "Explicit fixture conversation, 25 November", "at": "2026-11-25T10:20:00+07:00"}


def plan():
    def task(identifier, start, end, title, refs, completion, success):
        return {"id": identifier, "kind": "task", "start": start, "end": end, "title": title,
                "record_ids": refs, "completion": completion, "success": success}
    return {"date": "2026-11-25", "start": "10:00", "end": "18:00", "blocks": [
        task("chase", "10:00", "10:15", "Chase the missing dataset", ["C-2026-001"], "activity", "Send the agreed follow-up, keeping the incoming dataset open."),
        task("scope", "10:15", "10:45", "Confirm test scope", ["C-2026-002"], "records", "The complete test-scope commitment is fulfilled."),
        {"id": "buffer-am", "kind": "buffer", "start": "10:45", "end": "11:00", "title": "Buffer before architecture review", "why": "Leave room for overrun and preparation.", "completion": "none"},
        {"id": "architecture", "kind": "meeting", "start": "11:00", "end": "12:00", "title": "Architecture review", "calendar_key": "2026-11-25T11:00:00+07:00|Architecture review", "record_ids": ["C-2026-001", "C-2026-002", "C-2026-004"], "completion": "none"},
        {"id": "lunch", "kind": "break", "start": "12:00", "end": "13:00", "title": "Lunch", "completion": "none"},
        task("inputs", "13:00", "14:00", "Prepare the two decision inputs", ["C-2026-004", "C-2026-005"], "records", "Both hosting-cost and capacity inputs are ready."),
        {"id": "weekly", "kind": "meeting", "start": "14:00", "end": "14:45", "title": "Weekly PO review", "calendar_key": "2026-11-25T14:00:00+07:00|Weekly PO review", "completion": "none"},
        {"id": "buffer-pm", "kind": "buffer", "start": "14:45", "end": "15:00", "title": "Buffer after the weekly review", "completion": "none"},
        task("deck", "15:00", "16:30", "Start the steering deck", ["C-2026-003"], "activity", "Draft the decision narrative; the complete deck remains open."),
        task("close-day", "17:00", "18:00", "Prepare tomorrow's follow-through", [], "activity", "Review captured outcomes and agree tomorrow's next useful steps.")
    ]}
