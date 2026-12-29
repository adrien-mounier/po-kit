"""One command installs or updates the kit without touching data, with what the installer in Python
brings that the old one did not: it stops with its reason when git is missing, and it prints the PO's
own folder names whole, accents included, whatever the console.

Every test installs into temporary folders, given explicitly: the installer has no default location,
so a test cannot reach the machine's real skills folder or a real workspace."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

from helpers import (IDENTITY, KIT, OLD_KIT_ENV, committed, edit_json, git, install, link, old_kit, read_json, read_view, set_proposal,
                     snapshot, start, subject_operation, succeeded, temporary_folder, without_identity, write_file, write_json)

sys.dont_write_bytecode = True


def install_target(test):
    """Where a test installs: a workspace location and a skills folder, neither created yet. The
    spaces are deliberate: the PO's own folders often hold one."""
    root = temporary_folder(test) / 'install target'
    return root / 'Example Bank workspace', root / 'agent skills'


def new_kit(test):
    """A clone of the kit under test as a machine holds it: what the installer needs, under version
    control. A test changes it at will, and saves it as a version before installing from it."""
    kit = temporary_folder(test) / 'kit'
    kit.mkdir()
    for part in ('workspace-template', 'routines'):
        shutil.copytree(KIT / part, kit / part)
    git(kit, 'init', '-q')
    git(kit, 'config', 'core.autocrlf', 'false')
    return kit


def save_kit(kit, version):
    """Commits the kit as it stands and tags it with its version."""
    git(kit, 'add', '-A')
    git(kit, 'commit', '-q', '--allow-empty', '-m', f'Version {version}')
    git(kit, 'tag', version)


def installed(kit, workspace, skills, env=None):
    """Runs the installer of a kit once, as whoever the tests commit as unless env says otherwise."""
    return install(kit, '-Workspace', workspace, '-SkillsFolder', skills, env=env or dict(os.environ, **IDENTITY))


def append(path, text):
    with open(path, 'ab') as file:
        file.write(text.encode('utf-8'))


def tools_snapshot(folder):
    """The register tool and the record definitions under a folder, without the recorded kit version."""
    return snapshot(folder, leave_out=('kit-version.txt',))


def routine_snapshot(folder):
    """The files of a routine under a folder, without the mark the installer leaves in what it installs."""
    return snapshot(folder, leave_out=('installed-by-po-kit.txt',))


def data_snapshot(workspace):
    """Every file of the workspace that the kit does not own."""
    return {name: data for name, data in snapshot(workspace, leave_out=()).items()
            if not name.startswith('tools/') and name not in ('AGENTS.md', 'CLAUDE.md', '.gitignore')}


def machine(test):
    """The home folder of a machine of its own, with no cloud service, and the environment it gives."""
    home = temporary_folder(test) / 'home'
    home.mkdir()
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith('ONEDRIVE')}
    return home, dict(env, HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / 'roaming'), LOCALAPPDATA=str(home / 'local'), **IDENTITY)


@dataclass
class Story:
    kit: Path
    workspace: Path
    skills: Path
    data_before: dict
    status_before: str
    run: subprocess.CompletedProcess


def updated_workspace(test):
    """The story of an update: version 1 of the kit is installed, the workspace fills up over weeks of
    use, the kit moves to version 2, and the installer is run again."""
    kit = new_kit(test)
    template = kit / 'workspace-template'
    write_file(template / 'tools' / 'commands' / 'retired.py', '# retired: a command that version 2 drops.\n')
    write_file(kit / 'routines' / 'po-kit-collect' / 'SKILL.md', '# Collect, version 1\n')
    write_file(kit / 'routines' / 'po-kit-collect' / 'reference' / 'retired.md', 'A reference that version 2 drops.\n')
    write_file(template / 'tools' / 'weekly' / 'retired.js', '// retired: a file of the weekly layer that version 2 drops.\n')
    save_kit(kit, 'v1')
    workspace, skills = install_target(test)
    first = installed(kit, workspace, skills)
    if first.returncode:
        raise AssertionError(f'version 1 did not install: {first.stdout}')

    # Saved in the history of the workspace, as the register tool saves what it writes.
    steering = 'Comité de pilotage'
    write_file(workspace / 'register' / 'subjects' / 'mobile-onboarding.json', '{\r\n  "id": "mobile-onboarding",\r\n  "title": "Mobile onboarding"\r\n}\r\n')
    write_file(workspace / 'register' / 'commitments' / '2026' / '2026-001.json', f'{{ "id": "2026-001", "title": "Present the demo to the {steering}" }}\n')
    write_file(workspace / 'inbox' / 'done' / '2026-02' / '2026-02-27 tech lead.md', 'The tech lead will present the demo.\n')
    write_file(workspace / 'views' / 'portfolio.md', '# Portfolio view\r\n')
    write_file(workspace / 'views' / 'check-report.md', '# Check report\n')
    write_file(workspace / 'views' / 'weekly' / '2026-03-02.md', '# Weekly synthesis\n')
    write_file(workspace / 'state' / 'last-collect.json', '{ "notes": "2026-03-02T08:00:00+01:00" }\n')
    write_file(workspace / 'state' / 'unclassified.md', '- A mail about the opening hours of a branch.\n')
    write_file(workspace / 'templates' / 'intake-en.md', '# Use case request {title} [{id}]\n')
    # What the layers of the work machine write: the day page, the day plan, the weekly
    # presentation, the daily review, capture and the source set-up. Some of it git ignores.
    for file in LAYERS_WROTE:
        write_file(workspace / file, f"Written by the PO's use of {file}.\n")
    # A line the PO added to the workspace's .gitignore, and a file it keeps out of the history.
    append(workspace / '.gitignore', 'state/po-scratch/\n')
    write_file(workspace / 'state' / 'po-scratch' / 'draft.txt', 'A draft the PO keeps out of the history.\n')
    git(workspace, 'add', '-A')
    git(workspace, 'commit', '-q', '-m', 'Apply proposal: 2 operation(s)')

    # Not saved yet: a note to collect, a pending proposal, and what the PO edited by hand.
    write_file(workspace / 'inbox' / f'2026-03-03 {steering}.md', 'The sponsor wants the demo moved to April.\r\n')
    set_proposal(workspace, {'operations': [subject_operation()]})
    settings = read_json(workspace / 'settings.json')
    settings['gates'] = ['architecture review']
    settings['sponsor']['name'] = 'The sponsor'
    write_json(workspace / 'settings.json', settings)
    connections = read_json(workspace / 'connections.json')
    connections['mail'] = {'mode': 'folder', 'folder': 'mail-export'}
    write_json(workspace / 'connections.json', connections)

    # Version 2 of the kit changes the register tool, the rules, the routines and a default setting.
    append(template / 'tools' / 'register.py', '# Changed by version 2.\r\n')
    write_file(template / 'tools' / 'commands' / 'added.py', '# added: a command that version 2 brings.\n')
    (template / 'tools' / 'commands' / 'retired.py').unlink()
    append(template / 'AGENTS.md', '\nA rule added by version 2.\n')
    append(template / '.gitignore', 'state/added-by-version-2.tmp\n')
    defaults = read_json(template / 'settings.json')
    defaults['per_source_cap'] = 80
    write_json(template / 'settings.json', defaults)
    write_file(kit / 'routines' / 'po-kit-collect' / 'SKILL.md', '# Collect, version 2\n')
    shutil.rmtree(kit / 'routines' / 'po-kit-collect' / 'reference')
    write_file(kit / 'routines' / 'weekly-synthesis' / 'SKILL.md', '# Weekly synthesis\n')
    # And the layers of the work machine: their tools, routines and references.
    for file in LAYERS_TOOLS:
        append(template / 'tools' / file, '# Changed by version 2.\n')
    (template / 'tools' / 'weekly' / 'retired.js').unlink()
    for file in ('po-kit-start-daily/SKILL.md', 'po-kit-capture.md', 'po-kit-ask-about-project/SKILL.md', 'po-kit-day-preparation.md'):
        append(kit / 'routines' / file, '\nChanged by version 2.\n')
    save_kit(kit, 'v2')

    data_before, status_before = data_snapshot(workspace), git(workspace, 'status', '--porcelain')
    return Story(kit, workspace, skills, data_before, status_before, installed(kit, workspace, skills))


LAYERS_WROTE = ('views/morning.html', 'views/weekly/2026-03-02/presentation.html', 'views/weekly/2026-03-02/notes.html',
                'views/weekly/2026-03-02/manifest.json', 'state/weekly-preparations/run-1.json', 'state/day-plan.json',
                'state/day-progress.json', 'state/morning-view.json', 'state/morning-update.json', 'state/daily-review.json',
                'state/daily-review-history.jsonl', 'state/daily-review/review-1/summary.json', 'state/capture-draft.json',
                'state/chat-map.json', 'state/source-readiness.json', 'state/operation.lock')
LAYERS_TOOLS = ('po.py', 'review.py', 'morning/render.py', 'weekly/model.py', 'source_readiness.py')


class InstallerTests(unittest.TestCase):
    def test_one_command_creates_a_workspace_with_the_full_layout_under_version_control_with_a_first_commit(self):
        workspace, skills = install_target(self)

        run = installed(KIT, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        for folder in ('inbox', 'raw', 'register/subjects', 'register/commitments', 'register/decisions', 'register/risks', 'views/weekly', 'state', 'tools'):
            self.assertTrue((workspace / folder).is_dir(), f'the workspace lacks the folder {folder}')
        for file in ('AGENTS.md', 'settings.json', 'connections.json', 'tools/definitions/subject.json'):
            self.assertTrue((workspace / file).is_file(), f'the workspace lacks the file {file}')
        self.assertTrue((workspace / '.git').exists(), 'the workspace is not under version control')
        self.assertEqual(1, len(git(workspace, 'log', '--format=%H').splitlines()), 'commits of a new workspace')
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'files left out of the first commit')
        self.assertRegex(run.stdout, '(?i)The register tool runs on this machine')
        self.assertRegex(run.stdout, '(?i)The Python tools run on this machine')

    def test_the_installation_ends_by_running_a_python_tool_of_the_kit_once_and_stops_when_it_does_not_run(self):
        kit = new_kit(self)
        write_file(kit / 'workspace-template' / 'tools' / 'morning' / 'model.py', "import sys\nsys.exit('The day plan cannot be read on purpose.')\n")
        save_kit(kit, 'v1')

        run = installed(kit, *install_target(self))

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The Python tools of the kit do not run on this machine')
        self.assertRegex(run.stdout, '(?i)The day plan cannot be read on purpose')
        self.assertNotRegex(run.stdout, '(?i)The Python tools run on this machine')

    def test_the_workspace_rules_come_from_the_kit_and_state_the_five_rules_and_how_to_call_the_register_tool_the_companion_file_imports_them(self):
        workspace, skills = install_target(self)

        installed(KIT, workspace, skills)

        rules = workspace / 'AGENTS.md'
        self.assertEqual((KIT / 'workspace-template' / 'AGENTS.md').read_bytes(), rules.read_bytes(), "the rules file against the kit's")
        for pattern in ('only writer of `register/` and `views/`', 'updated, superseded or closed, never deleted', 'send nothing and modify nothing',
                        'Outside this workspace you write only a mail draft and, in the tracker, a change the PO approved',
                        'performance or career', '`reported`', '`hypothesis`',
                        # With a forward slash, the command runs the same in a Unix-style shell, which eats a backslash.
                        r'uv run --no-project --python 3\.12 python <workspace>/tools/po\.py <command>'):
            self.assertRegex(rules.read_text(encoding='utf-8'), '(?i)' + pattern)
        self.assertEqual('@AGENTS.md', (workspace / 'CLAUDE.md').read_text(encoding='utf-8').strip(), 'companion file')

    def test_the_register_tool_and_the_record_definitions_are_copied_into_the_workspace_which_records_the_kit_version(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)

        run = installed(kit, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        tools = workspace / 'tools'
        self.assertEqual(tools_snapshot(kit / 'workspace-template' / 'tools'), tools_snapshot(tools), 'files under tools')
        self.assertTrue((tools / 'definitions' / 'subject.json').is_file(), 'the record definition of a subject is missing')
        version = (tools / 'kit-version.txt').read_bytes()
        self.assertEqual('v1', version.decode('utf-8').strip(), 'kit version recorded')
        self.assertNotEqual(0xEF, version[0], 'the recorded version starts with a byte order mark')
        self.assertRegex(git(workspace, 'log', '-1', '--format=%s'), 'v1', 'first commit')

        set_proposal(workspace, {'operations': [subject_operation()]})
        preview = succeeded(self, workspace, 'preview')
        self.assertIn('Mobile onboarding', preview.stdout, 'preview by the installed register tool')

    def test_every_routine_of_the_kit_is_copied_into_the_skills_folder_given_beside_the_skills_already_there(self):
        kit = new_kit(self)
        for routine in ('po-kit-collect', 'weekly-synthesis'):
            write_file(kit / 'routines' / routine / 'SKILL.md', f'# {routine}\n')
            write_file(kit / 'routines' / routine / 'reference' / 'blocks.md', f'Reference of {routine}.\n')
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        own = skills / 'a-skill-of-the-po'
        write_file(own / 'SKILL.md', '# Mine\n')
        before = snapshot(own, leave_out=())

        run = installed(kit, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        # The two routines of this test, and those the kit already ships.
        routines = [folder.name for folder in (kit / 'routines').iterdir() if folder.is_dir()]
        self.assertTrue({'po-kit-collect', 'weekly-synthesis'} <= set(routines), f'the kit of this test lacks its routines: {routines}')
        for routine in routines:
            with self.subTest(routine=routine):
                self.assertTrue((skills / routine).exists(), 'the routine was not copied')
                self.assertEqual(snapshot(kit / 'routines' / routine, leave_out=()), routine_snapshot(skills / routine), 'files of the routine')
                self.assertTrue((skills / routine / 'installed-by-po-kit.txt').is_file(), 'the routine does not carry the mark of the installer')
        self.assertEqual(before, snapshot(own, leave_out=()), "the PO's own skill")
        references = [path.name for path in (kit / 'routines').iterdir() if path.is_file()]
        self.assertEqual(sorted(['a-skill-of-the-po', 'po-kit-installation.json', *references, *routines]), sorted(path.name for path in skills.iterdir()), 'content of the skills folder')

    def test_a_reference_file_added_beside_the_routines_is_installed_in_the_skills_folder_with_no_change_to_the_installer(self):
        kit = new_kit(self)
        write_file(kit / 'routines' / 'po-kit-day-plan.md', '# The day plan, shared by the routines\n')
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)

        run = installed(kit, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        for reference in ('po-kit-day-plan.md', 'po-kit-workspace-resolution.md'):
            self.assertTrue((skills / reference).is_file(), f'the reference {reference} was not installed')
            self.assertEqual((kit / 'routines' / reference).read_bytes(), (skills / reference).read_bytes(), f"the reference {reference} against the kit's")

    def test_a_folder_of_the_skills_folder_that_carries_the_name_of_a_routine_and_was_not_installed_by_the_kit_is_left_as_it_is_the_installer_names_it_and_changes_nothing(self):
        workspace, skills = install_target(self)
        own = skills / 'po-kit-prepare-weekly'
        write_file(own / 'SKILL.md', '# The weekly routine the PO wrote\n')
        write_file(own / 'notes' / 'my template.md', 'Mine.\n')
        before = snapshot(skills, leave_out=())

        run = installed(KIT, workspace, skills)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn(str(own), run.stdout, 'the folder named')
        self.assertRegex(run.stdout, '(?i)Nothing was installed')
        self.assertEqual(before, snapshot(skills, leave_out=()), 'files of the skills folder')
        self.assertFalse(workspace.exists(), 'a workspace was created')

        # Once the PO has moved the folder away, the kit installs its routine, and replaces it at the next run.
        own.rename(skills / 'my-weekly')
        for time in ('first', 'second'):
            run = installed(KIT, workspace, skills)
            self.assertEqual(0, run.returncode, f'exit code of the {time} run once the folder is moved away, with output: {run.stdout}')
        self.assertEqual((KIT / 'routines' / 'po-kit-prepare-weekly' / 'SKILL.md').read_bytes(), (skills / 'po-kit-prepare-weekly' / 'SKILL.md').read_bytes(), "the routine installed against the kit's")
        self.assertTrue((skills / 'my-weekly' / 'notes' / 'my template.md').is_file(), "the PO's own folder was touched")

    def test_a_clone_of_the_workspace_keeps_every_file_as_it_was_written_whatever_the_line_ending_setting_of_the_machine_that_clones_it(self):
        workspace, skills = install_target(self)
        run = installed(KIT, workspace, skills)
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        write_file(workspace / 'inbox' / 'done' / '2026-03' / 'call with the sponsor.md', 'The sponsor asks for a date.\nNo date is confirmed.\n')
        write_file(workspace / 'inbox' / 'done' / '2026-03' / 'call with the tech lead.md', 'The tech lead confirms the release date.\r\nThe demo is on Friday.\r\n')
        git(workspace, 'add', '-A')
        git(workspace, 'commit', '-q', '-m', 'Two notes filed')

        clone = workspace.parent / 'clone of the workspace'
        subprocess.run(['git', 'clone', '-q', '-c', 'core.autocrlf=true', str(workspace), str(clone)], check=True)

        self.assertEqual(snapshot(workspace, leave_out=()), snapshot(clone, leave_out=()), 'files of the clone')

    def test_an_update_leaves_records_inbox_notes_views_state_settings_connections_and_the_organisations_templates_byte_identical_and_replaces_the_kit_owned_files(self):
        story = updated_workspace(self)

        self.assertEqual(0, story.run.returncode, f'exit code, with output: {story.run.stdout}')
        for file in ('register/subjects/mobile-onboarding.json', 'register/commitments/2026/2026-001.json', 'inbox/2026-03-03',
                     'inbox/done/2026-02/2026-02-27', 'views/portfolio.md', 'views/weekly/2026-03-02.md', 'state/proposal.json',
                     'state/last-collect.json', 'settings.json', 'connections.json', 'templates/intake-en.md'):
            self.assertTrue(any(name.startswith(file) for name in story.data_before), f'{file} is among the files compared before and after the update')
        self.assertEqual(story.data_before, data_snapshot(story.workspace), 'files the kit does not own')

        template = story.kit / 'workspace-template'
        self.assertEqual(tools_snapshot(template / 'tools'), tools_snapshot(story.workspace / 'tools'), 'files under tools')
        for file in ('AGENTS.md', 'CLAUDE.md'):
            self.assertEqual((template / file).read_bytes(), (story.workspace / file).read_bytes(), f"{file} against the kit's")
        self.assertEqual('v2', (story.workspace / 'tools' / 'kit-version.txt').read_text(encoding='utf-8').strip(), 'kit version recorded')
        self.assertEqual(snapshot(story.kit / 'routines' / 'po-kit-collect', leave_out=()), routine_snapshot(story.skills / 'po-kit-collect'), 'files of the routine collect')
        self.assertTrue((story.skills / 'weekly-synthesis' / 'SKILL.md').is_file(), 'the routine that version 2 brings was not copied')

    def test_an_update_keeps_every_line_the_po_added_to_the_workspaces_gitignore_and_adds_once_each_line_of_the_kits_it_lacks_an_update_that_brings_nothing_new_changes_nothing(self):
        story = updated_workspace(self)
        ignore = story.workspace / '.gitignore'

        self.assertEqual(0, story.run.returncode, f'exit code, with output: {story.run.stdout}')
        lines = ignore.read_text(encoding='utf-8').splitlines()
        self.assertIn('state/po-scratch/', lines, "the PO's line is lost")
        ignored = subprocess.run(['git', '-C', str(story.workspace), 'check-ignore', '-q', 'state/po-scratch/draft.txt'])
        self.assertEqual(0, ignored.returncode, 'git ignores what the PO kept out of the history')
        for line in (story.kit / 'workspace-template' / '.gitignore').read_text(encoding='utf-8').splitlines():
            self.assertEqual(1, lines.count(line), f"times the kit's line {line} is in the workspace's .gitignore")

        contents, head = ignore.read_bytes(), git(story.workspace, 'rev-parse', 'HEAD')
        again = installed(story.kit, story.workspace, story.skills)
        self.assertEqual(0, again.returncode, f'exit code of the second update, with output: {again.stdout}')
        self.assertEqual(contents, ignore.read_bytes(), 'the .gitignore after an update that brings nothing new')
        self.assertEqual(head, git(story.workspace, 'rev-parse', 'HEAD'), 'commits of an update that brings nothing new')

    def test_a_file_the_history_followed_until_the_kit_named_it_in_gitignore_stops_being_followed_and_stays_and_what_the_po_staged_is_left(self):
        kit = new_kit(self)
        ignore = kit / 'workspace-template' / '.gitignore'
        lines = ignore.read_text(encoding='utf-8')
        write_file(ignore, lines.replace('/state/*matches*.json\n', ''))
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        self.assertEqual(0, installed(kit, workspace, skills).returncode)
        found = workspace / 'state' / 'documents-matches.json'
        write_file(found, '[ { "where": "documents: Redundancy list, doc-2" } ]')
        git(workspace, 'add', 'state')
        git(workspace, 'commit', '-q', '-m', 'What a search found')
        write_file(workspace / 'inbox' / 'mine.md', 'Staged by the PO.')
        git(workspace, 'add', 'inbox/mine.md')
        write_file(ignore, lines)
        save_kit(kit, 'v2')

        run = installed(kit, workspace, skills)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertTrue(found.exists())
        self.assertEqual('', git(workspace, 'ls-tree', '-r', '--name-only', 'HEAD', 'state/documents-matches.json', 'inbox/mine.md'))
        self.assertEqual('A  inbox/mine.md', git(workspace, 'status', '--porcelain').strip())

    def test_an_update_replaces_the_layers_of_the_work_machine_as_it_replaces_the_others_their_tools_routines_and_references_and_leaves_what_they_wrote_as_it_was(self):
        story = updated_workspace(self)

        self.assertEqual(0, story.run.returncode, f'exit code, with output: {story.run.stdout}')
        for file in ('views/morning.html', 'views/weekly/2026-03-02/presentation.html', 'views/weekly/2026-03-02/notes.html',
                     'state/day-plan.json', 'state/day-progress.json', 'state/morning-update.json', 'state/daily-review.json',
                     'state/daily-review/review-1/summary.json', 'state/capture-draft.json', 'state/source-readiness.json', 'state/operation.lock'):
            self.assertIn(file, story.data_before, 'files compared before and after the update')
        self.assertEqual(story.data_before, data_snapshot(story.workspace), 'files the kit does not own')

        tools = story.workspace / 'tools'
        self.assertEqual(tools_snapshot(story.kit / 'workspace-template' / 'tools'), tools_snapshot(tools), 'files under tools')
        for file in LAYERS_TOOLS:
            self.assertIn('Changed by version 2', (tools / file).read_text(encoding='utf-8'), f'tools/{file} of version 2')
        self.assertFalse((tools / 'weekly' / 'retired.js').exists(), 'a file of the weekly layer that version 2 drops is still there')
        for routine in ('po-kit-start-daily', 'po-kit-update-project', 'po-kit-ask-about-project'):
            self.assertEqual(snapshot(story.kit / 'routines' / routine, leave_out=()), routine_snapshot(story.skills / routine), f'files of the routine {routine}')
        self.assertEqual((story.kit / 'routines' / 'po-kit-day-preparation.md').read_bytes(), (story.skills / 'po-kit-day-preparation.md').read_bytes(),
                         "the day preparation reference against the kit's")

    def test_an_update_commits_the_kit_owned_files_it_replaced_and_nothing_else(self):
        story = updated_workspace(self)

        self.assertEqual(['Install PO Kit v1', 'Apply proposal: 2 operation(s)', 'Update PO Kit to v2'],
                         git(story.workspace, 'log', '--reverse', '--format=%s').splitlines(), 'history of the workspace')
        committed = git(story.workspace, 'show', '--name-only', '--format=', 'HEAD').split()
        for file in ('AGENTS.md', '.gitignore', 'tools/register.py', 'tools/commands/added.py', 'tools/commands/retired.py', 'tools/kit-version.txt'):
            self.assertIn(file, committed, 'the commit of the update lacks a file')
        self.assertEqual([], [file for file in committed if not (file.startswith('tools/') or file in ('AGENTS.md', 'CLAUDE.md', '.gitignore'))],
                         'files the kit does not own in the commit of the update')
        self.assertEqual(story.status_before, git(story.workspace, 'status', '--porcelain'), 'changes the PO has not saved yet')

    def test_an_update_of_a_workspace_the_old_kit_installed_keeps_every_file_of_the_po_leaves_no_powershell_in_its_tools_and_its_commands_run_through_the_new_start(self):
        # A workspace as the PO has it before the switch: installed by the old kit, a subject saved
        # through its launcher, and a file of the PO's own.
        workspace, skills = install_target(self)

        def through_the_old_kit(script, *args):
            run = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(script), *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 encoding='utf-8', errors='replace', env=dict(os.environ, **IDENTITY, **OLD_KIT_ENV))
            self.assertEqual(0, run.returncode, f'exit code of {script.name}, with output: {run.stdout}')

        through_the_old_kit(old_kit() / 'install.ps1', '-Workspace', workspace, '-SkillsFolder', skills)
        set_proposal(workspace, {'operations': [subject_operation()]})
        through_the_old_kit(workspace / 'tools' / 'po.ps1', 'apply', '-Today', '2026-03-02')
        write_file(workspace / 'notes of the PO' / 'steering committee.md', 'The sponsor wants the demo moved to April.\n')
        mine, status = data_snapshot(workspace), git(workspace, 'status', '--porcelain')
        self.assertIn('register/subjects/mobile-onboarding.json', mine, 'the subject the old kit saved')

        run = installed(KIT, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertEqual([], sorted(path.relative_to(workspace).as_posix() for path in (workspace / 'tools').rglob('*.ps1')), 'PowerShell files left in tools')
        # The migration follows the update, in a commit of its own: every other file of the PO stays as it was.
        self.assertEqual('Migrate the workspace to format 2', git(workspace, 'log', '-1', '--format=%s').strip(), 'last commit')
        self.assertRegex(git(workspace, 'log', '-1', '--skip=1', '--format=%s'), '^Update PO Kit to ', 'the commit before the migration')
        migrated = committed(workspace)
        added = ['raw/.po-kit', 'wiki/.po-kit', 'wiki/index.md', 'wiki/log.md']
        self.assertEqual(added, [name for name in data_snapshot(workspace) if name.startswith(('raw/', 'wiki/'))], 'the folders of the wiki, empty')
        self.assertEqual({name: data for name, data in mine.items() if name not in migrated},
                         {name: data for name, data in data_snapshot(workspace).items() if name not in (*migrated, *added)},
                         "files the kit does not own, the migration's aside")
        self.assertEqual(status, git(workspace, 'status', '--porcelain'), 'changes the PO has not saved')
        for command in ('check', 'morning', 'view'):
            succeeded(self, workspace, command, '-Today', '2026-03-02')

    def test_an_update_refuses_a_kit_folder_of_the_workspace_that_is_a_junction_and_leaves_the_folder_it_points_to_as_it_was(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        run = installed(kit, workspace, skills)
        self.assertEqual(0, run.returncode, f'first installation, with output: {run.stdout}')
        outside = temporary_folder(self) / 'outside'
        shutil.move(workspace / 'tools', outside)
        link(outside, workspace / 'tools')
        before = snapshot(outside, leave_out=())
        write_file(kit / 'workspace-template' / 'tools' / 'commands' / 'added.py', '# Added\n')
        save_kit(kit, 'v2')

        run = installed(kit, workspace, skills)

        self.assertEqual(1, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)A kit replacement target is a link or junction')
        self.assertEqual(before, snapshot(outside, leave_out=()), 'files of the folder the junction points to')

    def test_run_twice_in_a_row_the_second_run_changes_nothing(self):
        kit = new_kit(self)
        write_file(kit / 'routines' / 'po-kit-collect' / 'SKILL.md', '# Collect\n')
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        installed(kit, workspace, skills)
        files, routines, commit = snapshot(workspace, leave_out=()), snapshot(skills, leave_out=()), git(workspace, 'rev-parse', 'HEAD')

        second = installed(kit, workspace, skills)

        self.assertEqual(0, second.returncode, f'exit code, with output: {second.stdout}')
        self.assertEqual(files, snapshot(workspace, leave_out=()), 'files of the workspace')
        self.assertEqual(routines, snapshot(skills, leave_out=()), 'files of the skills folder')
        self.assertEqual(commit, git(workspace, 'rev-parse', 'HEAD'), 'last commit of the workspace')
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'changes left unsaved in the workspace')

    def test_a_folder_that_holds_files_and_is_not_a_workspace_is_refused_and_left_as_it_was_an_empty_folder_becomes_a_workspace(self):
        workspace, skills = install_target(self)
        write_file(workspace / 'holiday plans.txt', 'Not a workspace.\n')
        before = snapshot(workspace, leave_out=())

        run = installed(KIT, workspace, skills)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)is not a workspace')
        self.assertEqual(before, snapshot(workspace, leave_out=()), 'files of the folder')
        self.assertFalse((workspace / '.git').exists(), 'the folder was put under version control')
        self.assertFalse(skills.exists(), 'a skills folder was created')

        (workspace / 'holiday plans.txt').unlink()

        run = installed(KIT, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(1, len(git(workspace, 'log', '--format=%H').splitlines()), 'commits of the new workspace')

    def test_on_a_machine_where_git_knows_nobody_a_neutral_name_is_set_for_the_workspace_alone_and_its_later_saves_commit_with_it(self):
        # The clone of the kit holds a name of its own: it is not the PO's, nor the workspace's.
        kit = new_kit(self)
        save_kit(kit, 'v1')
        git(kit, 'config', 'user.name', 'The builder of the kit')
        git(kit, 'config', 'user.email', 'builder@example.com')
        workspace, skills = install_target(self)
        # Settings with nothing in them: git may then make a name up from the account and the machine.
        settings = temporary_folder(self) / 'machine.gitconfig'
        settings.write_bytes(b'')
        nobody = dict(without_identity(self), GIT_CONFIG_GLOBAL=str(settings))

        run = installed(kit, workspace, skills, env=nobody)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertNotRegex(run.stdout, r'(?i)fatal|\*\*\*|who commits', "the PO meets a question about git's name")
        set_proposal(workspace, {'operations': [subject_operation()]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02', env=nobody)
        self.assertEqual(['PO Kit <po-kit@localhost> PO Kit <po-kit@localhost>'] * 2,
                         git(workspace, 'log', '--format=%an <%ae> %cn <%ce>').splitlines(), 'who commits, at the installation and at a save')
        self.assertEqual(b'', settings.read_bytes(), "the machine's git settings")

    def test_a_name_git_knows_is_the_one_the_commits_carry_and_only_what_git_lacks_is_set(self):
        workspace, skills = install_target(self)
        settings = temporary_folder(self) / 'machine.gitconfig'
        for known, carried in ((b'[user]\n\tname = The PO\n\temail = po@example.com\n', 'The PO <po@example.com>'),
                               (b'[user]\n\tname = The PO\n', 'The PO <po-kit@localhost>')):
            with self.subTest(carried=carried):
                settings.write_bytes(known)
                target = workspace.with_name(f'workspace {len(known)}')
                run = installed(KIT, target, skills, env=dict(without_identity(self), GIT_CONFIG_GLOBAL=str(settings)))
                self.assertEqual(0, run.returncode, run.stdout)
                self.assertEqual(carried, git(target, 'log', '--format=%an <%ae>').strip())
                self.assertEqual(known, settings.read_bytes(), "the machine's git settings")
                self.assertNotIn('user.name', git(target, 'config', '--local', '--list'), 'a name set over the one git knows')

    def test_on_a_machine_without_uv_the_installer_stops_before_it_writes_anything_says_the_kit_needs_it_and_installs_nothing_itself(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        workspace.mkdir(parents=True)
        # The path of this machine, less every folder that holds uv.
        path = os.pathsep.join(folder for folder in os.environ['PATH'].split(os.pathsep)
                               if folder and not any((Path(folder) / name).is_file() for name in ('uv', 'uv.exe')))

        run = installed(kit, workspace, skills, env=dict(os.environ, PATH=path, **IDENTITY))

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)needs uv')
        self.assertRegex(run.stdout, '(?i)Nothing was installed')
        self.assertEqual([], list(workspace.iterdir()), 'files in the empty folder given as the workspace')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_a_first_installation_that_could_not_commit_is_completed_by_running_the_installer_again(self):
        workspace, skills = install_target(self)
        # git refuses to commit with a date it cannot read.
        failed = installed(KIT, workspace, skills, env=dict(os.environ, GIT_AUTHOR_DATE='not a date', **IDENTITY))
        self.assertEqual(1, failed.returncode, f'exit code of the run that cannot commit, with output: {failed.stdout}')
        self.assertRegex(failed.stdout, '(?i)Run this installer again')

        run = installed(KIT, workspace, skills)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(1, len(git(workspace, 'log', '--format=%H').splitlines()), 'commits of the workspace')
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'files left out of the first commit')

    def test_a_kit_that_is_not_a_clone_has_no_version_to_record_the_installer_says_so_and_installs_nothing(self):
        kit = new_kit(self)
        shutil.rmtree(kit / '.git')
        workspace, skills = install_target(self)

        run = installed(kit, workspace, skills)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)Install from a clone of the kit')
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_without_both_locations_the_installer_explains_itself_and_installs_nothing(self):
        workspace, skills = install_target(self)
        identity = dict(os.environ, **IDENTITY)

        run = install(KIT, '-Workspace', workspace, env=identity)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('  uv run --no-project --python 3.12 python workspace-template/tools/install.py -Workspace <folder> -SkillsFolder <folder> [-Language en|fr]\n', run.stdout)
        self.assertFalse(workspace.exists(), 'a workspace was created')

        run = install(KIT, '-SkillsFolder', skills, env=identity)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_on_a_machine_without_git_the_installer_stops_before_it_writes_anything_and_says_the_kit_needs_it(self):
        path = os.pathsep.join(folder for folder in os.environ['PATH'].split(os.pathsep)
                               if folder and not any((Path(folder) / name).is_file() for name in ('git', 'git.exe')))
        workspace, skills = install_target(self)

        run = installed(KIT, workspace, skills, env=dict(os.environ, PATH=path, **IDENTITY))

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('The kit needs git', run.stdout)
        self.assertIn('Nothing was installed.', run.stdout)
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_a_git_that_is_there_and_does_not_answer_stops_the_installer_with_the_reason_before_it_writes_anything(self):
        workspace, skills = install_target(self)
        broken = temporary_folder(self)
        if sys.platform == 'win32':
            write_file(broken / 'git.cmd', '@exit /b 1\r\n')
        else:
            write_file(broken / 'git', '#!/bin/sh\nexit 1\n')
            (broken / 'git').chmod(0o755)

        run = installed(KIT, workspace, skills, env=dict(os.environ, PATH=str(broken) + os.pathsep + os.environ['PATH'], **IDENTITY))

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('git, which saves the workspace, is on this machine and does not answer. Nothing was installed.', run.stdout)
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_on_a_mac_without_apples_developer_tools_the_installer_says_so_and_never_starts_git_which_would_open_a_window(self):
        # The installer on a Mac of this kind: git is Apple's stand-in, and xcode-select finds no tools.
        workspace, skills = install_target(self)
        mac = temporary_folder(self) / 'mac.py'
        write_file(mac, """import shutil, subprocess, sys
sys.path.insert(0, sys.argv.pop(1))
import install
sys.platform = 'darwin'
shutil.which = lambda name: f'/usr/bin/{name}'
def run(command, **options):
    print('started', *command)
    return subprocess.CompletedProcess(command, 2, b'', b'')
subprocess.run = run
sys.exit(install.main())
""")

        run = start(mac, KIT / 'workspace-template' / 'tools', '-Workspace', workspace, '-SkillsFolder', skills)

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertEqual(['started /usr/bin/xcode-select -p'], [line for line in run.stdout.splitlines() if line.startswith('started')])
        self.assertIn("Apple's developer tools", run.stdout)
        self.assertIn('  xcode-select --install', run.stdout)
        self.assertIn('Nothing was installed.', run.stdout)
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def assert_refused_as_synced(self, service, workspace, env):
        home = Path(env['HOME'])
        before = snapshot(home, leave_out=())
        run = installed(KIT, workspace, home / 'skills', env=env)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn(f'is in a folder synced to {service}: ', run.stdout)
        self.assertIn('Nothing was installed.', run.stdout)
        self.assertEqual(before, snapshot(home, leave_out=()), 'files written')
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse((home / 'skills').exists(), 'a skills folder was created')

    def test_a_new_workspace_in_a_folder_synced_to_a_cloud_is_refused_with_the_reason_and_nothing_is_written(self):
        home, env = machine(self)
        own = home / 'Example Bank'
        for folder in (own / 'cloud', own / 'files', own / 'mirror' / '.tmp.drivedownload', home / 'roaming' / 'Dropbox', home / '.dropbox'):
            folder.mkdir(parents=True)
        env['OneDriveCommercial'] = str(own / 'cloud')
        write_json(home / '.dropbox' / 'info.json', {'business': {'path': str(own / 'files')}})
        for service, folder in (('OneDrive', own / 'cloud'), ('OneDrive', home / 'OneDrive'), ('OneDrive', home / 'Library/CloudStorage/OneDrive-ExampleBank'),
                                ('iCloud', home / 'iCloudDrive'), ('iCloud', home / 'Library/Mobile Documents/com~apple~CloudDocs'),
                                ('Google Drive', own / 'mirror'), ('Google Drive', home / 'My Drive'), ('Google Drive', home / 'Library/CloudStorage/GoogleDrive-po@example.com'),
                                ('Dropbox', own / 'files'), ('Dropbox', home / 'Dropbox'), ('Dropbox', home / 'Library/CloudStorage/Dropbox')):
            with self.subTest(folder=folder.relative_to(home).as_posix()):
                folder.mkdir(parents=True, exist_ok=True)
                self.assert_refused_as_synced(service, folder / 'work' / 'PO workspace', env)
        # Where Dropbox names its folder on Windows.
        write_json(home / 'roaming' / 'Dropbox' / 'info.json', {'personal': {'path': str(own / 'files')}})
        (home / '.dropbox' / 'info.json').unlink()
        self.assert_refused_as_synced('Dropbox', own / 'files' / 'PO workspace', env)

    def test_a_synced_folder_is_recognised_whatever_the_case_and_through_a_link_and_one_with_a_similar_name_is_not_taken_for_one(self):
        home, env = machine(self)
        (home / 'Dropbox').mkdir()
        link(home / 'Dropbox', home / 'shortcut')
        self.assert_refused_as_synced('Dropbox', home / 'shortcut' / 'PO workspace', env)
        if (home / 'DROPBOX').exists():
            self.assert_refused_as_synced('Dropbox', home / 'dropBOX' / 'PO workspace', env)

        # An emptied variable names no folder.
        run = installed(KIT, home / 'Dropbox notes' / 'OneDrive' / 'PO workspace', home / 'skills', env=dict(env, OneDrive=''))

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertNotIn('synced', run.stdout)

    def test_the_update_of_a_workspace_in_a_synced_folder_warns_and_goes_on(self):
        home, env = machine(self)
        kit = new_kit(self)
        save_kit(kit, 'v1')
        workspace, skills = home / 'work' / 'PO workspace', home / 'skills'
        self.assertEqual(0, installed(kit, workspace, skills, env=env).returncode)
        save_kit(kit, 'v2')

        run = installed(kit, workspace, skills, env=dict(env, OneDrive=str(home / 'work')))

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual('Update PO Kit to v2', git(workspace, 'log', '-1', '--format=%s').strip())
        self.assertIn('PO Kit v2 is installed.', run.stdout)
        self.assertRegex(run.stdout, 'Warning: .* is in a folder synced to OneDrive')

    @unittest.skipUnless(sys.platform == 'darwin', 'iCloud holds the Documents and the Desktop on a Mac only')
    def test_on_a_mac_the_documents_are_synced_only_when_icloud_holds_them(self):
        home, env = machine(self)
        for name in ('Desktop', 'Documents'):
            (home / name).mkdir()
        run = installed(KIT, home / 'Documents' / 'PO workspace', home / 'skills', env=env)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertNotIn('synced', run.stdout)
        shutil.rmtree(home / 'skills')

        if subprocess.run(['/usr/bin/xattr', '-w', 'com.apple.icloud.desktop', '1', str(home / 'Desktop')], capture_output=True).returncode:
            self.skipTest('this Mac lets no program mark a folder as iCloud does')
        self.assert_refused_as_synced('iCloud', home / 'Documents' / 'another workspace', env)

    def test_a_new_workspace_holds_the_language_given_and_the_computers_time_zone_its_day_page_is_in_them_and_an_update_changes_neither(self):
        workspace, skills = install_target(self)
        identity = dict(os.environ, **IDENTITY)

        run = install(KIT, '-Workspace', workspace, '-SkillsFolder', skills, '-Language', 'FR', env=identity)

        self.assertEqual(0, run.returncode, run.stdout)
        settings = read_json(workspace / 'settings.json')
        self.assertEqual({'default': 'fr', 'sponsor': 'fr'}, settings['languages'])
        self.assertIn(f"  Language:  fr, and the time zone {settings['timezone']}\n", run.stdout)
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'the settings are in the first commit')
        shipped = read_json(KIT / 'workspace-template' / 'settings.json')
        self.assertEqual({**shipped, 'languages': settings['languages'], 'timezone': settings['timezone']}, settings, 'the other settings')
        succeeded(self, workspace, 'morning')
        page = read_view(workspace, 'morning.html')
        self.assertIn('<html lang="fr"', page)
        shown = json.loads(re.search(r'<script type="application/json" id="morning-data">(.*?)</script>', page, re.S)[1])['timezone']
        self.assertTrue(shown, 'the page shows its hours in no zone')
        # That the zone is the computer's is tested with the time zone module.
        self.assertEqual(subprocess.run([sys.executable, '-B', '-c', 'import time_zone; print(time_zone.machine_zone())'], cwd=workspace / 'tools',
                                        capture_output=True, encoding='utf-8').stdout.strip(), settings['timezone'])

        edit_json(workspace / 'settings.json', lambda settings: settings.update(timezone='Asia/Tokyo'))
        mine = (workspace / 'settings.json').read_bytes()
        run = install(KIT, '-Workspace', workspace, '-SkillsFolder', skills, '-Language', 'en', env=identity)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(mine, (workspace / 'settings.json').read_bytes(), 'the settings after an update')
        self.assertIn('an update leaves the language as it is', run.stdout)

    def test_a_language_the_kit_does_not_have_is_refused_and_nothing_is_written_and_without_one_the_workspace_is_in_the_kits_own(self):
        workspace, skills = install_target(self)

        run = install(KIT, '-Workspace', workspace, '-SkillsFolder', skills, '-Language', 'de', env=dict(os.environ, **IDENTITY))

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn("The kit has no language 'de'. Nothing was installed.", run.stdout)
        self.assertIn('en, fr', run.stdout)
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

        self.assertEqual(0, installed(KIT, workspace, skills).returncode)
        self.assertEqual({'default': 'en', 'sponsor': 'en'}, read_json(workspace / 'settings.json')['languages'])

    def test_a_workspace_whose_folder_names_hold_accents_installs_and_the_installer_prints_them_whole(self):
        root = temporary_folder(self)
        workspace, skills = root / "Réunion d'équipe" / 'espace PO', root / 'compétences'

        run = installed(KIT, workspace, skills)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertIn(f'  Workspace: {workspace}\n', run.stdout)
        self.assertIn(f', in {skills}\n', run.stdout)
        self.assertTrue((workspace / 'tools' / 'register.py').is_file(), 'the register tool was not installed')

    def test_an_install_or_an_update_records_where_the_workspace_the_kit_and_the_skills_folder_are_beside_the_routines_and_out_of_the_workspaces_history(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        root = temporary_folder(self)
        workspace, skills = root / "Réunion d'équipe" / 'espace PO', root / 'compétences'
        places = {'workspace': workspace.as_posix(), 'kit': kit.as_posix(), 'skills_folder': skills.as_posix(), 'version': 'v1',
                  'installed': sorted((path.name for path in (kit / 'routines').iterdir()), key=str.upper)}
        record = skills / 'po-kit-installation.json'

        run = installed(kit, workspace, skills)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(places, read_json(record))
        # From the workspace, git's own settings of that folder lead to the record; no history holds them.
        self.assertEqual(skills.as_posix(), git(workspace, 'config', '--local', 'po-kit.skills-folder').strip())
        self.assertEqual('', git(workspace, 'status', '--porcelain', '--ignored'), 'the record left a file in the workspace')
        self.assertNotIn(skills.name, git(workspace, 'log', '--all', '-p'), "the skills folder in the workspace's history")

        # A workspace installed before the record existed gets one at its next update, with no commit for it.
        record.unlink()
        git(workspace, 'config', '--unset', 'po-kit.skills-folder')
        head = git(workspace, 'rev-parse', 'HEAD')
        run = installed(kit, workspace, skills)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(places, read_json(record))
        self.assertEqual(skills.as_posix(), git(workspace, 'config', '--local', 'po-kit.skills-folder').strip())
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'commits made for the record')

    def test_an_update_removes_the_routines_and_the_references_the_kit_no_longer_ships_says_so_and_leaves_the_pos_own_as_they_were(self):
        kit = new_kit(self)
        write_file(kit / 'routines' / 'retired' / 'SKILL.md', '# A routine version 2 drops\n')
        write_file(kit / 'routines' / 'po-kit-retired.md', 'A reference version 2 drops.\n')
        save_kit(kit, 'v1')
        workspace, skills = install_target(self)
        installed(kit, workspace, skills)
        write_file(skills / 'my-routine' / 'SKILL.md', '# Mine\n')
        write_file(skills / 'my-routine' / 'notes' / 'template.md', 'Mine.\r\n')
        write_file(skills / 'my notes.md', 'Mine too.\n')
        # A routine the PO copied to change it carries the installer's mark, and a note may be named as a reference is.
        shutil.copytree(skills / 'po-kit-ask-about-project', skills / 'my-context')
        write_file(skills / 'po-kit-my-notes.md', 'Mine as well.\n')
        of_the_po = ('my', 'po-kit-my-')
        own = {name: data for name, data in snapshot(skills, leave_out=()).items() if name.startswith(of_the_po)}
        self.assertEqual(6, len(own))
        shutil.rmtree(kit / 'routines' / 'retired')
        (kit / 'routines' / 'po-kit-retired.md').unlink()
        save_kit(kit, 'v2')

        run = installed(kit, workspace, skills)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertFalse((skills / 'retired').exists(), 'the retired routine is still there')
        self.assertFalse((skills / 'po-kit-retired.md').exists(), 'the retired reference is still there')
        self.assertIn('  Removed, no longer in the kit: po-kit-retired.md, retired\n', run.stdout)
        self.assertIn('tell the PO to end this conversation once what is under way is done, and to open a new one', run.stdout)
        self.assertEqual(own, {name: data for name, data in snapshot(skills, leave_out=()).items() if name.startswith(of_the_po)}, "the PO's own files")
        self.assertTrue((skills / 'po-kit-start-daily' / 'SKILL.md').is_file(), 'a routine the kit still ships')
        self.assertTrue((skills / 'po-kit-workflow.md').is_file(), 'a reference the kit still ships')
        self.assertNotRegex(installed(kit, workspace, skills).stdout, 'Removed|a new one', 'an update that retires nothing')


if __name__ == '__main__':
    unittest.main()
