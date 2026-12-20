"""Fast regressions at the real meeting-scope seam; all evidence is fictional. The scope of a meeting
is checked through brief, run by the launcher on a workspace of Example Bank as the agent asks it; the
meeting contexts of the day page through the Python of the morning."""
from copy import deepcopy
import importlib.util
import json
import html
import re
import subprocess
import sys
from types import SimpleNamespace
import unittest

from helpers import KIT_ROOT, new_workspace, po, read_json, record_operation, set_proposal, subject_operation, write_json
from morning_fixture import MORNING

TOOLS = KIT_ROOT / "workspace-template" / "tools"
NOW = "2030-12-02T18:00:00+07:00"


def meeting(title="Unrelated team weekly", start="2030-12-02T16:00:00+07:00", **fields):
    return dict(start=start, end=start.replace("16:00", "17:00"), title=title,
                status="unanswered", attendees=["Team invitee"], **fields)


def scenario(name, value, notes=(), calendar=None, ask=("16:00",), **settings):
    """A meeting, the agent's notes, the calendar snapshot (the meeting alone by default), what brief is
    asked and the settings of a case."""
    return dict(name=name, meeting=value, notes=list(notes), ask=list(ask),
                calendar=calendar if calendar is not None else [value], settings=dict(banks=[], **settings))


def occurrence(identifier):
    """What brief is asked for the one occurrence a calendar identifier gives at 16:00."""
    return ("--start", "2030-12-02T16:00:00+07:00", "--meeting-id", identifier)


def scope_workspace(cls):
    """A workspace of Example Bank whose register holds:
      mobile-onboarding     now; watches Shared contact and the keyword Architecture
      branch-kiosks-pilot   next
      paper-statements      superseded, as an old register may hold it: the register tool supersedes no subject
      C-2030-001, D-2030-001  open and pending on mobile-onboarding
      C-2030-002, D-2030-002  open and pending on branch-kiosks-pilot"""
    workspace = new_workspace(SimpleNamespace(addCleanup=cls.addClassCleanup))
    connections = read_json(workspace / "connections.json")
    connections["calendar"] = {"mode": "folder", "folder": "exports/calendar"}
    write_json(workspace / "connections.json", connections)
    set_proposal(workspace, {"operations": [
        subject_operation(watch_list={"people": ["Shared contact"], "keywords": ["Architecture"]}),
        subject_operation(title="Branch kiosks pilot", horizon="next"),
        subject_operation(title="Paper statements", horizon="later"),
        record_operation("commitment", title="Send the onboarding figures", subject="line 1"),
        record_operation("commitment", title="Order the kiosks", subject="line 2"),
        record_operation("decision", title="Choose the pilot branches", subject="line 1"),
        record_operation("decision", title="Fund the kiosk maintenance", subject="line 2")]})
    run = po(workspace, "apply", "-Now", NOW)
    if run.returncode:
        raise AssertionError(f"exit code of the apply of the register, with output: {run.stdout}")
    closed = workspace / "register" / "subjects" / "paper-statements.json"
    write_json(closed, dict(read_json(closed), status="superseded"))
    subprocess.run(["git", "-C", str(workspace), "commit", "-q", "-am", "A subject superseded"], check=True)
    return workspace


def brief_scope(workspace, settings, case):
    """What brief prints of the scope of the meetings it was asked: the subjects, the commitments and
    the decisions they import, their discovery candidates, whether their subjects are unconfirmed, and
    whether the agent's notes were refused."""
    write_json(workspace / "settings.json", dict(settings, **case["settings"]))
    write_json(workspace / "state" / "calendar.json", {"read_at": NOW, "from": "2030-12-02", "to": "2030-12-13", "meetings": case["calendar"], "absences": []})
    write_json(workspace / "state" / "morning.json", {"meetings": case["notes"]})
    run = po(workspace, "brief", *case["ask"], "-Now", NOW)
    if run.returncode:
        raise AssertionError(f"exit code of brief for {case['name']}, with output: {run.stdout}")
    said = run.stdout
    return dict(subjects=sorted(s for line in re.findall("(?m)^Subjects: (.*)$", said) for s in re.findall(r"\[([^\]]+)\]", line)),
                commitments=re.findall(r"(?m)^- .*\[(C-\d{4}-\d{3})\]", said),
                decisions=re.findall(r"(?m)^- .*\[(D-\d{4}-\d{3})\]", said),
                candidates=[c for line in re.findall(r"(?m)^Subject association unconfirmed\. Discovery candidates: (.*)$", said) for c in line.split(", ") if c],
                unconfirmed="Subject association unconfirmed." in said,
                refused="Not verified: state\\morning.json." in said)


class MeetingScopeIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = scope_workspace(cls)
        settings = read_json(workspace / "settings.json")
        ebk = meeting()
        explicit = dict(start=ebk["start"], title=ebk["title"], subject_ids=["branch-kiosks-pilot"], key="Kiosks scope")
        other = meeting(id="other-event")
        native = meeting(id="selected-event")
        native_note = dict(explicit, meeting_id="selected-event")
        duplicate_native = meeting("PO review", id="collision", kind="weekly")
        duplicate_other = meeting("Unrelated team weekly", id="collision")
        cases = [scenario("default", ebk),
                 scenario("configured_words", ebk, weekly_words=["team weekly"]),
                 scenario("French", meeting("Point hebdomadaire technique")),
                 scenario("native_weekly", meeting("PO review", id="po-event"), weekly_meeting_ids=["po-event"]),
                 scenario("kind_weekly", meeting("PO review", kind="weekly")),
                 scenario("explicit", ebk, [explicit]),
                 scenario("empty_weekly", meeting(kind="weekly"), [dict(explicit, subject_ids=[])]),
                 # A shared stakeholder is only a retrieval hint, never a confirmed meeting scope.
                 scenario("discovery", dict(meeting("Architecture"), attendees=["Shared contact"])),
                 scenario("native_scope", native, [native_note], calendar=[native, other], ask=occurrence("selected-event")),
                 scenario("other_scope", other, [native_note], calendar=[native, other], ask=occurrence("other-event")),
                 scenario("ambiguous_legacy", native, [explicit], calendar=[native, other], ask=occurrence("selected-event")),
                 scenario("recurrence", meeting(start="2030-12-03T16:00:00+07:00", id="selected-event"), [native_note], ask=("2030-12-03", "16:00")),
                 scenario("duplicate_notes", ebk, [explicit, dict(explicit)]),
                 scenario("superseded", ebk, [dict(explicit, subject_ids=["paper-statements"])]),
                 # Asked at 16:00, brief gives both meetings of the one identifier: neither is an occurrence.
                 scenario("duplicate_native_weekly", duplicate_other,
                          calendar=[duplicate_native, duplicate_other], weekly_meeting_ids=["collision"]),
                 scenario("duplicate_native_note", duplicate_other,
                          [dict(start=duplicate_other["start"], title=duplicate_other["title"], meeting_id="collision", subject_ids=["branch-kiosks-pilot"])],
                          calendar=[duplicate_native, duplicate_other])]
        cls.results = {case["name"]: brief_scope(workspace, settings, case) for case in cases}

    def assert_no_portfolio(self, name):
        result = self.results[name]
        self.assertEqual([], result["subjects"], name)
        self.assertEqual([], result["commitments"], name)
        self.assertEqual([], result["decisions"], name)

    def test_generic_weekly_words_never_authorise_portfolio_scope(self):
        for name in ("default", "configured_words", "French"):
            with self.subTest(name=name):
                self.assert_no_portfolio(name)
                self.assertTrue(self.results[name]["unconfirmed"], f"{name} is taken for the PO's weekly")

    def test_native_id_and_explicit_kind_identify_the_po_weekly(self):
        for name in ("native_weekly", "kind_weekly"):
            with self.subTest(name=name):
                self.assertFalse(self.results[name]["unconfirmed"], f"{name} is not taken for the PO's weekly")
                self.assertEqual(["branch-kiosks-pilot", "mobile-onboarding"], self.results[name]["subjects"])

    def test_explicit_scope_and_explicit_empty_override_aggregation(self):
        self.assertEqual(["branch-kiosks-pilot"], self.results["explicit"]["subjects"])
        self.assertEqual(["C-2030-002"], self.results["explicit"]["commitments"])
        self.assertEqual(["D-2030-002"], self.results["explicit"]["decisions"])
        self.assert_no_portfolio("empty_weekly")

    def test_shared_people_and_keywords_are_only_discovery_candidates(self):
        self.assert_no_portfolio("discovery")
        self.assertEqual(["Mobile onboarding"], self.results["discovery"]["candidates"])

    def test_scope_uses_native_occurrence_id_when_available(self):
        self.assertEqual(["branch-kiosks-pilot"], self.results["native_scope"]["subjects"])
        self.assert_no_portfolio("other_scope")
        self.assert_no_portfolio("recurrence")

    def test_ambiguous_legacy_identity_never_selects_a_note(self):
        self.assert_no_portfolio("ambiguous_legacy")
        self.assertTrue(self.results["ambiguous_legacy"]["refused"])

    def test_duplicate_notes_and_superseded_scope_are_rejected(self):
        self.assertTrue(self.results["duplicate_notes"]["refused"])
        self.assertTrue(self.results["superseded"]["refused"])

    def test_duplicate_native_identity_cannot_authorise_scope_or_weekly(self):
        self.assert_no_portfolio("duplicate_native_weekly")
        self.assertTrue(self.results["duplicate_native_weekly"]["unconfirmed"])
        self.assert_no_portfolio("duplicate_native_note")
        self.assertTrue(self.results["duplicate_native_note"]["refused"])


def projection(value, subjects=(), basis="unconfirmed", note=None):
    return dict(meeting={k: value[k] for k in ("start", "end", "title", "id") if k in value},
                scope_basis=basis, subject_ids=list(subjects), note=note, weekly_links="")


class MeetingProjectionIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = MORNING / "meetings.py"
        spec = importlib.util.spec_from_file_location("morning_meeting_contexts", path)
        cls.module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.module
        spec.loader.exec_module(cls.module)
        sys.path.insert(0, str(path.parent))
        model_spec = importlib.util.spec_from_file_location("morning_plan_isolation", path.parent / "model.py")
        cls.model = importlib.util.module_from_spec(model_spec)
        model_spec.loader.exec_module(cls.model)
        render_spec = importlib.util.spec_from_file_location("morning_render_isolation", path.parent / "render.py")
        cls.render = importlib.util.module_from_spec(render_spec)
        render_spec.loader.exec_module(cls.render)

    def setUp(self):
        self.known = {
            "loan": dict(type="subject", id="loan", title="Fictional loan", status="active", horizon="now"),
            "assistant": dict(type="subject", id="assistant", title="Fictional assistant", status="active", horizon="next"),
            "C-1": dict(type="commitment", id="C-1", title="Loan input", subject="loan", status="open", owner="Shared contact"),
            "C-2": dict(type="commitment", id="C-2", title="assistant input", subject="assistant", status="open", owner="the PO"),
            "D-1": dict(type="decision", id="D-1", title="Loan decision", subject="loan", status="pending"),
            "D-2": dict(type="decision", id="D-2", title="assistant decision", subject="assistant", status="pending"),
        }
        self.a = meeting("Fictional A", id="A")
        self.b = meeting("Fictional B", id="B", start="2030-12-02T17:00:00+07:00")
        self.b["end"] = "2030-12-02T18:00:00+07:00"
        self.a["attendees"] = ["Invitee A"]
        self.b["attendees"] = ["Invitee B"]

    def brief(self, value, subject):
        note = dict(start=value["start"], title=value["title"], meeting_id=value["id"],
                    subject_ids=[subject], key=f"{subject} only", lacks={})
        return projection(value, [subject], "explicit", note)

    def contexts(self, values=None, briefs=None, **fields):
        context = dict(version=2, date="2030-12-02", now="2030-12-02T18:00:00+07:00",
                       meetings=[self.a, self.b] if values is None else values,
                       meeting_briefs=[self.brief(self.a, "loan"), self.brief(self.b, "assistant")] if briefs is None else briefs,
                       **fields)
        return self.module.MeetingContexts(context, self.known, dict(weekly_meeting_ids=[]))

    def block(self, value, **fields):
        return dict(kind="meeting", calendar_key=f'{value["start"]}|{value["title"]}',
                    start=value["start"][11:16], end=value["end"][11:16], **fields)

    def test_reordered_calendar_and_brief_arrays_do_not_reassign_content(self):
        for values, briefs in (([self.a, self.b], [self.brief(self.b, "assistant"), self.brief(self.a, "loan")]),
                               ([self.b, self.a], [self.brief(self.a, "loan"), self.brief(self.b, "assistant")])):
            with self.subTest(order=[m["id"] for m in values]):
                resolved = self.contexts(values, briefs).for_block(self.block(self.a))
                self.assertEqual(["Invitee A"], resolved.meeting["attendees"])
                self.assertEqual(["loan"], resolved.subject_ids)
                self.assertEqual(["C-1"], [r["id"] for r in resolved.commitments])
                self.assertEqual(["D-1"], [r["id"] for r in resolved.decisions])

    def test_missing_brief_never_borrows_the_next_meeting(self):
        self.assertIsNone(self.contexts(briefs=[self.brief(self.b, "assistant")]).for_block(self.block(self.a)))

    def test_duplicate_brief_and_duplicate_occurrence_are_unusable(self):
        brief = self.brief(self.a, "loan")
        self.assertIsNone(self.contexts(briefs=[brief, deepcopy(brief)]).for_block(self.block(self.a)))
        self.assertIsNone(self.contexts(values=[self.a, deepcopy(self.a)]).for_block(self.block(self.a)))

    def test_identical_titles_and_times_need_a_native_identifier(self):
        other = dict(self.a, id="other", attendees=["Other invitee"])
        contexts = self.contexts(values=[self.a, other], briefs=[self.brief(self.a, "loan"), self.brief(other, "assistant")])
        self.assertIsNone(contexts.for_block(self.block(self.a)))
        resolved = contexts.for_block(self.block(self.a, calendar_id="other"))
        self.assertEqual(["assistant"], resolved.subject_ids)
        self.assertEqual(["Other invitee"], resolved.meeting["attendees"])

    def test_scope_cannot_cross_occurrences_or_renamed_events(self):
        for wrong in (dict(self.a, start="2030-12-03T16:00:00+07:00", end="2030-12-03T17:00:00+07:00"), dict(self.a, title="Renamed A")):
            with self.subTest(wrong=wrong["title"]):
                self.assertIsNone(self.contexts(briefs=[self.brief(wrong, "loan")]).for_block(self.block(self.a)))

    def test_changed_calendar_duration_does_not_fill_an_old_plan_block(self):
        changed = dict(self.a, end="2030-12-02T16:30:00+07:00")
        contexts = self.contexts(values=[changed], briefs=[self.brief(changed, "loan")])
        self.assertIsNone(contexts.for_block(self.block(self.a)))

    def test_legacy_identity_is_usable_when_unique(self):
        value = dict(self.a); value.pop("id")
        note = dict(start=value["start"], title=value["title"], subject_ids=["loan"], key="Legacy")
        resolved = self.contexts(values=[value], briefs=[projection(value, ["loan"], "explicit", note)]).for_block(self.block(value))
        self.assertEqual(["loan"], resolved.subject_ids)

    def test_unknown_scope_is_empty_even_with_shared_invitees(self):
        value = dict(self.a, attendees=["Shared contact"])
        resolved = self.contexts(values=[value], briefs=[projection(value)]).for_block(self.block(value))
        self.assertEqual([], resolved.subject_ids)
        self.assertEqual([], resolved.commitments)
        self.assertEqual([], resolved.decisions)
        self.assertEqual(["Shared contact"], resolved.meeting["attendees"])

    def test_renderer_independently_rejects_generic_weekly_aggregation(self):
        value = dict(self.a, title="Another team's weekly")
        with self.assertRaisesRegex(ValueError, "weekly"):
            self.contexts(values=[value], briefs=[projection(value, ["loan", "assistant"], "weekly")])

    def test_unknown_scope_keeps_only_exact_agreed_preparation_references(self):
        resolved = self.contexts(values=[self.a], briefs=[projection(self.a)]).for_block(self.block(self.a))
        self.assertEqual([], resolved.commitments)
        self.assertEqual(["C-2"], [r["id"] for r in resolved.agreed_preparation([self.known["C-2"]])])
        confirmed = self.contexts().for_block(self.block(self.a))
        self.assertEqual(["C-1"], [r["id"] for r in confirmed.agreed_preparation([self.known["C-1"], self.known["C-2"]])])

    def test_invalid_scope_and_note_owner_cannot_reach_the_page(self):
        invalid = [projection(self.a, ["loan"], "unconfirmed"),
                   projection(self.a, ["assistant"], "explicit", self.brief(self.a, "loan")["note"]),
                   projection(self.a, ["missing"], "explicit", dict(self.brief(self.a, "loan")["note"], subject_ids=["missing"])),
                   projection(self.a, ["loan"], "explicit", dict(self.brief(self.a, "loan")["note"], meeting_id="B"))]
        for brief in invalid:
            with self.subTest(brief=brief["scope_basis"]):
                with self.assertRaises(ValueError):
                    self.contexts(values=[self.a], briefs=[brief])

    def test_old_positional_context_format_is_refused(self):
        with self.assertRaises(ValueError):
            self.module.MeetingContexts(dict(version=1, meetings=[self.a]), self.known, {})

    def test_occurrence_key_normalises_offsets_without_losing_100ns_precision(self):
        key = self.module.occurrence_key
        self.assertEqual(key("2030-12-02T16:00:00.1234000+07:00", "A"), key("2030-12-02T09:00:00.1234Z", "A"))
        self.assertNotEqual(key("2030-12-02T16:00:00.1234001+07:00", "A"), key("2030-12-02T16:00:00.1234000+07:00", "A"))
        self.assertNotEqual(key(self.a["start"], "A|B"), key(self.a["start"], "A"))

    def test_agreed_plan_requires_unique_occurrence_or_native_calendar_id(self):
        other = dict(self.a, id="other")
        settings = dict(working_hours=[dict(**{"from": "10:00", "to": "12:00"}), dict(**{"from": "13:00", "to": "18:00"})])
        calendar = dict(read_at="2030-12-02T10:00:00+07:00", meetings=[self.a, other])
        planned = dict(self.block(self.a), id="meeting", title=self.a["title"], completion="none", record_ids=[])
        candidate = dict(date="2030-12-02", start="09:00", end="19:00", blocks=[
            dict(id="lunch", kind="break", title="Lunch", start="12:00", end="13:00", completion="none", record_ids=[]),
            planned,
            dict(id="buffer", kind="buffer", title="Buffer", start="18:00", end="19:00", completion="none", record_ids=[])])
        with self.assertRaisesRegex(ValueError, "calendar meeting"):
            self.model.validate_plan(candidate, self.known, candidate["date"], calendar, settings)
        planned["calendar_id"] = "A"
        checked = self.model.validate_plan(candidate, self.known, candidate["date"], calendar, settings)
        self.assertEqual("A", checked["blocks"][1]["calendar_id"])

    def test_copied_preparation_requests_retain_exact_occurrence_identity(self):
        other = dict(self.a, id="other", attendees=["Other invitee"])
        contexts = self.contexts(values=[self.a, other], briefs=[self.brief(self.a, "loan"), self.brief(other, "assistant")])
        words = json.loads((TOOLS / "labels/en.json").read_text(encoding="utf-8-sig"))["morning"]["meetings"]
        labels = json.loads((MORNING / "labels.json").read_text(encoding="utf-8-sig"))["en"]
        requests = []
        for value in (self.a, other):
            resolved = contexts.for_block(self.block(value, calendar_id=value["id"]))
            panel = self.render.meeting_brief_html(resolved, words, labels, "2030-12-02")
            request = html.unescape(re.search(r'data-ask="([^"]+)"', panel)[1])
            self.assertIn(value["start"], request)
            self.assertIn(f'"meeting_id": "{value["id"]}"', request)
            requests.append(request)
        self.assertNotEqual(*requests)


if __name__ == "__main__":
    unittest.main()
