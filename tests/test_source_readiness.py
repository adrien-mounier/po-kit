"""Source readiness on fictional evidence: the work machine's test of the service, in the kit's layout.
No source is read: the proofs and suggestions are written as an agent would write them."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from helpers import KIT

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("readiness", KIT / "workspace-template/tools/source_readiness.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
NOW = "2026-11-18T09:00:00+07:00"


class SourceReadiness(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Path(self.temp.name) / "po-workspace"
        self.connections = {s: {"mode": "connector", "connector": "fixture"} for s in ("mail", "tracker", "chat")}
        m.write(self.ws / "connections.json", self.connections)
        self.subject = {"id": "loan", "title": "Sample credit service", "status": "active", "horizon": "now", "watch_list": {}}
        self.path = self.ws / "register/subjects/loan.json"
        m.write(self.path, self.subject)

    def service(self, now=NOW):
        service = m.Readiness(self.ws, now)
        service.refresh()
        return service

    def test_thin_subject_weekly_gap_and_later_suppression(self):
        m.write(self.ws / "state/questions.json", {"last_briefing": "2026-11-17", "questions": [{"about": "loan", "question": "Owner?", "recommended": "Unknown", "added": "2026-11-17"}]})
        s = self.service()
        self.assertEqual(len(s.plan()["questions"]), 3)
        tracker = next(q for q in s.plan()["questions"] if "ticket" in q["question"])
        s.defer(tracker["readiness_id"])
        self.assertEqual(len(self.service("2026-11-24T09:00:00+07:00").plan()["questions"]), 2)
        self.assertEqual(len(self.service("2026-11-25T09:00:00+07:00").plan()["questions"]), 3)
        self.subject["horizon"] = "later"
        m.write(self.path, self.subject)
        self.assertEqual(self.service().plan()["questions"], [])
        self.assertEqual(m.read(self.ws / "state/questions.json")["last_briefing"], "2026-11-17")
        self.assertEqual(len(m.read(self.ws / "state/questions.json")["questions"]), 1)

    def test_proofs_once_invalidated_and_chat_cannot_fallback(self):
        self.subject["watch_list"] = {"keywords": ["Loan"]}
        m.write(self.path, self.subject)
        s = self.service()
        proof = {"source": "chat", "capability": "chat_keyword", "identity": s.state["connections"]["chat"]["identity"],
                 "status": "supported", "evidence": "Synthetic matched-only keyword search", "tested_at": NOW, "bounded": True}
        with self.assertRaises(ValueError):
            s.capability(proof)
        proof.update(status="unsupported", evidence="Connector can only list conversations")
        s.capability(proof)
        self.assertFalse(any(p["source"] == "chat" for p in self.service().plan()["probes_needed"]))
        self.assertEqual(next(p for p in s.plan()["scopes"] if p["source"] == "chat")["status"], "skipped")
        self.connections["chat"]["connection_revision"] = "v2"
        m.write(self.ws / "connections.json", self.connections)
        changed = self.service()
        self.assertTrue(any(p["source"] == "chat" for p in changed.plan()["probes_needed"]))
        with self.assertRaises(ValueError):
            changed.capability(proof)

    def test_a_word_that_does_not_say_where_a_source_is_read_leaves_what_was_read_and_proven_and_another_place_starts_again(self):
        self.subject["watch_list"] = {"keywords": ["Loan"]}
        m.write(self.path, self.subject)

        def read_on():
            return next(p for p in self.service().plan()["scopes"] if p["source"] == "chat" and p["active"])

        def entry(**words):
            self.connections["chat"] = words
            m.write(self.ws / "connections.json", self.connections)
        entry(mode="connector", connector="the-chat")
        s = self.service()
        s.capability({"source": "chat", "capability": "chat_keyword", "identity": s.state["connections"]["chat"]["identity"], "status": "supported",
                      "evidence": "Synthetic matched-only keyword search", "tested_at": NOW, "bounded": True, "matched_only": True})
        first = read_on()
        s.state["scopes"][first["id"]]["cutoff"] = "2026-11-16T09:00:00+07:00"
        s.save()
        for words in ({"note": "of the squad"}, {"note": "of the squad", "writes": True}, {"note": "of the squad", "writes": False}):
            entry(mode="connector", connector="the-chat", **words)
            now = read_on()
            self.assertEqual((first["id"], "2026-11-16T09:00:00+07:00", "ready"), (now["id"], now["query_from"], now["status"]))
            self.assertEqual({"mode": "connector", "connector": "the-chat", **words}, self.service().state["connections"]["chat"]["configuration"])
        entry(mode="connector", connector="another-chat", note="of the squad")
        self.assertNotEqual(first["id"], read_on()["id"])
        self.assertEqual("skipped", read_on()["status"])

    def test_a_suggested_keyword_says_that_it_opens_private_documents_and_that_a_narrower_one_is_better(self):
        s = self.service()
        s.suggest([{"about": "loan", "field": "keywords", "value": "budget", "reason": "Named in a permitted note",
                    "source": {"where": "inbox/note.md", "read_on": "2026-01-02"}}])
        asked = next(q["question"] for q in s.plan()["questions"] if "'budget'" in q["question"])
        self.assertIn("private ones included", asked)
        self.assertIn("narrower", asked)

    def test_evidence_suggestions_never_apply_and_rejection_sticks(self):
        s = self.service()
        suggestion = {"about": "loan", "field": "people", "value": "lending lead", "reason": "Owns an action in a permitted note",
                      "source": {"where": "inbox/fixture.md", "read_on": "2026-11-18"}}
        s.suggest([suggestion])
        self.assertEqual(m.read(self.path)["watch_list"], {})
        item = next(q for q in s.plan()["questions"] if "lending lead" in q["question"])
        self.assertIn("full one-to-one", item["question"])
        s.reject(item["readiness_id"])
        self.service().suggest([suggestion])
        self.assertFalse(any("lending lead" in q["question"] for q in self.service().plan()["questions"]))

    def test_transient_capability_failure_is_retried_next_day(self):
        self.subject["watch_list"] = {"keywords": ["Loan"]}
        m.write(self.path, self.subject)
        s = self.service()
        s.capability({"source": "chat", "capability": "chat_keyword", "identity": s.state["connections"]["chat"]["identity"],
                      "status": "unavailable", "evidence": "Synthetic connector outage", "tested_at": NOW})
        self.assertFalse(any(p["source"] == "chat" for p in s.plan()["probes_needed"]))
        self.assertTrue(any(p["source"] == "chat" for p in self.service("2026-11-19T09:00:00+07:00").plan()["probes_needed"]))

    def test_approved_ticket_only_catchup_and_readdition_generation(self):
        self.subject["watch_list"] = {"tracker_tickets": ["4512"], "tracker_queues": ["Loans"]}
        m.write(self.path, self.subject)
        s = self.service()
        ticket = next(p for p in s.plan()["scopes"] if p["field"] == "tracker_tickets")
        self.assertEqual(ticket["query_from"], "2026-11-11T09:00:00+07:00")
        self.assertEqual(ticket["value"], "4512")
        self.assertIn("tracker_updates", ticket["required_probes"])
        self.subject["watch_list"] = {"tracker_queues": ["Loans"]}
        m.write(self.path, self.subject)
        # An entry that left the watch list is no longer searched.
        self.assertNotIn("tracker_tickets", [p["field"] for p in self.service().plan()["scopes"]])
        self.subject["watch_list"]["tracker_tickets"] = ["4512"]
        m.write(self.path, self.subject)
        later = self.service("2026-11-20T09:00:00+07:00")
        again = next(p for p in later.plan()["scopes"] if p["field"] == "tracker_tickets")
        self.assertNotEqual(ticket["generation"], again["generation"])
        self.assertEqual(again["query_from"], "2026-11-13T09:00:00+07:00")

    def test_document_folder_gap_resolves_and_preserves_unrelated_questions(self):
        s = self.service()
        self.assertEqual(s.plan()["documentation"]["loan"]["status"], "unmapped")
        self.subject["links"] = ["documentation"]
        m.write(self.path, self.subject)
        self.assertEqual(self.service().plan()["documentation"]["loan"]["status"], "missing")
        (self.ws / "documentation").mkdir()
        ready = self.service()
        self.assertEqual(ready.plan()["documentation"]["loan"]["status"], "ready")
        self.assertFalse(any("document workspace" in q["question"] for q in ready.plan()["questions"]))

    def test_later_exposes_document_status_without_recurring_reminders(self):
        self.subject["horizon"] = "later"
        m.write(self.path, self.subject)
        plan = self.service().plan()
        self.assertEqual(plan["documentation"]["loan"]["status"], "unmapped")
        self.assertEqual(plan["questions"], [])

    def test_remote_link_does_not_establish_document_access(self):
        self.subject["links"] = ["https://docs.example.com/sample-credit-service"]
        m.write(self.path, self.subject)
        self.assertEqual(self.service().plan()["documentation"]["loan"]["status"], "unverified")

    def test_a_link_outside_the_workspace_is_not_taken_as_its_document_folder(self):
        outside = self.ws.parent / "elsewhere"
        outside.mkdir()
        self.subject["links"] = ["../elsewhere"]
        m.write(self.path, self.subject)
        self.assertEqual(self.service().plan()["documentation"]["loan"]["status"], "unverified")

    def test_the_project_folder_of_a_subject_is_checked_for_its_documentation_without_scanning(self):
        project = Path(self.temp.name) / "projects/sample-credit"
        m.write(self.ws / "settings.json", {"project_folders": [{"folder": str(project), "subject": "loan"}]})
        folder = project / "documentation"
        folder.mkdir(parents=True)
        self.assertEqual(self.service().plan()["documentation"]["loan"]["status"], "ready")
        folder.rmdir()
        self.assertEqual(self.service().plan()["documentation"]["loan"]["status"], "missing")

    def test_a_folder_source_needs_no_proof_its_scopes_are_ready_at_once(self):
        # The kit's folder mode searches exported files itself: the search returns the matched
        # files only, within the interval, so there is no connection to probe.
        self.connections["mail"] = {"mode": "folder", "folder": "exports/mail"}
        m.write(self.ws / "connections.json", self.connections)
        self.subject["watch_list"] = {"people": ["the lending lead"]}
        m.write(self.path, self.subject)
        plan = self.service().plan()
        mail = next(p for p in plan["scopes"] if p["source"] == "mail")
        self.assertEqual(mail["status"], "ready")
        self.assertEqual(mail["required_probes"], [])
        self.assertFalse(any(p["source"] == "mail" for p in plan["probes_needed"]))
        chat = next(p for p in plan["scopes"] if p["source"] == "chat")
        self.assertEqual(chat["status"], "skipped")

    def test_the_question_on_a_person_names_the_mail_and_the_one_to_one_chat_by_their_role(self):
        s = self.service()
        s.suggest([{"about": "loan", "field": "people", "value": "the lending lead", "reason": "Named in a permitted note",
                    "source": {"where": "inbox/fixture.md", "read_on": "2026-11-18"}}])
        item = next(q for q in s.plan()["questions"] if "the lending lead" in q["question"])
        self.assertIn("exchanged mail and full one-to-one chat conversation", item["question"])

    def test_the_plan_is_printed_as_utf8_whatever_the_console_encoding(self):
        self.subject["title"] = "Refonte de l'entrée en relation"
        m.write(self.path, self.subject)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHONIO") and k != "PYTHONUTF8"}
        run = subprocess.run([sys.executable, str(KIT / "workspace-template/tools/source_readiness.py"),
                              "--workspace", str(self.ws), "--now", NOW, "refresh"], capture_output=True, env=env)
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
        self.assertIn("Refonte de l'entrée en relation", run.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
