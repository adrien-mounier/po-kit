"""Lunch remains visible before a day plan is agreed; no operational writes."""
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from morning_fixture import MORNING

spec = importlib.util.spec_from_file_location("lunch_render", MORNING / "render.py")
render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)


class LunchTimeline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Path(self.temp.name)
        self.settings = {
            "working_hours": [{"from": "10:00", "to": "12:00"}, {"from": "13:00", "to": "18:00"}],
            "day_display": {"from": "09:00", "to": "19:00"},
            "protected_hours": [{"from": "09:00", "to": "10:00", "purpose": "arrival"},
                                {"from": "18:00", "to": "19:00", "purpose": "overflow"}],
        }
        self.context = {
            "version": 2, "meeting_briefs": [],
            "language": "en", "date": "2026-11-30", "now": "2026-11-30T10:25:00+07:00",
            "timezone": "SE Asia Standard Time", "meetings": [],
            "legacy_page": '<header class="bar"><h1>Fixture</h1></header>',
            "blocks_html": "".join(f'<section id="{key}"></section>' for key in
                                   ("first", "meetings", "start", "owe", "owed", "decisions", "messages", "backlog", "sort")),
        }

    def compose(self):
        (self.ws / "settings.json").write_text(json.dumps(self.settings), encoding="utf-8")
        with patch.object(render.model, "saved_state", return_value={"dirty": False, "saved_revision": "fixture", "record_revision": "fixture"}), \
             patch.object(render.model, "records", return_value={}), \
             patch.object(render.model, "current_status", return_value={"phase": "ready"}):
            return render.compose(self.ws, self.context)[0]

    def test_lunch_without_agreed_plan(self):
        page = self.compose()
        self.assertTrue(re.search(r'<li class="stop k-break[^>]*data-start="12:00" data-end="13:00"', page),
                        "Lunch 12:00–13:00 must appear as a timeline break before agreement")
        self.assertIn("Lunch", page)
        self.assertFalse((self.ws / render.model.PLAN).exists())

    def test_stale_plan_does_not_hide_lunch_or_carry_forward_tasks(self):
        (self.ws / "state").mkdir()
        saved = {"status": "agreed", "date": "2026-11-27", "blocks": [{"id": "old-task"}]}
        path = self.ws / render.model.PLAN
        path.write_text(json.dumps(saved), encoding="utf-8")
        before = path.read_bytes()
        page = self.compose()
        self.assertTrue(re.search(r'<li class="stop k-break[^>]*data-start="12:00" data-end="13:00"', page))
        self.assertNotIn('data-block="old-task"', page)
        self.assertEqual(before, path.read_bytes())

    def test_work_window_break_is_localised_and_not_hardcoded(self):
        self.settings["working_hours"][1]["from"] = "14:00"
        self.context["language"] = "fr"
        page = self.compose()
        self.assertTrue(re.search(r'<li class="stop k-break[^>]*data-start="12:00" data-end="14:00"', page))
        self.assertIn("Déjeuner", page)
        detail = re.search(r'<article[^>]*data-detail="gap-1200".*?</article>', page, re.S)[0]
        self.assertNotIn("data-ask=", detail)

    def test_calendar_boundaries_leave_full_lunch_visible(self):
        self.context["meetings"] = [
            {"title": "Morning meeting", "start": "2026-11-30T11:00:00+07:00", "end": "2026-11-30T12:00:00+07:00"},
            {"title": "Afternoon meeting", "start": "2026-11-30T13:00:00+07:00", "end": "2026-11-30T14:00:00+07:00"}]
        before = json.dumps(self.context)
        page = self.compose()
        self.assertTrue(re.search(r'<li class="stop k-break[^>]*data-start="12:00" data-end="13:00"', page))
        self.assertEqual(before, json.dumps(self.context))
        intro = re.search(r'<p class="lede">.*?</p>', page, re.S)[0]
        self.assertNotIn("A calendar meeting overlaps lunch", intro)

    def test_a_meeting_outside_the_displayed_day_stretches_it(self):
        # New (#43): the early stand-up and a late call are on the day, not dropped from it.
        self.context["meetings"] = [
            {"title": "Early stand-up", "start": "2026-11-30T08:00:00+07:00", "end": "2026-11-30T08:15:00+07:00"},
            {"title": "Late call", "start": "2026-11-30T19:00:00+07:00", "end": "2026-11-30T19:30:00+07:00"}]
        page = self.compose()
        self.assertIn('data-start="08:00" data-end="08:15"', page)
        self.assertIn('data-start="19:00" data-end="19:30"', page)
        self.assertIn("08:00–19:30", page)

    def test_lunch_overlap_is_disclosed_without_moving_invitation(self):
        self.context["meetings"] = [{"title": "Lunch invitation", "start": "2026-11-30T11:30:00+07:00", "end": "2026-11-30T13:30:00+07:00"}]
        page = self.compose()
        intro = re.search(r'<p class="lede">.*?</p>', page, re.S)[0]
        self.assertIn("A calendar meeting overlaps lunch (12:00–13:00)", intro)
        self.assertIn('data-start="11:30" data-end="13:30"', page)

    def test_overlapping_invitations_keep_each_brief_and_do_not_create_false_free_time(self):
        self.context["meetings"] = [
            {"id": "long", "title": "Long meeting", "start": "2026-11-30T10:00:00+07:00", "end": "2026-11-30T12:00:00+07:00"},
            {"id": "short", "title": "Short meeting", "start": "2026-11-30T10:30:00+07:00", "end": "2026-11-30T11:00:00+07:00"},
            {"id": "technical", "title": "Technical return", "start": "2026-11-30T11:00:00+07:00", "end": "2026-11-30T12:00:00+07:00"},
            {"id": "afternoon", "title": "Later meeting", "start": "2026-11-30T14:00:00+07:00", "end": "2026-11-30T15:00:00+07:00"},
        ]
        meeting = self.context["meetings"][2]
        self.context["now"] = "2026-11-30T12:10:00+07:00"
        self.context["meeting_briefs"] = [{"meeting": meeting, "scope_basis": "explicit", "subject_ids": [], "note": {
            "start": meeting["start"], "title": meeting["title"], "meeting_id": meeting["id"], "subject_ids": [],
            "key": "Actual technical return", "lacks": {}, "occurrence": {
                "status": "held", "source": "Fixture PO notes", "confirmed_at": "2026-11-30T12:05:00+07:00"}}}]
        before = json.dumps(self.context)
        for language in ("en", "fr"):
            self.context["language"] = language
            labels = self.ws / f"tools/labels/{language}.json"
            labels.parent.mkdir(parents=True, exist_ok=True)
            labels.write_text(json.dumps({"morning": {"meetings": {
                "no_subject": "No subject", "subjects": "Subjects", "ask": "Brief {0}: {1}", "button": "Open brief"}}}), encoding="utf-8")
            page = self.compose()
            self.assertIn('class="thread rail has-overlaps"', page)
            self.assertEqual(4, len(re.findall(r'<li class="stop k-meeting', page)))
            self.assertIn(render.model.read(MORNING / "labels.json")[language]["calendar_overlap"], page)
            panel = re.search(r'<article[^>]*id="detail-calendar-2".*?</article>', page, re.S)[0]
            self.assertIn('state-done', panel)
            self.assertIn("Actual technical return", panel)
            self.assertIn('data-start="12:00" data-end="13:00"', page)
            self.assertNotIn('data-block="gap-1100"', page)
            self.assertFalse((self.ws / render.model.PLAN).exists())
        self.context["language"] = "en"
        self.assertEqual(before, json.dumps(self.context))

    def test_agreed_break_and_all_saved_blocks_are_preserved(self):
        (self.ws / "state").mkdir()
        saved = {"status": "agreed", "date": "2026-11-30", "start": "09:00", "end": "19:00",
                 "source": "Fixture agreement", "agreed_at": self.context["now"], "blocks": [
                     {"id": "agreed-lunch", "kind": "break", "title": "Agreed lunch", "start": "12:00", "end": "14:00", "completion": "none", "record_ids": []}]}
        saved["revision"] = render.model.digest({k: saved[k] for k in ("date", "start", "end", "blocks")})
        path = self.ws / render.model.PLAN
        path.write_text(json.dumps(saved), encoding="utf-8")
        before = path.read_bytes()
        page = self.compose()
        self.assertTrue(re.search(r'<li class="stop k-break[^>]*data-block="agreed-lunch" data-start="12:00" data-end="14:00"', page))
        self.assertEqual(1, len(re.findall(r'<li class="stop k-break', page)))
        self.assertEqual(before, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
