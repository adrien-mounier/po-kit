"""The weekly presentation of #44: its model, its pages and the register tool's weekly command,
on the fictional workspace of tests/fixtures/weekly_issue44.py. The persistence cases run the
workspace's register tool, which starts the weekly tool."""
from copy import deepcopy
from html import unescape
import json
import os
import re
import subprocess
import sys
import unittest

from helpers import IDENTITY, KIT, KIT_ROOT, install, new_workspace, register

TOOLS = KIT / "workspace-template" / "tools"
# The tests import the weekly tool from the template: leave no bytecode in it for installs to copy.
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(KIT_ROOT / "tests" / "fixtures"))
from weekly.model import WeeklyError, build, measured, progress, stages, word
from weekly.render import Renderer
from weekly.tool import Weekly, audit_page, atomic, json_bytes
from weekly_issue44 import IDS, STAGES, case, fixture, preparation, record

NOW = "2026-11-24T09:00:00+07:00"


def run(*args):
    result = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout


def install_fixture(test):
    """The kit's workspace with the fictional register, settings and calendar of #44, committed."""
    ws = new_workspace(test)
    settings = json.loads((ws / "settings.json").read_text(encoding="utf-8"))
    supplied, records, payload = fixture()
    settings.update(supplied)
    atomic(ws / "settings.json", json_bytes(settings))
    connections = json.loads((ws / "connections.json").read_text(encoding="utf-8"))
    connections["calendar"] = {"mode": "fixture"}
    atomic(ws / "connections.json", json_bytes(connections))
    for entry in records:
        definition = json.loads((ws / f"tools/definitions/{entry['type']}.json").read_text(encoding="utf-8"))
        folder = ws / definition["folder"]
        if definition.get("folder_per_year"):
            folder = folder / entry["id"].split("-")[1]
        atomic(folder / f"{entry['id']}.json", json_bytes(entry))
    # The PO's weekly is known by its kind, as the weekly routine says; its title alone never is.
    atomic(ws / "state/calendar.json", json_bytes({"read_at": NOW, "from": "2026-11-23", "to": "2026-12-22", "meetings": [
        {"start": "2026-11-24T14:00:00+07:00", "end": "2026-11-24T14:45:00+07:00", "title": "Point hebdomadaire", "kind": "weekly",
         "attendees": [], "status": "accepted"}], "absences": []}))
    atomic(ws / "state/proposal.json", json_bytes({"operations": [{"fixture": "unrelated pending work"}]}))
    run("git", "-C", str(ws), "add", ".")
    run("git", "-C", str(ws), "commit", "-qm", "Fictional weekly fixture")
    return ws, payload


def reg(ws, *args, now=NOW, success=True):
    result = register(ws, *args, "-Now", now)
    if (result.returncode == 0) != success:
        raise AssertionError(result.stdout)
    return result.stdout


def demo_synthesis(prep, capacity=None):
    """Only a fictional test synthesis; the routine has the agent fill the template."""
    fr = prep["settings"]["languages"]["sponsor"] == "fr"
    template = (KIT / "routines/po-kit-prepare-weekly" / ("template-fr.md" if fr else "template-en.md")).read_text(encoding="utf-8")
    headings = re.findall(r"^# (.+)$", template, re.M)
    records = prep["records"]
    commitments = [r for r in records if r["type"] == "commitment" and r["status"] == "open"]
    benefits = [r for r in records if r["type"] == "benefit" and r["status"] in {"open", "achieved"}]
    changes = [r for r in records if r.get("date_updated", "") >= prep["period"]["from"] and r["status"] not in {"closed", "superseded"}]
    lines = ["# " + headings[0], "", prep["stamp"], "", prep["portfolio"], "", "# " + headings[1], "",
             ("Depuis le " if fr else "Since ") + prep["period"]["from"] + " :", ""]
    lines += [f"- {r['title']} [{r['id']}]" for r in changes] or ["Aucun changement n'a été enregistré sur la période." if fr else "No change was recorded in the period."]
    lines += ["", "Engagements ouverts :" if fr else "Open commitments:", ""]
    lines += [f"- {r['title']} : {r.get('owner', 'sans responsable')}, {r.get('due_date', 'sans échéance')} [{r['id']}]" for r in commitments]
    lines += ["", "# " + headings[2], ""]
    for entry in benefits:
        value = measured(entry, prep["date"])
        lines += [f"- {entry['metric']} : {value['today_value'] if value['today_value'] is not None else 'aucune valeur mesurée'}, cible {entry.get('target', 'sans cible')}, départ {entry.get('baseline', 'sans valeur de départ')}, mesure {value['value_date'] or 'non remesuré'} [{entry['id']}]"]
    lines += ["", "# " + headings[3], "", "Rien à proposer cette semaine." if fr else "Nothing to propose this week.", "", "# " + headings[4], ""]
    lines += [f"- {r['title']} [{r['id']}]" for r in records if r["type"] == "decision" and r["status"] == "pending"]
    capacity = capacity or {"text": "Un développeur absent jeudi et vendredi ; pas de nouvelle livraison engagée cette semaine."}
    said = (("Selon le PO : " if fr else "According to the PO: ") + capacity["text"]) if "text" in capacity else ("Le PO n'a rien indiqué sur la capacité de l'équipe." if fr else "The PO provided no statement on team capacity.")
    lines += ["", "Décisions attendues du sponsor :" if fr else "Decisions awaited from the sponsor:", "", "", "# " + headings[5], "", said,
              "", "# " + headings[6], "", "- mail, tracker, chat : désactivés, aucune collecte réelle effectuée." if fr else "- mail, tracker, chat: off; no real collection performed.", ""]
    return "\n".join(lines)


class ModelContract(unittest.TestCase):
    def setUp(self):
        self.prep, self.payload = preparation()

    def model(self):
        return build(self.prep, self.payload)

    def test_priority_and_separate_blocking_point_count(self):
        model = self.model()
        self.assertEqual([s["word"] for s in model["subjects"]], ["done", "done", "new", "ongoing", "deferred", "quiet"])
        self.assertEqual(len(model["blocks"]), 2)
        self.assertEqual(len([s for s in model["subjects"] if s["blocks"]]), 1)
        subject = model["subjects"][0]
        subject["date_recorded"] = "2026-11-18"
        self.assertEqual(word(subject, self.prep["records"], self.prep["period"]), "new")

    def test_closed_later_order_and_empty_subject_details(self):
        model = self.model()
        self.assertNotIn("closed-subject", [s["id"] for s in model["subjects"]])
        self.assertEqual(len(model["later"]), 3)
        self.assertEqual(model["subjects"][-1]["id"], IDS[-1])
        self.assertEqual(model["subjects"][-1]["this_week"], [])

    def test_explicit_later_selection_adds_detail_without_changing_priority(self):
        before = deepcopy(self.prep)
        self.payload["subjects"]["later-1"] = {}
        model = self.model()
        self.assertIn("later-1", [s["id"] for s in model["subjects"]])
        self.assertNotIn("later-1", [s["id"] for s in model["later"]])
        self.assertEqual(len(model["later"]), 2)
        self.assertEqual(self.prep, before)
        public = Renderer(model).public()
        self.assertIn('id="sujet-later-1"', public)

    def test_explicit_selection_rejects_unknown_and_closed_subjects(self):
        for identifier in ("unknown-subject", "closed-subject"):
            with self.subTest(identifier=identifier):
                payload = deepcopy(self.payload)
                payload["subjects"][identifier] = {}
                with self.assertRaisesRegex(WeeklyError, "only active projects"):
                    build(self.prep, payload)

    def test_explicit_later_selection_keeps_source_scope_checks(self):
        self.payload["subjects"]["later-1"] = {"next": [{"record": IDS[0], "field": "next_step"}]}
        with self.assertRaises(WeeklyError):
            self.model()

    def test_equal_weighted_and_absent_stage_configuration(self):
        model = self.model()
        self.assertEqual([s["percent"] for s in model["subjects"]], [50, 67, 0, 17, 33, 83])
        configured = [{"name": "one", "weight": 1}, {"name": "two", "weight": 3}]
        self.assertEqual(progress({"id": "weighted", "passed_stages": ["one"]}, configured), 25)
        for values in ({"stages": [{"name": "x", "weight": 0}]}, {"stages": [{"name": "x"}, {"name": "x"}]}, {"stages": {}}):
            with self.assertRaises(WeeklyError):
                stages(values)
        prep, payload = case("gaps")
        public = Renderer(build(prep, payload)).public()
        self.assertNotIn('class="prog"', public)
        self.assertNotIn('class="advance"', public)
        self.assertNotIn('class="stages"', public)

    def test_measurement_date_correction_baseline_and_missing(self):
        benefit = record("benefit", "B-2026-099", "metric", subject=IDS[0], metric="metric", baseline=3, target=8, current_value=7, measured_on="2026-11-18",
            history=[{"date": "2026-11-20", "field": "current_value", "previous": 5, "new": 7},
                     {"date": "2026-11-20", "field": "measured_on", "previous": "2026-11-19", "new": "2026-11-18"}])
        value = measured(benefit, "2026-11-24")
        self.assertEqual((value["today_value"], value["value_date"]), (5, "2026-11-19"))
        benefit["history"] += [{"date": "2026-11-21", "field": "current_value", "previous": 7, "new": 6}, {"date": "2026-11-21", "field": "measured_on", "previous": "2026-11-18", "new": "2026-11-19"}]
        self.assertEqual(measured(benefit, "2026-11-24")["today_value"], 6)
        self.assertEqual(measured({"baseline": 3}, "2026-11-24")["value_kind"], "baseline")
        self.assertEqual(measured({}, "2026-11-24")["value_kind"], "missing")

    def test_invented_quote_wrong_subject_missing_superseded_and_negation_are_refused(self):
        binding = self.payload["subjects"][IDS[0]]["changed"]
        for replacement in ({"record": "C-2099-999", "field": "title"}, {"record": IDS[1], "field": "title"},
                            {"record": IDS[0], "field": "notes", "quote": "Invented new fact"}):
            self.payload["subjects"][IDS[0]]["changed"] = replacement
            with self.assertRaises(WeeklyError):
                self.model()
        self.payload["subjects"][IDS[0]]["changed"] = binding
        source = next(r for r in self.prep["records"] if r["id"] == IDS[0])
        source["notes"] = "Le scan n'est pas livré en recette."
        binding["quote"] = "livré en recette"
        with self.assertRaises(WeeklyError):
            self.model()
        source["status"] = "superseded"
        with self.assertRaises(WeeklyError):
            self.model()

    def test_evidence_actor_privacy_injection_and_self_containment(self):
        source = next(r for r in self.prep["records"] if r["id"] == IDS[0])
        source.update(notes="<img src=x onerror=alert(1)>", evidence_level="hypothesis")
        self.payload["subjects"][IDS[0]]["changed"] = {"record": IDS[0], "field": "notes"}
        self.payload["subjects"][IDS[0]]["this_week"] = []
        renderer = Renderer(self.model())
        public, private = renderer.public().encode(), renderer.notes().encode()
        audit_page(public, self.prep)
        audit_page(private, self.prep, private=True)
        self.assertIn(b"&lt;img", public)
        self.assertIn("Hypothèse", public.decode())
        self.assertIn("selon le tech lead", public.decode())
        self.assertNotIn(b"notes.html", public)
        self.assertNotIn("8,5", public.decode())
        self.assertIn("8,5", private.decode())
        decision = next(r for r in self.prep["records"] if r["id"] == "D-2026-007")
        decision["title"] += " par Le sponsor"
        with self.assertRaises(WeeklyError):
            self.model()

    def test_a_subject_shows_its_clients_only_when_it_names_some_all_of_them_in_a_word_and_a_po_who_lists_none_never_sees_the_word(self):
        next(r for r in self.prep["records"] if r["id"] == IDS[2])["clients"] = []
        public = Renderer(self.model()).public()
        who = lambda identifier: re.search(f'href="#sujet-{identifier}"><span class="who"><span class="nm">[^<]*</span><span class="client">([^<]*)</span>', public)[1]
        self.assertEqual(("Tous les clients", "Harbour Bank", ""), (who(IDS[0]), who(IDS[1]), who(IDS[2])), "the clients of each subject")
        self.prep["settings"]["clients"] = []
        for r in self.prep["records"]:
            if r["type"] == "subject":
                r["clients"] = []
        public = Renderer(self.model()).public()
        self.assertNotRegex(unescape(re.sub(r"(?s)<(script|style)\b.*?</\1>|<[^>]+>", " ", public)), "(?i)client", "the presentation names clients")

    def test_plan_capacity_other_points_and_pending_sort(self):
        model = self.model()
        self.assertEqual(model["plan_until"], "2026-11-30")
        self.assertEqual(model["next_weekly"], "2026-12-01")
        self.assertTrue(all("2026-11-24" <= c["due_date"] <= "2026-11-30" for c in model["agreed"]))
        self.assertEqual(model["decisions"][0]["id"], "D-2026-007")
        self.payload["other_points"] = ["one", "two", "three", "four"]
        with self.assertRaises(WeeklyError):
            self.model()
        self.payload["other_points"] = []
        self.payload["capacity"] = {"text": ""}
        with self.assertRaises(WeeklyError):
            self.model()

    def test_prior_agreements_and_no_inferred_new_commitments(self):
        model = self.model()
        self.assertEqual([o["done"] for o in model["outcomes"]], [True, True, False])
        self.assertEqual(len(model["proposed"]), 2)
        self.payload["proposed"] = [{"record": "C-2026-010", "field": "title"}]
        with self.assertRaises(WeeklyError):
            self.model()

    def test_plan_results_are_source_bound_and_unprovided_results_stay_unknown(self):
        rendered = Renderer(self.model()).public()
        self.assertIn("Coût mensuel du pilote estimé.", rendered)
        self.assertIn("Résultat attendu :", rendered)
        self.assertIn("Responsable à fixer", rendered)
        self.assertIn("1 heure</b>", rendered)
        self.payload["plan_results"] = {}
        self.assertIn("non précisé dans les éléments disponibles.", Renderer(self.model()).public())
        self.payload["plan_results"] = {"C-2026-010": {"record": IDS[0], "field": "notes"}}
        with self.assertRaises(WeeklyError):
            self.model()
        self.payload["plan_results"] = {"missing-step": {"record": IDS[0], "field": "notes"}}
        with self.assertRaises(WeeklyError):
            self.model()

    def test_next_subject_milestone_is_not_limited_to_the_four_week_plan(self):
        subject = next(r for r in self.prep["records"] if r["id"] == IDS[5])
        subject.update(next_step="Revue trimestrielle", next_date="2027-02-12", next_date_confirmed=False)
        model = self.model()
        milestone = next(s for s in model["subjects"] if s["id"] == IDS[5])["milestone"]
        self.assertEqual(milestone["date"], "2027-02-12")
        self.assertFalse(milestone["confirmed"])
        self.assertNotIn("2027-02-12", [m["date"] for m in model["milestones"]])

    def test_a_committee_of_the_calendar_may_fall_on_the_day_of_a_record(self):
        day = self.model()["milestones"][0]["date"]
        self.prep["calendar_milestones"] = [{"date": day, "title": "Comité de pilotage", "record": None, "calendar": True, "subject": None}]
        model = self.model()
        self.assertIn("Comité de pilotage", [m["title"] for m in model["milestones"] if m["date"] == day])
        self.assertIn("Comité de pilotage", Renderer(model).public())

    def test_previous_outcome_follows_replacement_without_inventing_completion(self):
        original = next(r for r in self.prep["records"] if r["id"] == "C-2026-006")
        original.update(status="superseded", superseded_by="C-2026-099")
        self.prep["records"].append(record("commitment", "C-2026-099", "Dossier de revue remis", subject=IDS[1], status="done", owner="L'architecte"))
        result = self.model()["outcomes"][-1]
        self.assertTrue(result["done"])
        self.assertEqual(result["record"], "C-2026-099")
        self.prep["records"].pop()
        result = self.model()["outcomes"][-1]
        self.assertFalse(result["known"])
        self.assertFalse(result["done"])

    def test_quiet_volume_gaps_english_and_original_palette(self):
        for name in ("quiet", "empty", "overflow", "gaps", "english", "heavy"):
            prep, payload = case(name)
            model = build(prep, payload)
            public = Renderer(model).public().encode("utf-8")
            audit_page(public, prep)
            if name == "quiet":
                self.assertTrue(all(s["word"] == "quiet" for s in model["subjects"]))
            if name == "overflow":
                self.assertEqual(len(model["subjects"]), 12)
            if name == "gaps":
                self.assertIn("Non mesuré", public.decode())
                self.assertIn("Non fixé", public.decode())
                self.assertIn('class="unconfirmed"', public.decode())
            if name == "empty":
                self.assertIn("Aucune décision à prendre.", public.decode())
                self.assertIn("Aucune étape prévue", public.decode())
            if name == "english":
                self.assertIn('<html lang="en">', public.decode())
        renderer = Renderer(self.model(), ":root { --heading: #17335a; --accent: #165f9a; --done: #207a46; }")
        self.assertIn("--heading: #17335a", renderer.public())
        self.assertIn("--heading: #17335a", renderer.notes())
        with self.assertRaises(WeeklyError):
            Renderer(self.model(), ":root { --heading: url(https://example.invalid/x.png); }").public()


class PersistenceContract(unittest.TestCase):
    def setUp(self):
        self.ws, self.payload = install_fixture(self)
        self.kit = Weekly(self.ws)

    def prepare_write(self, since="2026-11-17", now=NOW):
        info = json.loads(reg(self.ws, "weekly", "prepare", since, now=now).strip())
        prep = self.kit.preparation(info["run"])
        self.payload["run"] = info["run"]
        atomic(self.ws / "state/weekly.json", json_bytes(self.payload))
        atomic(self.ws / f"views/weekly/{prep['date']}.md", demo_synthesis(prep, self.payload["capacity"]).encode("utf-8"))
        reg(self.ws, "verify", f"views/weekly/{prep['date']}.md", now=now)
        reg(self.ws, "weekly", "write", now=now)
        return prep

    def test_normal_commands_verifiers_and_unchanged_original_export(self):
        before = (self.ws / "state/proposal.json").read_bytes()
        self.assertIn("0 error(s)", reg(self.ws, "check"))
        prep = self.prepare_write()
        self.kit.verify(prep["date"])
        self.assertIn('"verified":true', reg(self.ws, "weekly", "verify", prep["date"]).replace(" ", ""))
        for name in ("presentation.html", "notes.html", "manifest.json"):
            self.assertTrue((self.ws / "views/weekly/2026-11-24" / name).is_file(), name)
        self.assertTrue((self.ws / "state/weekly-history/2026-11-24.json").is_file())
        self.assertEqual((self.ws / "state/proposal.json").read_bytes(), before)
        self.assertIn(prep["stamp"], (self.ws / "views/weekly/2026-11-24.md").read_text(encoding="utf-8"))

    def test_a_weekly_written_before_the_switch_to_python_still_verifies_and_one_prepared_before_it_is_prepared_again(self):
        # The weekly's tools as a workspace held them before the switch (#81), which removed its two
        # helpers in PowerShell: a preparation carries a fingerprint of every file of tools/weekly.
        helpers = [self.ws / "tools/weekly/shared.ps1", self.ws / "tools/weekly/workload-functions.ps1"]
        for path in helpers:
            atomic(path, b"# A helper of the weekly in Windows PowerShell 5.1.\n")
        run("git", "-C", str(self.ws), "add", "-A")
        run("git", "-C", str(self.ws), "commit", "-qm", "Install PO Kit before the switch")
        prep = self.prepare_write()
        info = json.loads(reg(self.ws, "weekly", "prepare", "2026-11-17").strip())

        for path in helpers:
            path.unlink()
        run("git", "-C", str(self.ws), "commit", "-qam", "Update PO Kit")

        self.assertNotEqual(prep["fingerprint"], self.kit.fingerprint(), "the update changed the fingerprint of the weekly's tools")
        self.assertIn('"verified":true', reg(self.ws, "weekly", "verify", prep["date"]).replace(" ", ""))
        self.payload["run"] = info["run"]
        atomic(self.ws / "state/weekly.json", json_bytes(self.payload))
        self.assertIn("prepare again", reg(self.ws, "weekly", "write", success=False))
        self.prepare_write()
        self.assertIn('"verified":true', reg(self.ws, "weekly", "verify", prep["date"]).replace(" ", ""))

    def test_a_changed_register_fails_current_verification_and_passes_historical(self):
        prep = self.prepare_write()
        path = self.ws / "register/commitments/2026/C-2026-008.json"
        changed = json.loads(path.read_text(encoding="utf-8"))
        changed["notes"] = "Coût mensuel du pilote estimé, revu."
        atomic(path, json_bytes(changed))
        run("git", "-C", str(self.ws), "commit", "-qam", "Fictional change after the weekly")
        with self.assertRaisesRegex(WeeklyError, "earlier register"):
            self.kit.verify(prep["date"])
        self.assertIn("not verified", reg(self.ws, "weekly", "verify", prep["date"], success=False))
        self.kit.verify(prep["date"], current=False)
        self.assertIn('"historical":true', reg(self.ws, "weekly", "verify", prep["date"], "--historical").replace(" ", ""))

    def test_a_synthesis_that_fails_verification_writes_no_presentation(self):
        info = json.loads(reg(self.ws, "weekly", "prepare", "2026-11-17").strip())
        prep = self.kit.preparation(info["run"])
        self.payload["run"] = info["run"]
        atomic(self.ws / "state/weekly.json", json_bytes(self.payload))
        synthesis = demo_synthesis(prep, self.payload["capacity"]).replace("[C-2026-008]", "[C-2099-999]")
        atomic(self.ws / "views/weekly/2026-11-24.md", synthesis.encode("utf-8"))
        reg(self.ws, "weekly", "write", success=False)
        self.assertFalse((self.ws / "views/weekly/2026-11-24").exists())
        failure = json.loads((self.ws / "state/weekly-failures/2026-11-24.json").read_text(encoding="utf-8"))
        self.assertFalse(failure["current"])
        self.assertTrue(failure["reason"])

    def test_failed_regeneration_quarantines_current_and_preserves_recovery(self):
        self.prepare_write()
        public = (self.ws / "views/weekly/2026-11-24/presentation.html").read_bytes()
        self.payload["subjects"][IDS[0]]["changed"]["record"] = "C-2099-999"
        atomic(self.ws / "state/weekly.json", json_bytes(self.payload))
        reg(self.ws, "weekly", "write", success=False)
        self.assertFalse((self.ws / "views/weekly/2026-11-24").exists())
        archived = list((self.ws / "state/weekly-archives").glob("*/presentation.html"))
        self.assertEqual(archived[0].read_bytes(), public)
        self.assertIn("C-2099-999", (self.ws / "state/weekly-failures/2026-11-24.json").read_text(encoding="utf-8"))

    def test_the_private_notes_stay_out_of_the_public_presentation(self):
        self.prepare_write()
        folder = self.ws / "views/weekly/2026-11-24"
        public = (folder / "presentation.html").read_text(encoding="utf-8")
        private = (folder / "notes.html").read_text(encoding="utf-8")
        # Who decides each decision, what to ask and the notes' own headings are in the notes only.
        said = json.loads((TOOLS / "weekly/labels/fr.json").read_text(encoding="utf-8"))
        for line in (said["private"], said["ask"], said["to_sponsor"], said["previous_agreed"], "Le sponsor"):
            self.assertIn(line, private, line)
            self.assertNotIn(line, public, line)
        self.assertNotIn("notes.html", public)

    def test_stale_settings_and_changed_html_are_not_current(self):
        prep = self.prepare_write()
        public = self.ws / "views/weekly/2026-11-24/presentation.html"
        public.write_bytes(public.read_bytes() + b"<!-- edited -->")
        with self.assertRaises(WeeklyError):
            self.kit.verify(prep["date"])
        public.write_bytes(public.read_bytes().replace(b"<!-- edited -->", b""))
        settings = json.loads((self.ws / "settings.json").read_text(encoding="utf-8"))
        settings["stages"][0]["weight"] = 2
        atomic(self.ws / "settings.json", json_bytes(settings))
        with self.assertRaises(WeeklyError):
            self.kit.verify(prep["date"])
        reg(self.ws, "weekly", "write", success=False)
        self.assertFalse(public.exists())

    def test_reinstall_preserves_owner_files_and_the_weekly(self):
        self.prepare_write()
        protected = [p for folder in ("register", "state", "views") for p in (self.ws / folder).rglob("*") if p.is_file()]
        protected += [self.ws / "settings.json", self.ws / "connections.json"]
        before = {p: p.read_bytes() for p in protected}
        skills = self.ws.parent / "skills"
        result = install(KIT, "-Workspace", self.ws, "-SkillsFolder", skills, env=dict(os.environ, **IDENTITY))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual({p: p.read_bytes() for p in protected}, before)
        self.assertIn("weekly prepare", (skills / "po-kit-prepare-weekly/SKILL.md").read_text(encoding="utf-8"))
        self.kit.verify("2026-11-24")

    def test_stages_use_normal_proposal_validation_and_morning_links(self):
        pending = {"operations": [{"op": "update", "id": IDS[0], "interpreted": True, "fields": {"passed_stages": [STAGES[0], "not a stage"]}, "source": {"where": "fixture PO", "read_on": "2026-11-24"}}]}
        atomic(self.ws / "state/proposal.json", json_bytes(pending))
        self.assertIn("configured stages", reg(self.ws, "preview", success=False))
        reg(self.ws, "morning")
        before = unescape((self.ws / "views/morning.html").read_text(encoding="utf-8"))
        self.assertIn("Préparer le point", before)
        self.prepare_write()
        reg(self.ws, "morning")
        after = (self.ws / "views/morning.html").read_text(encoding="utf-8")
        self.assertIn("weekly/2026-11-24/presentation.html", after)
        self.assertIn("weekly/2026-11-24/notes.html", after)

    def test_valid_stage_change_passes_preview_apply_and_is_exported(self):
        pending = {"operations": [{"op": "update", "id": IDS[3], "interpreted": True,
                   "fields": {"passed_stages": STAGES[:2], "current_stage": STAGES[2]},
                   "source": {"where": "fixture PO", "read_on": "2026-11-24"}}]}
        atomic(self.ws / "state/proposal.json", json_bytes(pending))
        reg(self.ws, "preview")
        reg(self.ws, "apply")
        changed = json.loads((self.ws / "register/subjects" / (IDS[3] + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(changed["passed_stages"], STAGES[:2])
        self.assertTrue(any(h["field"] == "passed_stages" for h in changed["history"]))
        # Today's change is outside the closed reporting week, while progress is current.
        self.payload["subjects"][IDS[3]].pop("changed")
        self.payload["subjects"][IDS[3]]["this_week"] = []
        prep = self.prepare_write()
        model = build(prep, self.payload)
        self.assertEqual(next(s for s in model["subjects"] if s["id"] == IDS[3])["percent"], 33)
        self.assertIn("0 error(s)", reg(self.ws, "check"))

    def test_archived_completed_week_is_retained_for_the_next_week_and_same_day_regeneration(self):
        previous = self.prepare_write()
        previous_history = (self.ws / "state/weekly-history/2026-11-24.json").read_bytes()
        invalid = deepcopy(self.payload)
        invalid["subjects"][IDS[0]]["changed"]["record"] = "C-2099-999"
        atomic(self.ws / "state/weekly.json", json_bytes(invalid))
        reg(self.ws, "weekly", "write", success=False)
        self.assertFalse((self.ws / "views/weekly/2026-11-24").exists())
        path = self.ws / "register/commitments/2026/C-2026-008.json"
        done = json.loads(path.read_text(encoding="utf-8"))
        done.update(status="done", date_of_fact="2026-11-26", date_updated="2026-11-26",
                    history=[{"field": "status", "previous": "open", "new": "done", "date": "2026-11-26", "source": {"where": "fixture PO", "read_on": "2026-11-26"}}])
        atomic(path, json_bytes(done))
        run("git", "-C", str(self.ws), "add", "--", "register")
        run("git", "-C", str(self.ws), "commit", "-qm", "Fictional next-week completion")
        self.payload.update(subjects={IDS[1]: {"changed": {"record": done["id"], "field": "title"},
                            "this_week": [{"record": done["id"], "field": "title"}], "next": [], "blocking": []}},
                            proposed=[], decisions={}, plan_results={}, capacity={"none": True}, other_points=[])
        for _ in range(2):
            current = self.prepare_write(since="2026-11-24", now="2026-12-01T09:00:00+07:00")
            self.assertEqual(current["previous"]["run"], previous["run"])
            outcomes = build(current, self.payload)["outcomes"]
            self.assertEqual(len(outcomes), 4)
            self.assertEqual(sum(o["done"] for o in outcomes), 1)
            self.kit.verify("2026-12-01")
        self.assertEqual((self.ws / "state/weekly-history/2026-11-24.json").read_bytes(), previous_history)


if __name__ == "__main__":
    unittest.main()
