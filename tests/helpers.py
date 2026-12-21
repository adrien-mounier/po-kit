"""Shared by the tests. Standard library only.

Run every Python test of the kit, from its root:

    uv run --no-project --python 3.12 python -m unittest discover -s tests

A test file is any tests/test_*.py. Adding one needs no change anywhere.

A test builds a temporary workspace under version control, runs a command through its launcher as
the agent does, and asserts on what a PO would see: the files written, what was printed and the exit
code. The tests drive the kit as it stands. With PO_KIT_TESTS_OLD_KIT=1 they drive the old kit
instead, the kit at the fixed point a58ecd6 taken from the repository's history, whose launcher,
installer and scenario runner are in Windows PowerShell: on Windows only, and from a clone that
holds that commit. A test of what only the new kit does is marked @new_kit_only, and skipped there.
"""
import atexit
from functools import cache, partial
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# This repository: the tests, and the kit as it stands.
KIT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = KIT_ROOT / 'tests' / 'fixtures'
OLD_KIT = 'a58ecd6'
OLD = os.environ.get('PO_KIT_TESTS_OLD_KIT') == '1'
# The installer and a test kit commit as whoever git knows on the machine; a test machine may know nobody.
IDENTITY = {'GIT_AUTHOR_NAME': 'PO Kit tests', 'GIT_COMMITTER_NAME': 'PO Kit tests',
            'GIT_AUTHOR_EMAIL': 'tests@example.com', 'GIT_COMMITTER_EMAIL': 'tests@example.com'}
# The launcher's own files: the lock's token, written at every command, and the save receipt,
# written at every save and at a morning that fails. A command that writes nothing leaves the rest.
LAUNCHER_FILES = ('state/operation.lock', 'state/morning-update.json')


def folder_of_the_run(prefix):
    """A folder kept for the whole run, removed when the tests end, read-only files included: git
    writes its objects read-only, which shutil.rmtree cannot remove on Windows."""
    temporary = tempfile.TemporaryDirectory(prefix=prefix)
    atexit.register(temporary.cleanup)
    return Path(temporary.name)


@cache
def old_kit():
    """A clone of the kit at the fixed point, removed when the tests end."""
    if sys.platform != 'win32':
        raise unittest.SkipTest('The old kit runs on Windows only: its launcher, installer and scenario runner are in Windows PowerShell.')
    if subprocess.run(['git', '-C', str(KIT_ROOT), 'cat-file', '-e', f'{OLD_KIT}^{{commit}}'], capture_output=True).returncode:
        raise unittest.SkipTest(f'The old kit is taken from the commit {OLD_KIT}, which this clone lacks: '
                                'fetch the whole history first, with git fetch --unshallow.')
    kit = folder_of_the_run('po-kit-tests-old-kit-') / 'kit'
    subprocess.run(['git', 'clone', '-q', '--shared', '--no-checkout', str(KIT_ROOT), str(kit)], check=True)
    subprocess.run(['git', '-C', str(kit), '-c', 'advice.detachedHead=false', 'checkout', '-q', OLD_KIT], check=True)
    return kit


# What a program of the old kit runs with. Its Python wrote its bytecode into the workspace, where a
# snapshot of the workspace counts it; the new kit writes none. It starts its Python tools through uv
# with no Python named, and uv would pick its own: they run on the Python the tests run on, as the new
# kit's do, so that what Python prints is the same.
OLD_KIT_ENV = {'PYTHONDONTWRITEBYTECODE': '1', 'UV_PYTHON': sys.executable}
# The kit under test: the one a workspace is made from, and whose installer runs.
KIT = old_kit() if OLD else KIT_ROOT
if OLD:
    os.environ.update(OLD_KIT_ENV)


def new_kit_only(why):
    """Marks a test of what only the new kit does (the Mac, the new lock, the time zone table, the
    UTF-8 guard, a command written in Python): it is skipped when the tests drive the old kit. why
    says why the old kit cannot pass it."""
    return unittest.skipIf(OLD, f'new kit only: {why}')


def temporary_folder(test):
    """A folder of its own for one test, removed when the test ends."""
    temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-')
    test.addCleanup(temporary.cleanup)
    return Path(temporary.name)


def new_workspace(test):
    """A fresh workspace for one test: the template of the kit under test, under version control,
    with one first commit. It is removed when the test ends."""
    return made_workspace(temporary_folder(test) / 'workspace')


def made_workspace(workspace):
    """The template of the kit under test made a workspace at a new path."""
    shutil.copytree(KIT / 'workspace-template', workspace)
    for args in (['init', '-q', '-b', 'main'], ['config', 'user.name', 'PO Kit tests'],
                 ['config', 'user.email', 'tests@example.com'], ['config', 'core.autocrlf', 'false'],
                 ['add', '-A'], ['commit', '-q', '-m', 'Empty workspace']):
        git(workspace, *args)
    return workspace


# --- Git --------------------------------------------------------------------------------------

def git(folder, *args, check=True, env=None):
    """Runs git in a folder, as whoever the tests commit as unless env says otherwise, and gives back
    what it printed. The test fails when git does, unless check=False."""
    return subprocess.run(['git', '-C', str(folder), *map(str, args)], capture_output=True, encoding='utf-8', check=check,
                          env=env or dict(os.environ, **IDENTITY)).stdout


def commit_all(workspace, message):
    """Commits every change to a file the workspace already tracks, as the PO would by hand."""
    git(workspace, 'commit', '-q', '-am', message)


def committed(workspace):
    """The files the last commit of the workspace holds."""
    return git(workspace, 'show', '--name-only', '--format=', 'HEAD').splitlines()


def unsaved(workspace, *paths):
    """What git status says is left out of the last commit, under the paths given or everywhere, the
    day page aside: through the launcher, a save ends by writing the day page again, after its commit."""
    return [line for line in git(workspace, 'status', '--porcelain', '--untracked-files=all', '--', *paths).splitlines()
            if not line.endswith('views/morning.html')]


def register_state(workspace):
    """The register state as the history of the workspace names the register of its last commit."""
    return git(workspace, 'rev-parse', 'HEAD:register').strip()[:12]


# --- Running the kit --------------------------------------------------------------------------

def program(new, old, in_powershell=OLD):
    """The command that starts a program of the kit under test, or of the old kit when in_powershell
    says so: the new kit's, in Python, with the Python the tests run on; the old kit's, in PowerShell,
    through Windows PowerShell. For a test that reads what was printed byte for byte; any other
    starts the program through start."""
    return ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(old)] if in_powershell else [sys.executable, '-B', str(new)]


def start(new, old, *args, **options):
    """Starts a program of the kit under test once. Gives back what it printed, its errors in place
    among the rest, as stdout, and its exit code, as returncode. options go to subprocess.run: cwd, env."""
    return subprocess.run([*program(new, old), *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding='utf-8', errors='replace', **options)


def po(workspace, *args, **options):
    """Runs a command through the workspace's launcher, by its full path, as the agent does:
    po(workspace, 'apply', '-Today', '2026-03-02')."""
    tools = Path(workspace) / 'tools'
    return start(tools / 'po.py', tools / 'po.ps1', *args, **options)


def register(workspace, *args, **options):
    """Runs the workspace's register tool directly, past the launcher, its lock, its save receipt and
    the day page it writes after a save. For a test that compares the two, or whose fixture was
    built so; a new test goes through po."""
    tools = Path(workspace) / 'tools'
    return start(tools / 'register.py', tools / 'register.ps1', *args, **options)


def install(kit, *args, **options):
    """Runs the installer of a kit once: install(kit, '-Workspace', folder, '-SkillsFolder', folder).
    Give env=dict(os.environ, **IDENTITY) on a machine that may know nobody."""
    return start(Path(kit) / 'workspace-template' / 'tools' / 'install.py', Path(kit) / 'install.ps1', *args, **options)


def run_scenarios(kit, *args, **options):
    """Runs the scenario runner of a kit once: run_scenarios(kit, '-Agent', command, scenario)."""
    return start(Path(kit) / 'scenarios' / 'run.py', Path(kit) / 'scenarios' / 'run.ps1', *args, **options)


def operation_lock(workspace):
    """The operation lock of a workspace, held as the daily's helper holds it: by the lock module of
    the workspace's own tools, old kit or new. with operation_lock(workspace): ..."""
    spec = importlib.util.spec_from_file_location('operation_lock', Path(workspace) / 'tools' / 'operation_lock.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.operation_lock(workspace)


def without_identity(test):
    """The environment of a machine where git does not know who commits: no name and no address in
    its settings or in the environment, and no guess from the name of the machine."""
    settings = temporary_folder(test) / 'git-knows-nobody.gitconfig'
    settings.write_bytes(b'[user]\n\tuseConfigOnly = true\n')
    env = {name: value for name, value in os.environ.items() if name.upper() not in (*IDENTITY, 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM')}
    return dict(env, GIT_CONFIG_GLOBAL=str(settings), GIT_CONFIG_NOSYSTEM='1')


# --- Files ------------------------------------------------------------------------------------

def write_file(path, text):
    """Writes a file as UTF-8 without a byte order mark, its line ends as given, creating its folder."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    write_file(path, json.dumps(value, ensure_ascii=False, indent=2))


def edit_json(path, change):
    """Changes a JSON file by hand, as the PO would: change receives its content, and changes it in place."""
    content = read_json(path)
    change(content)
    write_json(path, content)


def mail_from_a_folder(workspace):
    """Declares the mail as read from a folder, as the PO would in the connections."""
    edit_json(Path(workspace) / 'connections.json', lambda connections: connections.update(mail={'mode': 'folder', 'folder': 'exports\\mail'}))


def record(workspace, path):
    """A record of the register, by its path under register/: record(workspace, 'risks/R-2026-001.json')."""
    return read_json(Path(workspace) / 'register' / path)


def subject_record(workspace, name='mobile-onboarding'):
    return record(workspace, f'subjects/{name}.json')


def record_files(workspace):
    """The record files of the register, as paths from the workspace, in their order."""
    return sorted(path.relative_to(workspace).as_posix() for path in (Path(workspace) / 'register').rglob('*.json'))


def records_written(workspace):
    """The identifiers of the records of the register, in order, on one line."""
    return ' '.join(sorted((path.stem for path in (Path(workspace) / 'register').rglob('*.json')), key=str.lower))


def snapshot(folder, leave_out=LAUNCHER_FILES):
    """Every file under a folder, as its path relative to it, with its bytes: git's own folder aside,
    and by default the launcher's own files. Two snapshots equal: nothing was written."""
    folder = Path(folder)
    files = {path.relative_to(folder).as_posix(): path for path in folder.rglob('*')
             if path.is_file() and '.git' not in path.relative_to(folder).parts}
    return {name: path.read_bytes() for name, path in sorted(files.items()) if name not in leave_out}


# --- Proposals --------------------------------------------------------------------------------

def set_proposal(workspace, proposal):
    """Leaves a pending proposal in the workspace, as a routine would: the name of a file under
    tests/fixtures, or the proposal itself."""
    path = Path(workspace) / 'state' / 'proposal.json'
    if isinstance(proposal, str):
        shutil.copyfile(FIXTURES / proposal, path)
    else:
        write_json(path, proposal)


def changed(values, fields):
    """The values with the fields given replacing or added; a field given as None is removed."""
    return {name: value for name, value in {**values, **fields}.items() if value is not None}


def subject_operation(**fields):
    """One valid operation creating a subject of Example Bank: Mobile onboarding."""
    subject = {'title': 'Mobile onboarding', 'kind': 'product', 'horizon': 'now', 'evidence_level': 'fact',
               'source': {'where': 'conversation with the PO', 'read_on': '2026-03-02'}}
    return {'op': 'create', 'type': 'subject', 'interpreted': False, 'fields': changed(subject, fields)}


def record_operation(kind, **fields):
    """One valid operation creating a commitment, a decision or a risk of Example Bank, attached to the
    subject subject_operation creates."""
    record = {'title': f'Send the onboarding figures to the sponsor ({kind})', 'subject': 'mobile-onboarding',
              'date_of_fact': '2026-03-02', 'evidence_level': 'fact',
              'source': {'where': 'inbox/steering-notes.md', 'read_on': '2026-03-03'},
              **({'status': 'pending'} if kind == 'decision' else {}), **({'severity': 'watch'} if kind == 'risk' else {})}
    return {'op': 'create', 'type': kind, 'interpreted': False, 'fields': changed(record, fields)}


def update_operation(record, **fields):
    """One valid operation updating a record of Example Bank: the fields to change, and the source of the change."""
    return {'op': 'update', 'id': record, 'interpreted': False, 'fields': fields,
            'source': {'where': 'inbox/call-with-the-tech-lead.md', 'read_on': '2026-03-10'}}


def set_collect_proposal(workspace, collected_at, read, not_covered=()):
    """Leaves the proposal of a collect that read these sources, and says it did not cover those."""
    set_proposal(workspace, {'collected_at': collected_at,
                             'sources_read': [{'source': source, 'cutoff': collected_at, 'items': 3} for source in read],
                             'sources_not_covered': list(not_covered)})


def add_inbox_note(workspace, name, text='Steering committee of Example Bank: the tech lead presents the target journey on 16 March.'):
    """Drops a raw note in the inbox, as the PO would."""
    write_file(Path(workspace) / 'inbox' / name, text)


def succeeded(test, workspace, *args, **options):
    """Runs a command through the launcher, as po does, and fails the test unless it succeeds:
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')."""
    run = po(workspace, *args, **options)
    test.assertEqual(0, run.returncode, f'exit code of {args[0]}, with output: {run.stdout}')
    return run


def exported(test, workspace, since, now='2026-03-10T09:15:00+01:00'):
    """What export prints for the period that starts on a day, by default on the Tuesday of
    workspace_with_week's second collect; the test fails unless it succeeds."""
    return succeeded(test, workspace, 'export', since, '-Now', now).stdout


def assert_refused(test, workspace, *reasons):
    """The pending proposal must be refused by preview and by apply: every reason given (as a
    pattern), one reason per problem, a failure exit code and no file written."""
    before = snapshot(workspace)
    for command in ('preview', 'apply'):
        run = po(workspace, command)
        test.assertEqual(1, run.returncode, f'exit code of {command}, with output: {run.stdout}')
        for reason in reasons:
            test.assertRegex(run.stdout, reason, f'reason given by {command}')
        test.assertEqual(len(reasons), sum(line.startswith('- ') for line in run.stdout.splitlines()),
                         f'number of reasons given by {command}, with output: {run.stdout}')
        test.assertEqual(before, snapshot(workspace), f'files of the workspace after {command}')


# --- Workspaces with a register ---------------------------------------------------------------

def workspace_with_subject(test):
    """A workspace whose register holds one subject: mobile-onboarding."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [subject_operation()]})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


def workspace_with_week(test):
    """A workspace of Example Bank after two collects a week apart, as the weekly synthesis finds it;
    built once for all tests, then copied for each.

    Applied on 2026-03-03, with the notes and the mail read: three subjects, and the records attached
    to them. Applied on 2026-03-10, with the notes read and the tracker not covered:
    - C-2026-003 has its due date moved, and C-2026-005 is done;
    - the decision D-2026-005 supersedes the commitment C-2026-001;
    - the commitment C-2026-006 is recorded;
    - the risk R-2026-003 is closed;
    - the risk R-2026-004 moves from the subject paper-statements to mobile-onboarding;
    - the subject paper-statements is closed, with the commitment C-2026-004 still attached to it.
    The settings list the objectives 1, 3 and 5. The mail is read from a folder, and the tracker is off."""
    workspace = temporary_folder(test) / 'workspace'
    shutil.copytree(built_week(), workspace)
    return workspace


@cache
def built_week():
    built = made_workspace(folder_of_the_run('po-kit-tests-week-') / 'workspace')
    mail_from_a_folder(built)
    edit_json(built / 'settings.json', lambda settings: settings.update(objectives=[
        {'number': 1, 'title': 'Halve the time to open an account'},
        {'number': 3, 'title': 'Bring the branch network on board'},
        {'number': 5, 'title': 'Retire the paper statements'}]))

    commitment, decision, risk = (partial(record_operation, kind) for kind in ('commitment', 'decision', 'risk'))
    set_proposal(built, {
        'collected_at': '2026-03-03T08:30:00+01:00',
        'sources_read': [{'source': 'notes', 'cutoff': '2026-03-03T08:12:00+01:00', 'items': 4},
                         {'source': 'mail', 'cutoff': '2026-03-03T08:20:00+01:00', 'items': 14}],
        'operations': [
            subject_operation(clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20', objectives=[1]),
            subject_operation(title='Branch kiosks pilot', horizon='next', clearance='out of frame', evidence_level='reported'),
            subject_operation(title='Paper statements', horizon='later'),
            commitment(title='Present the onboarding pilot to the retail steering committee', subject='line 1', owner='the PO', due_date='2026-03-20', objectives=[1]),
            commitment(title='Send the onboarding figures to the sponsor', subject='line 1', evidence_level='reported'),
            commitment(title='Order the kiosks', subject='line 2', owner='the tech lead', due_date='2026-04-02', objectives=[1, 3]),
            commitment(title='Archive the paper statement templates', subject='line 3', owner='the PO', objectives=[5]),
            commitment(title='Book the committee room', subject='line 1', owner='the PO', due_date='2026-03-06'),
            decision(title='Choose the pilot branches', subject='line 1', needed_from='the sponsor', needed_by='2026-03-27'),
            decision(title='Fund the kiosk maintenance', subject='line 2', needed_from='the tech lead'),
            decision(title='Name the kiosk supplier', subject='line 2', needed_from='The sponsor'),
            decision(title='Keep or drop the paper option at onboarding', subject='line 1', needed_by='2026-04-30'),
            risk(title='The pilot branches are not staffed', subject='line 1', evidence_level='hypothesis'),
            risk(title='The kiosk supplier may withdraw', subject='line 2', severity='urgent', owner='the tech lead'),
            risk(title='The print contract renews in June', subject='line 2', objectives=[3]),
            risk(title='Customers keep asking for paper', subject='line 3')]})
    first = po(built, 'apply', '-Today', '2026-03-03')
    if first.returncode:
        raise AssertionError(f'exit code of the first apply of the week, with output: {first.stdout}')

    set_proposal(built, {
        'collected_at': '2026-03-10T08:30:00+01:00',
        'sources_read': [{'source': 'notes', 'cutoff': '2026-03-10T08:12:00+01:00', 'items': 2}],
        'sources_not_covered': ['tracker'],
        'operations': [
            update_operation('C-2026-003', due_date='2026-04-16'),
            update_operation('C-2026-005', status='done'),
            decision(title='Suspend the presentation of the pilot', status='taken', decided_by='the sponsor', date_of_fact='2026-03-09', supersedes='C-2026-001', objectives=[1]),
            commitment(title='Brief the branch managers', subject='branch-kiosks-pilot', owner='the PO', due_date='2026-03-24', date_of_fact='2026-03-09'),
            update_operation('R-2026-003', status='closed'),
            update_operation('R-2026-004', subject='mobile-onboarding'),
            update_operation('paper-statements', status='closed')]})
    second = po(built, 'apply', '-Today', '2026-03-10')
    if second.returncode:
        raise AssertionError(f'exit code of the second apply of the week, with output: {second.stdout}')
    return built


# --- Reading what the kit wrote ---------------------------------------------------------------

def read_view(workspace, name='portfolio.md'):
    """A view of the workspace as written, by its name under views/: the portfolio view by default."""
    return (Path(workspace) / 'views' / name).read_text(encoding='utf-8')


def rows(view, heading):
    """The subjects a view shows under a heading: one line per subject, its cells joined by ' | '.
    Nothing when the heading is absent or has no table."""
    under, found = False, []
    for line in view.splitlines():
        if line.startswith('#'):
            under = line == f'## {heading}'
        elif under and line.startswith('|'):
            found.append(' | '.join(cell.strip() for cell in line.strip('|').split('|')))
    # A table opens with its header and the line under it.
    return '\n'.join(found[2:])


def read_check_report(workspace):
    return read_view(workspace, 'check-report.md')


def section(export, heading):
    """The lines an export holds under a heading, the empty ones left out."""
    under, found = False, []
    for line in export.splitlines():
        if line.startswith('## '):
            under = line == f'## {heading}'
        elif under and line:
            found.append(line)
    return '\n'.join(found)


# --- The day page, views/morning.html ---------------------------------------------------------
# A pattern starts with (?i) where PowerShell's -match ignored case; [regex]::Matches minded it.

def read_page(workspace):
    return read_view(workspace, 'morning.html')


def first_match(pattern, text):
    """What a pattern matches first in a text, or '' as PowerShell's $Matches left nothing."""
    found = re.search(pattern, text)
    return found[0] if found else ''


def block(page, name):
    """The HTML of one block of the page, found by its identifier; '' when it is absent."""
    return first_match(f'(?is)<section class="block pg" id="{name}".*?</section>', page)


def block_order(page):
    return ' '.join(re.findall('<section class="block pg" id="([a-z]+)"', page))


def count(html_block):
    """The counts that open a block, as text. The link to the source limits of the block is not a count."""
    found = re.search('(?is)<span class="count">(.*?)</span></h2>', html_block)
    if found:
        counts = re.sub('(?i)(?: \u00B7 |, )?<a class="coverage-link".*?</a>', '', found[1])
        return html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', '', counts)).strip())
    return None


def text(html_text):
    """Some HTML as a reader sees it: its tags as spaces, its spaces as one."""
    return html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', html_text)).strip())


def row(html_text, record):
    """The HTML of the line that names a record."""
    return first_match(f'(?is)<li class="row[^"]*">(?:(?!</li>).)*&middot; <span class="ref-id">{record}</span>.*?</li>', html_text)


def button(html_text):
    """The label and the request of the first button of some HTML."""
    found = re.search('(?i)<button class="ask[^"]*" type="button" data-ask="([^"]*)"><svg class="i" aria-hidden="true"><use href="#i-copy"/></svg>'
                      '<span class="lbl">([^<]*)</span></button>', html_text)
    return html.unescape(f'{found[2]} | {found[1]}') if found else None
