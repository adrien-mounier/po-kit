"""The day page from the register: the day plan agreed and kept, progress captured on its blocks,
the page written around it, and its header on review coverage. The plan's model is tested on its
own; the rest runs the register tool, through the launcher, on the fictional workspace of
tests/morning_fixture.py."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from helpers import KIT_ROOT
from morning_fixture import NOW, Fixture, event, operation, plan, write
import model
import render
import runtime


class PlanModel(unittest.TestCase):
    def test_protected_margins_reject_routine_work_and_allow_dated_exception(self):
        settings = {"protected_hours": [{"from": "09:00", "to": "10:00", "purpose": "arrival"},
                                        {"from": "18:00", "to": "19:00", "purpose": "overflow"}]}
        write(self.ws / "settings.json", settings)
        for start, end in (("09:00", "09:30"), ("09:30", "10:00"), ("09:45", "10:15"), ("18:00", "18:30")):
            candidate = deepcopy(self.given)
            candidate.update(start="09:00", end="19:00")
            block = deepcopy(candidate["blocks"][0])
            block.update(id="margin-task", start=start, end=end)
            candidate["blocks"] = sorted([b for b in candidate["blocks"] if b["start"] >= end or b["end"] <= start] + [block], key=lambda b: b["start"])
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, "explicit PO exception"):
                model.preview(self.ws, candidate, NOW)
            block["protected_time_exception"] = "PO emergency authorization, 2026-11-25 fixture conversation."
            self.assertEqual(model.preview(self.ws, candidate, NOW)["candidate"]["blocks"][candidate["blocks"].index(block)]["protected_time_exception"], block["protected_time_exception"])
        self.assertIsNotNone(model.preview(self.ws, self.given, NOW)["candidate_hash"])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="morning-model-")
        self.addCleanup(self.temp.cleanup)
        self.ws = Path(self.temp.name)
        (self.ws / "register/commitments").mkdir(parents=True)
        (self.ws / "state").mkdir()
        (self.ws / "views").mkdir()
        write(self.ws / "settings.json", {})
        for index in range(1, 6):
            write(self.ws / f"register/commitments/C-2026-{index:03}.json", {
                "id": f"C-2026-{index:03}", "title": f"Fixture work {index}", "type": "commitment",
                "owner": "Alex" if index == 1 else "the PO", "owed_to": "the PO" if index == 1 else "",
                "status": "open"})
        self.calendar = {"read_at": NOW, "meetings": [{"start": "2026-11-25T11:00:00+07:00", "end": "2026-11-25T12:00:00+07:00", "title": "Architecture review"},
                                                    {"start": "2026-11-25T14:00:00+07:00", "end": "2026-11-25T14:45:00+07:00", "title": "Weekly PO review"}]}
        write(self.ws / "state/calendar.json", self.calendar)
        for args in [("init", "-q"), ("config", "user.name", "Fixture"), ("config", "user.email", "tests@example.com"), ("add", "."), ("commit", "-qm", "Synthetic base")]:
            model.git(self.ws, *args)
        self.given = plan()

    def agree(self, candidate=None):
        candidate = candidate or self.given
        shown = model.preview(self.ws, candidate, NOW)
        return model.agree(self.ws, candidate, shown["candidate_hash"], shown["expected_plan"], "Dated fixture PO agreement", NOW)

    def capture(self, *events):
        return model.capture_progress(self.ws, {"events": list(events)}, model.file_digest(self.ws / model.PLAN), model.file_digest(self.ws / model.PROGRESS), NOW)

    def test_overlap_missing_reference_incoming_full_scope_and_stale_meeting_are_rejected(self):
        variations = []
        bad = deepcopy(self.given); bad["blocks"][1]["start"] = "10:10"; variations.append(bad)
        bad = deepcopy(self.given); bad["blocks"][0]["record_ids"] = ["missing"]; variations.append(bad)
        bad = deepcopy(self.given); bad["blocks"][0]["completion"] = "records"; variations.append(bad)
        bad = deepcopy(self.given); bad["blocks"][3]["start"] = "11:15"; variations.append(bad)
        bad = deepcopy(self.given); bad["blocks"] = [b for b in bad["blocks"] if b["kind"] != "buffer"]; variations.append(bad)
        for candidate in variations:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                model.preview(self.ws, candidate, NOW)
        self.assertFalse((self.ws / model.PLAN).exists())

    def test_only_a_meeting_is_marked_skipped_and_only_a_skipped_meeting_may_overlap(self):
        # #58: the PO attends something else in the time of a meeting of the calendar.
        def variant(block_id, **fields):
            candidate = deepcopy(self.given)
            next(b for b in candidate["blocks"] if b["id"] == block_id).update(fields)
            return candidate
        skipped = variant("architecture", skipped=True)
        skipped["blocks"][2].update(end="11:30")  # the buffer runs into the meeting skipped
        self.assertIs(True, model.preview(self.ws, skipped, NOW)["candidate"]["blocks"][3]["skipped"])
        for candidate in (variant("chase", skipped=True), variant("lunch", skipped=True), variant("architecture", skipped=False),
                          variant("buffer-am", end="11:30")):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                model.preview(self.ws, candidate, NOW)

    def test_preview_does_not_agree_and_optimistic_conflict_does_not_overwrite(self):
        before = model.git(self.ws, "rev-parse", "HEAD")
        shown = model.preview(self.ws, self.given, NOW)
        self.assertFalse((self.ws / model.PLAN).exists())
        with self.assertRaisesRegex(ValueError, "changed"):
            model.agree(self.ws, self.given, "wrong", shown["expected_plan"], "Fixture", NOW)
        self.assertEqual(model.git(self.ws, "rev-parse", "HEAD"), before)

    def test_chase_done_and_deck_started_preserve_obligations_times_and_actual_effort(self):
        self.agree()
        before = model.file_digest(self.ws / model.PLAN)
        self.capture(event(), event("deck", "in_progress", "fixture-deck-1"))
        known = model.records(self.ws)
        saved = model.read(self.ws / model.PLAN)
        progress = model.read(self.ws / model.PROGRESS)
        self.assertEqual(model.block_state(saved["blocks"][0], known, progress, saved["date"])["status"], "done")
        self.assertEqual(model.block_state(saved["blocks"][8], known, progress, saved["date"])["status"], "in_progress")
        self.assertEqual(known["C-2026-001"]["status"], "open")
        self.assertEqual(known["C-2026-003"]["status"], "open")
        self.assertEqual(model.file_digest(self.ws / model.PLAN), before)
        self.assertTrue(all("real_effort" not in r for r in known.values()))

    def test_repeated_events_are_idempotent_and_conflicting_ids_fail(self):
        self.agree(); self.capture(event())
        before = model.git(self.ws, "rev-parse", "HEAD")
        self.assertTrue(self.capture(event())["unchanged"])
        self.assertEqual(model.git(self.ws, "rev-parse", "HEAD"), before)
        with self.assertRaisesRegex(ValueError, "different evidence"):
            self.capture(event(status="blocked"))

    def test_bundle_partial_and_retired_record_never_become_done(self):
        self.agree()
        saved = model.read(self.ws / model.PLAN)
        known = model.records(self.ws)
        known["C-2026-004"]["status"] = "done"
        result = model.block_state(saved["blocks"][5], known, {}, saved["date"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["remaining"], ["C-2026-005"])
        known["C-2026-005"]["status"] = "dropped"
        self.assertEqual(model.block_state(saved["blocks"][5], known, {}, saved["date"])["status"], "needs_review")

    def test_scoped_save_preserves_foreign_index_and_unrelated_proposal(self):
        write(self.ws / "state/proposal.json", {"operations": [{"held": "unrelated"}]})
        proposal = (self.ws / "state/proposal.json").read_bytes()
        (self.ws / "unrelated.txt").write_text("Other session work")
        model.git(self.ws, "add", "unrelated.txt")
        self.agree()
        self.assertEqual(model.git(self.ws, "diff", "--cached", "--name-only"), "unrelated.txt")
        self.assertEqual((self.ws / "state/proposal.json").read_bytes(), proposal)
        self.assertEqual(model.git(self.ws, "show", "--pretty=", "--name-only", "HEAD").splitlines()[0], "state/day-plan-history/2026-11-25/" + model.read(self.ws / model.PLAN)["revision"] + ".json")

    def test_replan_requires_preview_and_keeps_only_matching_activity_scope(self):
        self.agree(); self.capture(event())
        moved = deepcopy(self.given)
        moved["blocks"][0]["end"] = "10:10"
        moved["blocks"][1]["start"] = "10:10"
        self.agree(moved)
        saved = model.read(self.ws / model.PLAN)
        self.assertEqual(model.block_state(saved["blocks"][0], model.records(self.ws), model.read(self.ws / model.PROGRESS), saved["date"])["status"], "done")
        changed = deepcopy(moved); changed["blocks"][0]["success"] = "Obtain the actual dataset."
        shown = model.preview(self.ws, changed, NOW)
        self.assertEqual(shown["changed_scope_ids"], ["chase"])
        self.agree(changed)
        saved = model.read(self.ws / model.PLAN)
        self.assertEqual(model.block_state(saved["blocks"][0], model.records(self.ws), model.read(self.ws / model.PROGRESS), saved["date"])["status"], "open")

    def test_failed_save_changed_commit_and_dirty_partial_state_have_distinct_receipts(self):
        receipt = model.begin_update(self.ws, "fixture")
        self.assertEqual(model.finish_update(self.ws, receipt["id"], 1)["phase"], "failed")
        status = model.current_status(self.ws)
        self.assertIsNone(status["saved_at"], "A failed attempt must not acquire a Saved timestamp.")
        self.assertTrue(status["operation_at"])
        receipt = model.begin_update(self.ws, "fixture")
        self.agree()
        result = model.finish_update(self.ws, receipt["id"], 1)
        self.assertEqual(result["phase"], "saved")
        self.assertTrue(model.read(self.ws / model.RECEIPT)["followup_failed"])
        receipt = model.begin_update(self.ws, "fixture")
        value = model.read(self.ws / model.PLAN); value["source"] = "Uncommitted partial write"
        write(self.ws / model.PLAN, value)
        self.assertEqual(model.finish_update(self.ws, receipt["id"], 1)["phase"], "verify")

    def test_expired_saving_and_atomic_failure_preserve_honest_state(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat()
        model.begin_update(self.ws, "fixture", old)
        self.assertEqual(model.current_status(self.ws)["phase"], "verify")
        path = self.ws / "views/morning.html"
        path.write_text("Old complete page")
        with patch.object(model.os, "replace", side_effect=OSError("Injected atomic publish failure")), self.assertRaises(OSError):
            model.atomic_bytes(path, b"New complete page")
        self.assertEqual(path.read_text(), "Old complete page")
        self.assertFalse(list(path.parent.glob(".*.tmp")))

    def test_a_plan_kept_agreed_when_the_calendar_and_the_register_change(self):
        # New: the agreed blocks and their identifiers stay as they are when their inputs change,
        # and only a new proposal agreed replaces them.
        self.agree()
        before = (self.ws / model.PLAN).read_bytes()
        calendar = deepcopy(self.calendar)
        calendar["meetings"][0]["start"] = "2026-11-25T11:30:00+07:00"
        write(self.ws / "state/calendar.json", calendar)
        record = model.read(self.ws / "register/commitments/C-2026-002.json")
        record["status"] = "done"
        write(self.ws / "register/commitments/C-2026-002.json", record)
        model.git(self.ws, "commit", "-qam", "The calendar and the register change")
        saved = model.read(self.ws / model.PLAN)
        self.assertEqual(before, (self.ws / model.PLAN).read_bytes())
        self.assertEqual([b["id"] for b in self.given["blocks"]], [b["id"] for b in saved["blocks"]])
        self.assertEqual("done", model.block_state(saved["blocks"][1], model.records(self.ws), {}, saved["date"])["status"])
        # A proposal is only a preview: nothing is replaced until the PO agrees it.
        proposal = deepcopy(self.given)
        proposal["blocks"] = [b for b in proposal["blocks"] if b["kind"] != "meeting" or b["id"] != "architecture"]
        model.preview(self.ws, proposal, NOW)
        self.assertEqual(before, (self.ws / model.PLAN).read_bytes())
        self.agree(proposal)
        self.assertNotIn("architecture", [b["id"] for b in model.read(self.ws / model.PLAN)["blocks"]])


class KitIntegration(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture(self)
        self.ws = self.fixture.ws

    def page(self):
        return (self.ws / "views/morning.html").read_text(encoding="utf-8")

    def test_visual_day_protects_margins_preserves_agreement_and_shows_calendar_conflict(self):
        f = self.fixture
        settings = model.read(self.ws / "settings.json")
        settings.update(day_display={"from": "09:00", "to": "19:00"},
                        working_hours=[{"from": "10:00", "to": "12:00"}, {"from": "13:00", "to": "18:00"}],
                        protected_hours=[{"from": "09:00", "to": "10:00", "purpose": "arrival"},
                                         {"from": "18:00", "to": "19:00", "purpose": "overflow"}])
        write(self.ws / "settings.json", settings)
        f.agree()
        before = (self.ws / model.PLAN).read_bytes()
        proposal = model.file_digest(self.ws / "state/proposal.json")
        for language, arrival, overflow in (("en", "Reserved time", "Reserved time"), ("fr", "Créneau réservé", "Créneau réservé")):
            f.launch("morning", language)
            page = self.page()
            self.assertIn("09:00–19:00", page)
            self.assertIn(arrival, page)
            self.assertIn(overflow, page)
            self.assertIn('class="stop k-buffer', page)
            self.assertIn('data-start="09:00" data-end="10:00"', page)
            self.assertIn('data-start="18:00" data-end="19:00"', page)
            self.assertEqual((self.ws / model.PLAN).read_bytes(), before)
            self.assertEqual(model.file_digest(self.ws / "state/proposal.json"), proposal)
        calendar = deepcopy(f.calendar)
        calendar["meetings"].insert(0, {"start": "2026-11-26T09:30:00+07:00", "end": "2026-11-26T10:00:00+07:00", "title": "Early invitation", "attendees": [], "status": "accepted"})
        calendar["read_at"] = "2026-11-26T09:00:00+07:00"
        write(self.ws / "state/calendar.json", calendar)
        f.launch("morning", "en", at="2026-11-26T10:00:00+07:00")
        page = self.page()
        self.assertIn("Early invitation", page)
        self.assertIn("overlaps protected time", page)
        self.assertEqual((self.ws / model.PLAN).read_bytes(), before)

    def test_capture_path_activity_full_commitment_bundle_language_and_reinstall(self):
        f = self.fixture
        f.agree()
        before = (self.ws / model.PLAN).read_bytes()
        f.progress(event(), event("deck", "in_progress", "fixture-deck-1"))
        self.assertEqual(model.records(self.ws)["C-2026-001"]["status"], "open")
        self.assertEqual(model.records(self.ws)["C-2026-003"]["status"], "open")
        f.complete("C-2026-002")
        page = self.page()
        self.assertIn('class="stop k-task is-done" data-block="scope"', page)
        parsed = render.Sections(); parsed.feed(page)
        self.assertNotIn("C-2026-002", parsed.sections["owe"])
        self.assertIn('href="#source-limits-owe"', parsed.sections["owe"])
        self.assertNotIn("Mail: off", parsed.sections["owe"])
        self.assertIn("Mail: off", parsed.sections["source-limits-owe"])
        meeting = re.search(r'<article[^>]*id="detail-architecture".*?</article>', page, re.S)[0]
        self.assertIn("C-2026-002", meeting)
        self.assertIn('class="state-done">Done</strong>', meeting)
        self.assertIn("C-2026-001", meeting)
        self.assertIn('class="state-open">Still open</strong>', meeting)
        f.complete("C-2026-004")
        self.assertIn("Partly done", self.page())
        self.assertEqual((self.ws / model.PLAN).read_bytes(), before)
        f.launch("morning", "fr")
        self.assertIn("Condition de fin", self.page())
        # A reinstall of the kit leaves the PO's plan, progress and settings as they are.
        owned = {name: (self.ws / name).read_bytes() for name in (model.PLAN, model.PROGRESS, "settings.json")}
        skills = self.ws.parent / "skills"
        env = dict(os.environ, GIT_AUTHOR_NAME="PO Kit tests", GIT_COMMITTER_NAME="PO Kit tests",
                   GIT_AUTHOR_EMAIL="tests@example.com", GIT_COMMITTER_EMAIL="tests@example.com")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-File", str(KIT_ROOT / "install.ps1"), "-Workspace", str(self.ws), "-SkillsFolder", str(skills)],
                                capture_output=True, encoding="utf-8", errors="replace", env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(all((self.ws / name).read_bytes() == contents for name, contents in owned.items()))
        f.launch("morning")
        self.assertIn('class="stop k-task is-done" data-block="scope"', self.page())
        self.assertIn("dayplan", (skills / "po-kit-day-plan.md").read_text(encoding="utf-8"))

    def test_stale_calendar_previous_day_and_unrelated_proposal_remain_explicit(self):
        f = self.fixture; f.agree()
        f.proposal(operations=[operation("decision", "Held fixture recommendation")])
        proposal = (self.ws / "state/proposal.json").read_bytes()
        f.progress(event())
        self.assertEqual((self.ws / "state/proposal.json").read_bytes(), proposal)
        f.launch("morning", at="2026-11-26T10:00:00+07:00")
        page = self.page()
        self.assertIn("No agreed plan for today", page)
        self.assertNotIn('data-block="architecture"', page)
        self.assertNotIn('data-block="chase"', page)
        self.assertIn("previous day's plan", page)
        self.assertEqual((self.ws / "state/proposal.json").read_bytes(), proposal)

    def test_a_day_off_says_so_in_place_of_the_thread(self):
        # The design handoff of #43, user story 39: one sentence takes the place of the thread.
        f = self.fixture
        calendar = deepcopy(f.calendar)
        calendar["absences"] = [{"date": "2026-11-25", "title": "Leave"}]
        write(self.ws / "state/calendar.json", calendar)
        def thread():
            return unescape(re.search(r'<ol class="thread[^>]*id="day-thread".*?</ol>', self.page(), re.S)[0])
        for language, heading, sentence in (
                ("en", "Day off", "Your calendar says you are away today. What is pending is in the second view."),
                ("fr", "Jour d’absence", "Votre calendrier indique une absence aujourd’hui. Ce qui est en attente est dans la seconde vue.")):
            with self.subTest(language=language):
                f.reg("morning", language)
                self.assertIn(f'<li class="nottoday"><h2>{heading}</h2><p>{sentence}</p></li>', thread())
                self.assertNotIn("data-block=", thread())
                self.assertNotIn("Architecture review", thread())
        f.reg("morning", now="2026-11-26T10:00:00+07:00")
        self.assertNotIn("Day off", thread())
        self.assertIn("data-block=", thread())

    def test_a_save_outside_the_launcher_is_refused(self):
        f = self.fixture
        shown = json.loads(f.launch("dayplan", "preview", f.plan_file).stdout)
        result = f.reg("dayplan", "agree", f.plan_file, "--candidate", shown["candidate_hash"],
                       "--expected-plan", shown["expected_plan"], "--source", "Fixture", success=False)
        self.assertIn("launcher", result)
        self.assertFalse((self.ws / model.PLAN).exists())


class ChangesSinceThePlan(unittest.TestCase):
    """#58: once the PO agreed the day plan, a meeting the calendar adds, or one it drops, shows on
    the day page as a change to deal with, and the plan stays as it is until the PO agrees a new
    one. The plan of the fixture is agreed at 09:10; the calendar is read again at 10:40."""

    AGREED = "2026-11-25T09:10:00+07:00"
    CALL = {"start": "2026-11-25T15:00:00+07:00", "end": "2026-11-25T15:30:00+07:00",
            "title": "Urgent call with the sponsor", "status": "accepted", "attendees": ["The sponsor"]}

    def setUp(self):
        self.fixture = Fixture(self)
        self.ws = self.fixture.ws
        self.fixture.agree(at=self.AGREED)
        self.plan = (self.ws / model.PLAN).read_bytes()

    def calendar(self, *added, dropped=()):
        calendar = deepcopy(self.fixture.calendar)
        calendar["read_at"] = "2026-11-25T10:40:00+07:00"
        calendar["meetings"] = [m for m in calendar["meetings"] if m["title"] not in dropped] + list(added)
        write(self.ws / "state/calendar.json", calendar)

    def page(self):
        return (self.ws / "views/morning.html").read_text(encoding="utf-8")

    def stop(self, start, end):
        # The block of the thread drawn from start to end.
        return re.search(rf'<li class="stop[^"]*"[^>]*data-start="{start}" data-end="{end}".*?</li>', self.page(), re.S)[0]

    def test_a_meeting_added_after_the_plan_shows_in_its_slot_and_the_block_it_overlaps_is_drawn_overlapping(self):
        self.calendar(self.CALL)
        printed = self.fixture.launch("morning").stdout
        call = self.stop("15:00", "15:30")
        self.assertIn("Urgent call with the sponsor", call)
        self.assertIn("New since your plan of 09:10", call)
        deck = self.stop("15:00", "16:30")
        self.assertIn("Start the steering deck", deck)
        self.assertIn("is-overlapped", deck)
        self.assertNotIn("is-overlapped", self.stop("10:15", "10:45"))
        self.assertIn("New since the plan of 09:10: Urgent call with the sponsor, 15:00 to 15:30, over Start the steering deck.", printed)
        self.assertIn("Offer the PO a re-plan", printed)
        # The page gives the PO the sentence to paste to the agent.
        button = re.search(r'<button class="btn primary" type="button" data-ask="([^"]*)"[^>]*>.*?Re-plan with the agent</span></button>', self.page(), re.S)
        self.assertIsNotNone(button, "no Re-plan with the agent button")
        self.assertIn("Urgent call with the sponsor came in at 15:00 over Start the steering deck", unescape(button[1]))
        self.fixture.launch("morning", "fr")
        self.assertIn("Nouvelle depuis votre planning de 09:10", self.stop("15:00", "15:30"))
        self.assertIn("Replanifier avec l’agent", self.page())
        self.assertEqual(self.plan, (self.ws / model.PLAN).read_bytes())

    def test_a_meeting_the_plan_holds_and_the_calendar_no_longer_has_is_drawn_cancelled_with_its_time_freed(self):
        self.calendar(dropped=["Architecture review"])
        printed = self.fixture.launch("morning").stdout
        review = self.stop("11:00", "12:00")
        self.assertIn('data-block="architecture"', review)
        self.assertIn("is-cancelled", review)
        self.assertIn('<span class="flag ">Cancelled</span>', review)
        self.assertIn("Time freed", review)
        detail = re.search(r'<article[^>]*id="detail-architecture".*?</article>', self.page(), re.S)[0]
        self.assertNotIn("cannot be matched", detail)
        self.assertIn("Cancelled since the plan of 09:10: Architecture review, 11:00 to 12:00; its time is freed.", printed)
        self.assertIn("Architecture review at 11:00 was cancelled", unescape(self.page()))
        self.assertNotIn("is-cancelled", self.stop("14:00", "14:45"))
        self.fixture.launch("morning", "fr")
        self.assertIn('<span class="flag ">Annulée</span>', self.stop("11:00", "12:00"))
        self.assertIn("Créneau libéré", self.stop("11:00", "12:00"))
        self.assertEqual(self.plan, (self.ws / model.PLAN).read_bytes())

    def test_the_plan_its_blocks_and_their_ids_stay_until_the_po_agrees_a_new_one(self):
        f = self.fixture
        ids = [b["id"] for b in model.read(self.ws / model.PLAN)["blocks"]]
        self.calendar(self.CALL, dropped=["Architecture review"])
        f.launch("morning")
        f.progress(event())
        f.complete("C-2026-002")
        # A re-plan previewed is not agreed.
        replan = deepcopy(f.plan)
        replan["blocks"] = [b for b in replan["blocks"] if b["id"] != "architecture"]
        write(f.plan_file, replan)
        f.launch("dayplan", "preview", f.plan_file)
        self.assertEqual(self.plan, (self.ws / model.PLAN).read_bytes())
        self.assertEqual(ids, [b["id"] for b in f.show()["plan"]["blocks"]])
        # A PO who does not re-plan keeps the plan, the new meeting still drawn over it.
        self.assertIn("New since your plan of 09:10", self.stop("15:00", "15:30"))
        self.assertIn("is-cancelled", self.stop("11:00", "12:00"))
        self.assertIn('class="stop k-task is-done" data-block="scope"', self.page())

    def test_a_replan_that_attends_the_new_meeting_records_the_other_as_skipped_and_writes_no_calendar(self):
        f = self.fixture
        call = dict(self.CALL, start="2026-11-25T14:00:00+07:00", end="2026-11-25T14:30:00+07:00")
        self.calendar(call)
        f.launch("morning")
        self.assertIn("Overlaps Urgent call with the sponsor at 14:00", self.stop("14:00", "14:45"))
        calendar = (self.ws / "state/calendar.json").read_bytes()
        replan = deepcopy(f.plan)
        weekly = next(b for b in replan["blocks"] if b["id"] == "weekly")
        weekly["skipped"] = True
        replan["blocks"].insert(replan["blocks"].index(weekly), {
            "id": "sponsor-call", "kind": "meeting", "start": "14:00", "end": "14:30", "title": "Urgent call with the sponsor",
            "calendar_key": "2026-11-25T14:00:00+07:00|Urgent call with the sponsor", "completion": "none"})
        write(f.plan_file, replan)
        printed = f.agree(at="2026-11-25T10:55:00+07:00").stdout
        saved = model.read(self.ws / model.PLAN)
        self.assertEqual("2026-11-25T10:55:00+07:00", saved["agreed_at"])
        self.assertEqual([b["id"] for b in f.plan["blocks"]], [b["id"] for b in saved["blocks"] if b["id"] != "sponsor-call"])
        self.assertIs(True, next(b for b in saved["blocks"] if b["id"] == "weekly")["skipped"])
        # The page the launcher wrote after the save: the weekly skipped, the call held by the plan.
        weekly_stop = self.stop("14:00", "14:45")
        self.assertIn("is-skipped", weekly_stop)
        self.assertIn('<span class="flag ">Skipped</span>', weekly_stop)
        self.assertNotIn("New since", self.stop("14:00", "14:30"))
        self.assertNotIn("is-overlapped", weekly_stop)
        self.assertNotIn("since the plan", printed)
        f.launch("morning", "fr")
        self.assertIn('<span class="flag ">Absence prévue</span>', self.stop("14:00", "14:45"))
        # The calendar is only read: the skipped meeting is still in it, as the PO has to answer it there.
        self.assertEqual(calendar, (self.ws / "state/calendar.json").read_bytes())

    def test_an_accented_title_comes_back_whole_in_what_morning_prints(self):
        # The bridge reads what the render prints as UTF-8, whatever the console's code page.
        self.calendar(dict(self.CALL, title="Réunion d’équipe avec le sponsor"))
        printed = self.fixture.launch("morning").stdout
        self.assertIn("New since the plan of 09:10: Réunion d’équipe avec le sponsor, 15:00 to 15:30", printed)
        self.assertIn("Réunion d’équipe avec le sponsor", self.stop("15:00", "15:30"))

    def test_a_plan_agreed_beside_an_accented_meeting_reads_back_and_replans_to_attend_it(self):
        # The arrow is in no Windows code page of Western Europe or Asia, the accent in some.
        f = self.fixture
        title = "Réunion d’équipe → démo"
        self.calendar(dict(self.CALL, title=title))
        # A plan agreed again, without the evening block, while the calendar holds the meeting.
        replan = deepcopy(f.plan)
        replan["blocks"] = [b for b in replan["blocks"] if b["id"] != "close-day"]
        write(f.plan_file, replan)
        f.agree(at="2026-11-25T10:45:00+07:00")
        self.assertIn(title, f.launch("dayplan", "show").stdout)
        # The re-plan attends it and starts the deck after it.
        deck = next(b for b in replan["blocks"] if b["id"] == "deck")
        deck["start"] = "15:30"
        replan["blocks"].insert(replan["blocks"].index(deck), {
            "id": "team-demo", "kind": "meeting", "start": "15:00", "end": "15:30", "title": title,
            "calendar_key": f"2026-11-25T15:00:00+07:00|{title}", "completion": "none"})
        write(f.plan_file, replan)
        self.assertIn(title, f.launch("dayplan", "preview", f.plan_file, at="2026-11-25T10:50:00+07:00").stdout)

    def test_a_meeting_the_po_left_out_when_agreeing_is_drawn_skipped_and_only_a_later_one_is_new(self):
        f = self.fixture
        # The weekly is in the calendar when the PO agrees a plan without it.
        plan = deepcopy(f.plan)
        plan["blocks"] = [b for b in plan["blocks"] if b["id"] != "weekly"]
        write(f.plan_file, plan)
        f.agree(at="2026-11-25T09:20:00+07:00")
        self.calendar(self.CALL)
        printed = f.launch("morning").stdout
        weekly = self.stop("14:00", "14:45")
        self.assertIn("Weekly PO review", weekly)
        self.assertIn("is-skipped", weekly)
        self.assertNotIn("New since", weekly)
        self.assertNotIn("Weekly PO review", printed)
        self.assertIn("New since your plan of 09:20", self.stop("15:00", "15:30"))
        self.assertIn("New since the plan of 09:20: Urgent call with the sponsor", printed)

    def test_the_session_the_agent_booked_for_an_agreed_block_is_that_block_and_not_new(self):
        # The PO-only appointment booked for the deck comes back in the next read of the calendar.
        booking = {"start": "2026-11-25T15:00:00+07:00", "end": "2026-11-25T16:30:00+07:00",
                   "title": "Start the steering deck", "status": "accepted", "attendees": []}
        self.calendar(booking)
        printed = self.fixture.launch("morning").stdout
        self.assertNotIn("since the plan", printed)
        thread = re.search(r'<ol class="thread[^>]*id="day-thread".*?</ol>', self.page(), re.S)[0]
        self.assertNotIn("New since", thread)
        self.assertNotIn("Re-plan with the agent</span></button>", self.page())
        self.assertIn('data-block="deck"', self.stop("15:00", "16:30"))
        # The same title at other times is not the block's booking.
        self.calendar(dict(booking, start="2026-11-25T17:00:00+07:00", end="2026-11-25T17:30:00+07:00"))
        self.assertIn("New since the plan of 09:10: Start the steering deck, 17:00 to 17:30", self.fixture.launch("morning").stdout)

    def test_a_skipped_meeting_the_po_then_declined_does_not_block_the_next_replan(self):
        f = self.fixture
        replan = deepcopy(f.plan)
        weekly = next(b for b in replan["blocks"] if b["id"] == "weekly")
        weekly["skipped"] = True
        write(f.plan_file, replan)
        f.agree(at="2026-11-25T10:55:00+07:00")
        # The PO declined it in the calendar: the next read no longer has it.
        self.calendar(dropped=["Weekly PO review"])
        next(b for b in replan["blocks"] if b["id"] == "deck")["end"] = "16:00"
        write(f.plan_file, replan)
        f.agree(at="2026-11-25T11:30:00+07:00")
        self.assertEqual("16:00", next(b for b in model.read(self.ws / model.PLAN)["blocks"] if b["id"] == "deck")["end"])
        self.assertIn("is-skipped", self.stop("14:00", "14:45"))
        self.assertNotIn("is-cancelled", self.stop("14:00", "14:45"))
        # A meeting the plan attends must still be in the calendar.
        del weekly["skipped"]
        write(f.plan_file, replan)
        refused = f.launch("dayplan", "preview", f.plan_file, success=False)
        self.assertIn("must match a calendar meeting", refused.stdout + refused.stderr)

    def test_a_meeting_drawn_from_the_calendar_never_takes_the_id_of_a_plan_block(self):
        f = self.fixture
        plan = deepcopy(f.plan)
        next(b for b in plan["blocks"] if b["id"] == "deck")["id"] = "new-2"
        write(f.plan_file, plan)
        f.agree(at=self.AGREED)
        self.calendar(self.CALL)
        f.launch("morning")
        thread = re.search(r'<ol class="thread[^>]*id="day-thread".*?</ol>', self.page(), re.S)[0]
        ids = re.findall(r'data-block="([^"]+)"', thread)
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertIn('data-block="new-2"', self.stop("15:00", "16:30"))

    def test_a_calendar_not_read_today_says_nothing_changed(self):
        # The snapshot of yesterday cannot say what the calendar holds today: no meeting is cancelled.
        calendar = deepcopy(self.fixture.calendar)
        calendar["read_at"] = "2026-11-24T17:00:00+07:00"
        calendar["meetings"] = []
        write(self.ws / "state/calendar.json", calendar)
        printed = self.fixture.launch("morning").stdout
        thread = re.search(r'<ol class="thread[^>]*id="day-thread".*?</ol>', self.page(), re.S)[0]
        self.assertIn('data-block="architecture"', thread)
        self.assertNotIn("is-cancelled", thread)
        self.assertNotIn("since the plan", printed)


class SaveReceipts(unittest.TestCase):
    """A save started through the launcher is verified first, then the day page is written again:
    two results, told apart in the save receipt, state/morning-update.json."""

    def setUp(self):
        self.fixture = Fixture(self)
        self.ws = self.fixture.ws

    def page(self):
        return (self.ws / "views/morning.html").read_text(encoding="utf-8")

    def receipt(self):
        return model.read(self.ws / model.RECEIPT)

    def test_a_save_leaves_a_receipt_of_what_was_saved_and_the_page_written_again(self):
        f = self.fixture
        f.agree()
        self.assertEqual(("dayplan", "saved"), (self.receipt()["operation"], self.receipt()["phase"]))
        self.assertIn('data-block="scope"', self.page())
        f.complete("C-2026-002")
        receipt = self.receipt()
        self.assertEqual(("apply", "saved"), (receipt["operation"], receipt["phase"]))
        self.assertEqual(f.git("rev-parse", "HEAD:register"), receipt["after"]["record_revision"])
        status = model.current_status(self.ws)
        self.assertEqual((False, False, False), (status["saved_view_behind"], status["render_failed"], status["render_deferred"]))
        self.assertIn('class="stop k-task is-done" data-block="scope"', self.page())
        # The receipt is the launcher's, never a part of what the register saves.
        self.assertEqual("", f.git("ls-files", "state/morning-update.json"))

    def test_a_save_deferred_is_verified_now_and_the_page_waits_for_the_next_morning(self):
        f = self.fixture
        f.agree()
        before = self.page()
        run = f.complete("C-2026-002", "-DeferMorning")
        self.assertIn("Saved and verified. The day page is not written again yet: run morning", run.stdout)
        self.assertEqual("saved", self.receipt()["phase"])
        self.assertEqual("done", model.records(self.ws)["C-2026-002"]["status"])
        status = model.current_status(self.ws)
        self.assertEqual((True, True), (status["render_deferred"], status["saved_view_behind"]))
        self.assertEqual(before, self.page())
        f.launch("morning")
        self.assertIn('class="stop k-task is-done" data-block="scope"', self.page())
        status = model.current_status(self.ws)
        self.assertEqual((False, False), (status["render_deferred"], status["saved_view_behind"]))

    def test_a_page_that_cannot_be_written_leaves_the_save_held_and_morning_again_writes_it_without_saving_twice(self):
        f = self.fixture
        f.agree()
        before = self.page()
        # The page's template made unreadable for the render only, after a real save.
        template = self.ws / "tools/morning/brief.html"
        original = template.read_text(encoding="utf-8")
        template.write_text(original + "{{injected_failure}}", encoding="utf-8")
        commits = int(f.git("rev-list", "--count", "HEAD"))
        run = f.complete("C-2026-002")
        self.assertIn("The save holds, but the day page could not be written. Correct the cause above and run morning again; do not run the save again.", run.stdout)
        self.assertEqual(commits + 1, int(f.git("rev-list", "--count", "HEAD")))
        self.assertEqual("done", model.records(self.ws)["C-2026-002"]["status"])
        status = model.current_status(self.ws)
        self.assertEqual(("saved", True, True), (status["phase"], status["render_failed"], status["saved_view_behind"]))
        self.assertEqual(before, self.page())
        template.write_text(original, encoding="utf-8")
        f.launch("morning")
        self.assertEqual(commits + 1, int(f.git("rev-list", "--count", "HEAD")))
        status = model.current_status(self.ws)
        self.assertEqual((False, False), (status["render_failed"], status["saved_view_behind"]))
        self.assertIn('class="stop k-task is-done" data-block="scope"', self.page())

    def test_a_save_that_fails_leaves_no_receipt_that_says_it_succeeded(self):
        f = self.fixture
        f.agree()
        before = self.page()
        f.proposal(operations=[dict(op="update", id="missing", interpreted=False,
                                    source={"where": "Fixture", "read_on": "2026-11-25"}, fields={"status": "done"})])
        f.launch("apply", success=False)
        self.assertEqual("failed", self.receipt()["phase"])
        status = model.current_status(self.ws)
        self.assertEqual(("failed", None), (status["phase"], status["saved_at"]))
        self.assertEqual(before, self.page())

    def test_morningview_starts_the_local_view_of_the_page_gives_its_address_and_stops_it(self):
        f = self.fixture
        f.agree()
        meta = self.ws / runtime.META

        def kill_left_over():
            # A view a failed test left running would hold its folder.
            pid = (model.read(meta, {}) or {}).get("pid")
            if pid:
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass
        self.addCleanup(kill_left_over)
        started = json.loads(f.launch("morningview", "start").stdout)
        self.assertTrue(started["started"])
        self.assertRegex(started["url"], r"^http://127\.0\.0\.1:\d+/morning\.html$")
        with urlopen(started["url"], timeout=5) as response:
            self.assertEqual((self.ws / "views/morning.html").read_bytes(), response.read())
        self.assertEqual({"running": True, "url": started["url"]}, json.loads(f.launch("morningview", "status").stdout))
        self.assertEqual({"url": started["url"], "started": False}, json.loads(f.launch("morningview", "start").stdout))
        self.assertTrue(json.loads(f.launch("morningview", "stop").stdout)["stopping"])
        deadline = datetime.now() + timedelta(seconds=10)
        while meta.exists() and datetime.now() < deadline:
            threading.Event().wait(0.1)
        self.assertEqual({"running": False}, json.loads(f.launch("morningview", "status").stdout))
        # The view's own log stays out of what the register saves.
        self.assertTrue((self.ws / "state/morning-runtime.log").exists())
        self.assertEqual("", f.git("status", "--porcelain", "state/morning-runtime.log"))

    def test_defer_morning_is_refused_with_anything_but_a_save_and_nothing_is_done(self):
        f = self.fixture
        for args in (("morning",), ("check",), ("dayplan", "preview", f.plan_file), ("morningview", "status")):
            with self.subTest(args=args):
                run = f.launch(*args, "-DeferMorning", success=False)
                self.assertIn("-DeferMorning goes with a save only", run.stdout)
                self.assertIn("Nothing was done.", run.stdout)
                self.assertEqual("", f.git("status", "--porcelain"))
                self.assertFalse((self.ws / "views/morning.html").exists())


class LocalView(unittest.TestCase):
    """morningview shows the page through a small server on the PO's own machine. It answers that
    machine only, and only the page's own requests."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="morning-view-")
        self.addCleanup(temp.cleanup)
        self.ws = Path(temp.name)
        (self.ws / "views").mkdir()
        (self.ws / "state").mkdir()
        (self.ws / "views/morning.html").write_text("<h1>Fixture</h1>", encoding="utf-8")
        self.server = runtime.MorningServer(self.ws, "fixture-runtime")
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def get(self, path, **headers):
        try:
            with urlopen(Request(self.base + path, headers=headers), timeout=5) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()

    def test_the_page_is_served_to_the_pos_own_browser(self):
        self.assertEqual((200, b"<h1>Fixture</h1>"), self.get("/morning.html"))
        status, body = self.get("/status.json", Origin=self.base, **{"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(200, status)
        self.assertEqual("ready", json.loads(body)["phase"])

    def test_a_caller_from_another_machine_is_refused(self):
        # The server listens on this machine's loopback only, so another machine cannot reach it;
        # and a request that arrives from another machine's address all the same is refused.
        self.assertEqual("127.0.0.1", self.server.server_address[0])
        accept = self.server.get_request
        self.server.get_request = lambda: (accept()[0], ("192.0.2.10", 50000))
        self.assertEqual(403, self.get("/morning.html")[0])

    def test_a_request_from_another_origin_is_refused(self):
        self.assertEqual(403, self.get("/status.json", Origin="http://example.invalid")[0])
        self.assertEqual(403, self.get("/morning.html", Origin=f"http://localhost:{self.server.server_port}")[0])
        # A name that points to this machine is another origin too: the page answers its own address only.
        self.assertEqual(403, self.get("/morning.html", Host="example.invalid")[0])

    def test_a_cross_site_request_is_refused(self):
        self.assertEqual(403, self.get("/status.json", **{"Sec-Fetch-Site": "cross-site"})[0])

    def test_only_the_views_are_served_and_the_server_stops_on_its_own_token_only(self):
        for path in ("/state/proposal.json", "/../settings.json", "/weekly/2026-11-25/../../../settings.json"):
            with self.subTest(path=path):
                self.assertIn(self.get(path)[0], (403, 404))
        with self.assertRaises(HTTPError):
            urlopen(Request(self.base + "/stop", data=b"", method="POST"), timeout=5)


class ReportHeader(unittest.TestCase):
    """The header of the page says what the last daily review covered and how far each source was
    read. The review's preparation is state/daily-review.json, which the daily review writes."""

    def setUp(self):
        self.fixture = Fixture(self)
        self.ws = self.fixture.ws

    def review(self, status="prepared", cutoff=NOW, **coverage):
        sources = json.loads((self.ws / "connections.json").read_text(encoding="utf-8"))
        entries = [dict(source=s, status=coverage.get(s, "covered" if s == "notes" else "unmapped"), detail="Fixture only; no external coverage",
                        **({"from": cutoff, "through": cutoff} if coverage.get(s, "covered" if s == "notes" else "") in ("covered", "partial") else {}))
                   for s in sources]
        write(self.ws / "state/daily-review.json", {"format_version": 1, "status": status, "preparation_cutoff": cutoff,
                                                     "previous_preparation_cutoff": None, "coverage": entries,
                                                     "completed_at": "2026-11-25T10:55:00+07:00" if status == "complete" else None})

    def page(self, language="en", now=NOW):
        self.fixture.reg("morning", language, now=now)
        return unescape((self.ws / "views/morning.html").read_text(encoding="utf-8"))

    def connect(self, *sources):
        connections = json.loads((self.ws / "connections.json").read_text(encoding="utf-8"))
        for source in sources:
            connections[source] = {"mode": "connector", "connector": "fixture"}
        write(self.ws / "connections.json", connections)

    def test_report_current_register_partial_complete_and_unresolved_items(self):
        self.review()
        self.fixture.proposal(operations=[operation("decision", "Pending presentation")])
        page = self.page()
        self.assertIn("Partial review", page)
        self.assertIn("Pending presentation", page)
        self.review("complete")
        self.fixture.reg("apply")
        page = self.page()
        self.assertIn("Complete review", page)
        self.assertIn(self.fixture.git("rev-parse", "HEAD:register")[:12], page)
        self.assertIn("no project-specific source configured", page)

    def test_report_partial_checks_preserve_unsettled_collection_and_proposal(self):
        self.review("complete", mail="partial", chat="partial")
        self.connect("mail", "chat", "tracker")
        write(self.ws / "state/last-collect.json", {
            "collected_at": "2026-11-24T09:00:00+07:00", "sources": {},
            "not_covered": ["mail", "chat", "tracker"]})
        self.fixture.proposal(operations=[operation("decision", "Held proposal")])
        paths = [self.ws / "state" / name for name in ("last-collect.json", "proposal.json", "daily-review.json")]
        before = [path.read_bytes() for path in paths]
        for language, partial, unmapped in (
                ("en", "partially checked; collection unfinished", "no project-specific source configured"),
                ("fr", "partiellement vérifié ; collecte inachevée", "aucune source propre au projet configurée")):
            page = self.page(language)
            self.assertIn("Mail: " + partial, page)
            self.assertIn("Chat: " + partial, page)
            self.assertIn("Tracker: " + unmapped, page)
            self.assertNotIn("not read: mail", page.lower())
            self.assertNotIn("non lu : mail", page.lower())
        self.assertEqual(before, [path.read_bytes() for path in paths])

    def test_report_without_current_evidence_does_not_claim_unread_or_partial(self):
        self.connect("mail")
        page = self.page()
        self.assertIn("Mail: not covered by last settled collection; current check unconfirmed", page)
        self.assertNotIn("Mail: partially checked", page)
        self.review()
        page = self.page(now="2026-11-26T09:00:00+07:00")
        self.assertIn("Earlier review preparation is not eligible for today", page)
        self.assertIn("current check unconfirmed", page)

    def test_report_checked_scope_does_not_imply_collection_settlement(self):
        self.review(mail="covered")
        self.connect("mail")
        page = self.page()
        self.assertIn("Mail: checked within the stated scope", page)
        self.assertIn("Completion does not advance source cursors", page)
        self.assertNotIn("Mail: not covered by last settled collection", page)


if __name__ == "__main__":
    unittest.main()
