"""Every program of the kit prints UTF-8, whatever the console's code page (#70): a title such as
"Réunion d'équipe → démo" comes out whole from each program, started as the kit starts it, in what it
prints and in what it says when it stops. The same mistake reached a tool three times (#58).

The console here prints in code page 850, which holds the accent at another byte and no arrow, set
through PYTHONIOENCODING so that the check holds on any machine: a program that prints in the
console's code page garbles the accent and stops on the arrow, or writes it as an escape. Each
program starts with the Python the tests run on; the workspace's own folder is named after the
title, so that a path the kit prints carries it too."""
import json
import os
import re
import subprocess
import sys
import unittest

from helpers import KIT_ROOT, new_workspace

sys.dont_write_bytecode = True
TITLE = "Réunion d'équipe → démo"
CONSOLE = dict({name: value for name, value in os.environ.items() if name not in ('PYTHONUTF8', 'PYTHONIOENCODING')},
               PYTHONIOENCODING='cp850')
NOW = '2026-03-02T08:30:00+01:00'
TODAY = NOW[:10]

# Every program of the kit, as the kit starts it. A program the agent or the PO starts prints UTF-8
# itself; a program the kit starts is given UTF-8 by the program that starts it.
CHECKED = {
    'workspace-template/tools/po.py': 'the launcher: the agent starts it, through uv',
    'workspace-template/tools/register.py': 'the register tool and its commands: the launcher starts it',
    'workspace-template/tools/morning/model.py': 'the day plan tool: dayplan starts it, and the launcher at a save',
    'workspace-template/tools/morning/runtime.py': 'the day page server: morningview starts it',
    'workspace-template/tools/weekly/tool.py': "the weekly's tool: weekly starts it, and morning to check today's weekly",
    'workspace-template/tools/source_readiness.py': "the source set-up: readiness and apply start it, and the daily's helper",
    'workspace-template/tools/review.py': "the daily's helper: the agent starts it, through uv",
    'workspace-template/tools/problem_report.py': 'the problem report: the agent starts it, through uv',
    'workspace-template/tools/install.py': 'the installer: the PO starts it, through uv',
    'workspace-template/tools/restore.py': 'the restore on a new computer: the agent starts it, through uv',
    'scenarios/run.py': 'the scenario runner: started through uv',
    'scenarios/connected_tools.py': 'the fictional tools of a scenario: the agent starts it, through uv',
    'scenarios/new_computer.py': "the guard of a scenario's new computer: the agent's hook starts it",
}
NOT_CHECKED = {
    'workspace-template/tools/morning/render.py':
        'no program starts it since #66, as morning calls the layout of the day page directly; it stays as it is, '
        'since the day page carries a fingerprint of this file',
    'workspace-template/tools/weekly/email_visual.py':
        "the weekly's one-slide visual, the one program with packages: the agent starts it through uv, and it prints its "
        'result as ASCII JSON',
}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


class Printed:
    """What a program printed, read as UTF-8, and its exit code."""
    def __init__(self, done):
        self.code = done.returncode
        self.out = done.stdout.decode('utf-8', 'replace')
        self.err = done.stderr.decode('utf-8', 'replace')

    def __str__(self):
        return f'exit {self.code}\n--- printed\n{self.out}\n--- errors\n{self.err}'


def start(program, *args, cwd=None, env=None):
    """Starts a program of the kit with the Python of the tests, on the console of code page 850."""
    return Printed(subprocess.run([sys.executable, '-B', str(program), *map(str, args)], capture_output=True,
                                  env=dict(CONSOLE, **(env or {})), cwd=cwd))


class Utf8OutputTests(unittest.TestCase):
    def setUp(self):
        workspace = new_workspace(self)
        self.ws = workspace.rename(workspace.parent / TITLE)

    def launch(self, *args):
        """A command through the launcher, as the agent starts it."""
        return start(self.ws / 'tools' / 'po.py', *args, '-Now', NOW)

    def calendar(self, *meetings):
        """Today's calendar snapshot, read this morning."""
        connections = json.loads((self.ws / 'connections.json').read_text(encoding='utf-8'))
        connections['calendar'] = {'mode': 'folder', 'folder': 'exports/calendar'}
        write(self.ws / 'connections.json', connections)
        write(self.ws / 'state' / 'calendar.json', {'read_at': f'{TODAY}T07:05:00+01:00', 'from': '2026-02-27', 'to': '2026-03-16',
                                                    'meetings': list(meetings), 'absences': []})

    def test_the_register_tool_names_whole_the_steering_committee_to_prepare_through_the_launcher_and_alone(self):
        self.calendar({'start': f'{TODAY}T14:00:00+01:00', 'end': f'{TODAY}T15:00:00+01:00', 'title': f'Steering committee: {TITLE}',
                       'status': 'accepted', 'attendees': ['The sponsor']})

        for printed in (self.launch('steering'), start(self.ws / 'tools' / 'register.py', 'steering', '-Now', NOW)):
            self.assertEqual(0, printed.code, printed)
            self.assertIn(f'Steering committee to prepare: Steering committee: {TITLE} on {TODAY}', printed.out, printed)

    def test_the_day_plan_tool_prints_a_block_whole_and_names_whole_the_file_it_cannot_read(self):
        candidate = self.ws.parent / 'plan.json'
        write(candidate, {'date': TODAY, 'start': '09:00', 'end': '17:00', 'blocks': [
            {'id': 'demo', 'kind': 'task', 'start': '09:00', 'end': '10:00', 'title': TITLE, 'success': 'The demo is ready.'},
            {'id': 'lunch', 'kind': 'break', 'start': '12:00', 'end': '13:00', 'title': 'Lunch'},
            {'id': 'margin', 'kind': 'buffer', 'start': '16:00', 'end': '17:00', 'title': 'Margin'}]})

        printed = self.launch('dayplan', 'preview', candidate)
        self.assertEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.out, printed)

        # A plan given as a folder: the error names it, in the workspace's folder.
        printed = self.launch('dayplan', 'preview', self.ws / 'state')
        self.assertNotEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.err, printed)

    def test_the_weekly_tool_says_whole_why_a_weekly_does_not_verify_to_the_weekly_and_to_the_morning(self):
        # Today's weekly holds the title twice where a name is given once.
        manifest = self.ws / 'views' / 'weekly' / TODAY / 'manifest.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(f'{{"{TITLE}": 1, "{TITLE}": 2}}\n', encoding='utf-8')
        said = f'Duplicate JSON key: {TITLE}.'

        printed = self.launch('weekly', 'verify', TODAY)
        self.assertEqual(1, printed.code, printed)
        self.assertIn(said, printed.err, printed)

        # The morning checks today's weekly for the PO's weekly of the day, and stops on what it says.
        self.calendar({'start': f'{TODAY}T10:00:00+01:00', 'end': f'{TODAY}T11:00:00+01:00', 'title': 'PO weekly',
                       'status': 'accepted', 'attendees': ['The sponsor'], 'kind': 'weekly'})
        printed = self.launch('morning')
        self.assertEqual(1, printed.code, printed)
        self.assertIn(said, printed.err, printed)

    def test_the_source_set_up_names_whole_the_proof_it_cannot_read(self):
        # A proof given as a folder: the error names it, in the workspace's folder.
        printed = self.launch('readiness', 'capability', self.ws / 'state')

        self.assertEqual(1, printed.code, printed)
        self.assertIn(TITLE, printed.err, printed)

    def test_the_dailys_helper_prints_the_calendar_whole_and_names_whole_the_draft_it_cannot_read(self):
        helper = self.ws / 'tools' / 'review.py'
        self.calendar({'start': f'{TODAY}T14:00:00+01:00', 'end': f'{TODAY}T14:45:00+01:00', 'title': TITLE,
                       'status': 'accepted', 'attendees': ['The tech lead']})

        printed = start(helper, 'context', cwd=self.ws)
        self.assertEqual(0, printed.code, printed)
        self.assertIn(f'"title": "{TITLE}"', printed.out, printed)

        # A draft given as a folder: the error names it, in the workspace's folder.
        printed = start(helper, 'append', self.ws / 'state', '--expected-proposal-hash', 'absent', cwd=self.ws)
        self.assertNotEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.err, printed)

        # The source set-up the helper starts finds a folder where its state is: the helper gives
        # back whole what it said.
        (self.ws / 'state' / 'source-readiness.json').mkdir()
        printed = start(helper, 'begin', '--at', NOW, cwd=self.ws)
        self.assertNotEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.err, printed)

    def test_the_problem_report_names_whole_the_file_it_wrote(self):
        printed = start(self.ws / 'tools' / 'problem_report.py', '--step', 'apply', '--error-file', self.ws / 'none.txt', cwd=self.ws)

        self.assertEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.out, printed)

    def test_the_day_page_server_names_whole_the_file_it_cannot_read(self):
        # The server's own record is no file: the error names it, in the workspace's folder.
        (self.ws / 'state' / 'morning-runtime.json').mkdir(parents=True)

        printed = self.launch('morningview', 'status')

        self.assertNotEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.err, printed)

    def test_the_installer_prints_the_workspace_folder_whole(self):
        # The installer commits as whoever git knows on the machine; a test machine may know nobody.
        identity = {'GIT_AUTHOR_NAME': 'PO Kit tests', 'GIT_COMMITTER_NAME': 'PO Kit tests',
                    'GIT_AUTHOR_EMAIL': 'tests@example.com', 'GIT_COMMITTER_EMAIL': 'tests@example.com'}
        workspace, skills = self.ws.parent / 'installed' / TITLE, self.ws.parent / 'skills'

        printed = start(KIT_ROOT / 'workspace-template' / 'tools' / 'install.py', '-Workspace', workspace, '-SkillsFolder', skills,
                        env=identity)

        self.assertEqual(0, printed.code, printed)
        self.assertIn(f'Workspace: {workspace}', printed.out, printed)

    def test_the_restore_on_a_new_computer_names_whole_the_backup_it_cannot_find(self):
        printed = start(KIT_ROOT / 'workspace-template' / 'tools' / 'restore.py', '-Workspace', self.ws.parent / 'restored',
                        '-SkillsFolder', self.ws.parent / 'skills', self.ws.parent / f'{TITLE}.zip')

        self.assertEqual(1, printed.code, printed)
        self.assertIn(TITLE, printed.out, printed)

    def test_the_scenario_runner_names_whole_a_scenario_it_cannot_find(self):
        printed = start(KIT_ROOT / 'scenarios' / 'run.py', '-Agent', 'no agent is started', TITLE)

        self.assertEqual(1, printed.code, printed)
        self.assertIn(f"no scenario '{TITLE}'", printed.out, printed)

    def test_the_fictional_tools_of_a_scenario_name_whole_their_items(self):
        folder = self.ws.parent / 'connected'
        write(folder / 'tools.json', [{'tool': 'shelf', 'what': 'documents', 'items': {TITLE: 'Text'}}])
        (folder / 'tools.py').write_bytes((KIT_ROOT / 'scenarios' / 'connected_tools.py').read_bytes())
        printed = start(folder / 'tools.py', 'search', 'shelf')

        self.assertEqual(0, printed.code, printed)
        self.assertIn(TITLE, printed.out, printed)

    def test_the_guard_of_a_new_computer_names_whole_the_place_it_refuses(self):
        computer = self.ws.parent / 'computer'
        computer.mkdir()
        (computer / 'guard.py').write_bytes((KIT_ROOT / 'scenarios' / 'new_computer.py').read_bytes())
        asked = {'tool_name': 'Read', 'tool_input': {'file_path': f'~/{TITLE}'}}
        printed = subprocess.run([sys.executable, computer / 'guard.py'], input=json.dumps(asked, ensure_ascii=False).encode('utf-8'),
                                 capture_output=True, env=CONSOLE)

        self.assertEqual(2, printed.returncode, printed)
        self.assertIn(TITLE, printed.stderr.decode('utf-8'), printed)
        # Read in the console's code page and printed in it, the title comes out whole all the same: its record tells.
        self.assertIn(TITLE, (computer / 'guard.log').read_text(encoding='utf-8'))


class EveryProgramTests(unittest.TestCase):
    def test_every_program_of_the_kit_is_checked_above_or_says_why_not(self):
        found = {path.relative_to(KIT_ROOT).as_posix() for folder in ('workspace-template', 'scenarios')
                 for path in (KIT_ROOT / folder).rglob('*.py')
                 if re.search(r'^if __name__ == [\'"]__main__[\'"]:', path.read_text(encoding='utf-8'), re.M)}
        self.assertEqual(set(CHECKED) | set(NOT_CHECKED), found)


if __name__ == '__main__':
    unittest.main()
