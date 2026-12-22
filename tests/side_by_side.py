"""The side-by-side run (spec #59, phase 3): the old kit and the kit as it stands, on every fictional
workspace, compared. tests/test_side_by_side.py runs it, one shard of the workspaces at a time:

    PO_KIT_SIDE_BY_SIDE=2/8 uv run --no-project --python 3.12 python -m unittest discover -s tests -p test_side_by_side.py -k SideBySideTests

Each fictional workspace is built twice, once with the old kit, at the fixed point a58ecd6 taken from
the repository's history as tests/helpers.py takes it, and once with the kit as it stands; then the
same journey of commands runs through both, at the same fixed clock. After each step the run
compares what was printed, the exit code, every file of the workspace (the register, the views, the
state, the inbox) and the history of the workspace: each commit's message and the files it holds. A
JSON file is compared by value; every other file, and what was printed, byte for byte, line ends
included. A difference fails the run unless side-by-side.tsv, beside this file, lists it with its
reason.

The fictional workspaces are a new one installed from the template (template), the Example Bank
workspace every scenario starts from (example-bank), and the workspace each scenario starts from:
its own files, the proposal it gives as collected, applied, the one it leaves pending and the day
plan it gives as agreed, built as scenarios/run.py builds it, on the day of the run of RUN_DAY. The
two kits walk one after the other in the same folder, so that a path printed is the same for both.

The journey, through the launcher: every command of the register tool with the arguments a routine
gives it; the saves, with and without -DeferMorning, by line, none, plain and preserve, of the
proposal the workspace leaves pending or else of one of three lines; and one operation refused by a
held lock. The refusals of each command run on the template and on example-bank only: they depend on
what is given, not on the workspace, and on every workspace they would double the length of the run.

Windows only, where the old kit runs: elsewhere, and in a clone without the fixed point, the run
skips with the reason. Standard library only.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import difflib
from fnmatch import fnmatch
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

sys.dont_write_bytecode = True
from helpers import IDENTITY, KIT_ROOT, OLD_KIT_ENV, git, operation_lock, program, write_file

TABLE = Path(__file__).resolve().parent / 'side-by-side.tsv'
SCENARIOS = KIT_ROOT / 'scenarios'
RUN_DAY = datetime(2026, 3, 2, 9, tzinfo=timezone(timedelta(hours=1)))
NOW = '2026-03-02T09:00:00+01:00'
# The commits of both kits carry the clock of the run: one history, one commit name, for the same content.
ENV = dict(os.environ, **IDENTITY, **OLD_KIT_ENV, GIT_AUTHOR_DATE=NOW, GIT_COMMITTER_DATE=NOW)


def scenario_runner():
    """The scenario runner, for the way it builds a scenario's workspace: dates, JSON, files."""
    spec = importlib.util.spec_from_file_location('scenario_runner', SCENARIOS / 'run.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.RUN_DAY = RUN_DAY
    return runner


RUNNER = scenario_runner()


def workspaces():
    """The names of the fictional workspaces, in the order of the run."""
    return ['template', 'example-bank', *sorted(path.parent.name for path in SCENARIOS.glob('*/scenario.json'))]


class Kit(NamedTuple):
    """A clone of a kit: its folder, whether it is the old kit in PowerShell, and the version its
    installer records."""
    folder: Path
    old: bool
    version: str


def kit(folder, old=False):
    described = subprocess.run(['git', '-C', str(folder), 'describe', '--tags', '--always', '--dirty'],
                               capture_output=True, encoding='utf-8', check=True)
    return Kit(Path(folder), old, described.stdout.strip())


class Step(NamedTuple):
    """What one step of the journey left: what it printed, its errors, its exit code, every file of
    the folder it ran in, and the history of that folder."""
    label: str
    printed: bytes
    errors: bytes
    code: int
    files: dict
    history: bytes


class Walked(Exception):
    """The walk has taken as many steps as it was given."""


class Walk:
    """One kit walking the journey through one workspace, in root: the steps it saw, up to limit."""

    def __init__(self, kit, root, limit=None):
        self.kit, self.root, self.workspace, self.limit = kit, root, root / 'workspace', limit
        self.steps, self.last = [], {}

    def start(self, label, new, old, *args, folder=None):
        """Runs a program of the kit, then records the step: folder is the workspace it ran in."""
        if len(self.steps) == self.limit:
            raise Walked
        done = subprocess.run([*program(new, old, self.kit.old), *map(str, args)], capture_output=True, env=ENV)
        folder = folder or self.workspace
        history = subprocess.run(['git', '-C', str(folder), 'log', '--format=%x00%B', '--name-status'],
                                 capture_output=True).stdout
        self.steps.append(Step(label, done.stdout, done.stderr, done.returncode, self.files(folder), history))
        return done

    def files(self, folder):
        """Every file of a folder, the kit's own tools and git's folder aside, and the routines when
        the folder is the workspace: a file that did not change keeps the bytes already read."""
        found = {}
        for top, name in ((folder, ''), *([(self.root / 'skills', '../skills/')] if folder == self.workspace else [])):
            for path in sorted(top.rglob('*')) if top.exists() else ():
                parts = path.relative_to(top).parts
                if not path.is_file() or '.git' in parts or (not name and parts[0] == 'tools' and '__pycache__' not in parts):
                    continue
                key = name + '/'.join(parts)
                data = path.read_bytes()
                found[key] = self.last[key] if self.last.get(key) == data else data
        self.last = found
        return found

    def po(self, *args, folder=None):
        """A command through the launcher of a workspace, at the clock of the run unless it gives its own."""
        folder = folder or self.workspace
        clock = [] if any(str(arg).casefold() in ('-now', '-today') for arg in args) else ['-Now', NOW]
        tools = folder / 'tools'
        label = ' '.join(os.path.relpath(arg, self.root) if isinstance(arg, Path) else str(arg) for arg in args) or '(no command)'
        return self.start(label, tools / 'po.py', tools / 'po.ps1', *args, *clock, folder=folder)

    def register(self, label, *args):
        tools = self.workspace / 'tools'
        return self.start(label, tools / 'register.py', tools / 'register.ps1', *args, '-Now', NOW)

    def copy(self, name):
        """A copy of the workspace as it stands, for a step that must start from it."""
        copy = self.root / name
        shutil.copytree(self.workspace, copy)
        return copy


# --- The workspace -------------------------------------------------------------------------------

def build(walk, name):
    """Installs the kit into a new workspace and lays the fictional workspace over it, as the
    scenario runner does, at the clock of the run."""
    workspace = walk.workspace
    walk.start('install', walk.kit.folder / 'workspace-template' / 'tools' / 'install.py', walk.kit.folder / 'install.ps1',
               '-Workspace', workspace, '-SkillsFolder', walk.root / 'skills', folder=workspace)
    if name == 'template':
        return
    bank = SCENARIOS / 'example-bank'
    shutil.copytree(bank / 'workspace', workspace, dirs_exist_ok=True)
    proposal = workspace / 'state' / 'proposal.json'
    write_file(proposal, RUNNER.set_run_date(RUNNER.read_text(bank / 'register.proposal.json')))
    walk.register('apply the register of Example Bank', 'apply')
    if name == 'example-bank':
        return
    scenario = SCENARIOS / name
    own = scenario / 'workspace'
    if own.exists():
        shutil.copytree(own, workspace, dirs_exist_ok=True)
        for file in list(RUNNER.files_under(own)):
            copy = workspace / os.path.relpath(file, own)
            text = RUNNER.read_text(copy)
            if RUNNER.set_run_date(text) != text:
                write_file(copy, RUNNER.set_run_date(text))
            named = copy.parent / RUNNER.set_run_date(copy.name)
            if named != copy:
                os.replace(copy, named)
    given = RUNNER.read_json(RUNNER.set_run_date(RUNNER.read_text(scenario / 'scenario.json')))
    collected, pending, plan = (RUNNER.field(given, part) for part in ('collected', 'pending', 'plan'))
    if RUNNER.truthy(collected):
        write_file(proposal, RUNNER.json_text(collected, indent=True))
        walk.register('apply the proposal the scenario gives as collected', 'apply')
    if RUNNER.truthy(pending):
        write_file(proposal, RUNNER.json_text(pending, indent=True))
    if RUNNER.truthy(plan):
        file = workspace / 'day-plan.agreed.json'
        write_file(file, RUNNER.json_text(plan, indent=True))
        shown = json_of(walk.po('dayplan', 'preview', file))
        walk.po('dayplan', 'agree', file, '--candidate', shown.get('candidate_hash', ''), '--expected-plan', shown.get('expected_plan', ''),
                '--source', 'the PO, at the daily review')
        file.unlink()


def json_of(done):
    """What a command printed, read as JSON: {} when it is not."""
    try:
        value = json.loads(done.stdout.decode('utf-8', 'replace'))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


# --- The journey ---------------------------------------------------------------------------------

# The proposal of a collect of Example Bank, left pending where the workspace has none: a subject and
# a risk the PO stated, and a commitment read into a note, which waits for the PO.
SOURCE = {'where': 'inbox/kiosks.md', 'read_on': '2026-03-02'}
SUBJECT = {'op': 'create', 'type': 'subject', 'interpreted': False,
           'fields': {'title': 'Branch kiosks pilot', 'kind': 'product', 'horizon': 'next', 'evidence_level': 'fact', 'source': SOURCE}}
COMMITMENT = {'op': 'create', 'type': 'commitment', 'interpreted': True,
              'fields': {'title': 'Order the kiosks', 'subject': 'line 1', 'date_of_fact': '2026-03-02', 'evidence_level': 'reported',
                         'owner': 'the tech lead', 'due_date': '2026-04-02', 'source': SOURCE}}
RISK = {'op': 'create', 'type': 'risk', 'interpreted': False,
        'fields': {'title': 'The kiosk supplier may withdraw', 'subject': 'line 1', 'date_of_fact': '2026-03-02', 'evidence_level': 'fact',
                   'severity': 'watch', 'source': SOURCE}}


def journey(walk, name):
    """The commands of a routine, on the workspace as built."""
    po, workspace = walk.po, walk.workspace
    for command in (['preview'], ['check'], ['morning'], ['morning', 'fr'], ['brief'], ['brief', '14:00'], ['brief', '2026-03-03'],
                    ['view'], ['view', 'fr'], ['view', 'ranking'], ['view', 'governance'], ['view', 'objectives'],
                    ['view', 'intake', 'mobile-onboarding'], ['export', '2026-02-23'], ['steering'], ['steering', '2026-03-09'],
                    ['verify', 'views/steering/2026-03-09.html'], ['backlog', 'check']):
        po(*command)
    # The portfolio of the first client bank the settings list, where they list one.
    banks = json.loads((workspace / 'settings.json').read_text(encoding='utf-8')).get('banks') or []
    if banks:
        po('view', 'bank', banks[0])
    code = re.search(rb'code: ([0-9A-F]{6})', po('backlog', 'show', '1').stdout)
    code = code[1].decode() if code else '000000'
    for command in (['backlog', 'ready', '1', code], ['backlog', 'apply', '1', code], ['backlog', 'order'], ['backlog', 'template'],
                    ['backlog', 'template', 'fr'], ['backlog', 'alerts']):
        po(*command)

    # The sources: the plan of the set-up, then the batch of its first scope, and the read of a
    # source by its own cutoff, from matches outside the workspace.
    plan = json_of(po('readiness', 'refresh'))
    scopes = [scope for scope in plan.get('scopes', []) if isinstance(scope, dict)]
    readiness(walk, plan)
    matches = walk.root / 'matches.json'
    write_file(matches, json.dumps([{'id': 'm-1', 'when': '2026-02-27T10:00:00+01:00', 'where': 'exports/mail/received/m-1.txt'},
                                    {'id': 'm-2', 'when': '2026-03-01T16:30:00+01:00', 'where': 'exports/mail/received/m-2.txt'}]))
    if scopes:
        po('select', scopes[0].get('source', ''), matches, scopes[0].get('id', ''))
    po('select', 'tracker', matches)

    # The day plan: what was agreed, and the progress of its first activity.
    shown = json_of(po('dayplan', 'show'))
    activity = next((block for block in (shown.get('plan') or {}).get('blocks', []) if block.get('completion') == 'activity'), None)
    if activity:
        progress = walk.root / 'progress.json'
        write_file(progress, json.dumps({'events': [{'event_id': 'side-1', 'block_id': activity['id'], 'status': 'in_progress',
                                                     'note': 'A first draft is shared.', 'source': 'the PO, in conversation', 'at': NOW}]}))
        po('dayplan', 'progress', progress, '--expected-plan', shown.get('plan_hash', ''), '--expected-progress', shown.get('progress_hash', ''))
    po('morningview', 'status')

    # The weekly: prepared, its synthesis and its input drafted as the weekly routine drafts them,
    # from the preparation, verified, written, then taken out of use.
    run = json_of(po('weekly', 'prepare', '2026-02-23')).get('run', '')
    preparation = workspace / 'state' / 'weekly-preparations' / f'{run}.json'
    if run and preparation.exists():
        frozen = json.loads(preparation.read_text(encoding='utf-8'))
        sponsor = frozen['settings']['languages']['sponsor']
        headings = json.loads((workspace / 'tools' / 'weekly' / 'synthesis-headings.json').read_text(encoding='utf-8'))[sponsor]
        cited = re.findall(r'\[([A-Z]-\d{4}-\d{3})\]', frozen['export'])[:1]
        parts = {0: [frozen['stamp'], '', frozen['portfolio']], 1: [f'Still open: [{each}].' for each in cited],
                 5: ["Le PO n'a rien indiqué sur la capacité de l'équipe." if sponsor == 'fr' else 'The PO provided no statement on team capacity.']}
        write_file(workspace / 'views' / 'weekly' / '2026-03-02.md',
                   ''.join(f'# {heading}\n\n' + ''.join(f'{line}\n' for line in parts.get(number, [])) + '\n' for number, heading in enumerate(headings)))
        # What the PO said: nothing on capacity, nor anything else. Where a subject moved in the
        # week, the write refuses it for want of a line on what changed, alike for both kits.
        write_file(workspace / 'state' / 'weekly.json', json.dumps({'run': run, 'capacity': {'none': True}, 'other_points': []}))
    for view in sorted((workspace / 'views' / 'weekly').glob('*.md')):
        po('verify', view.relative_to(workspace).as_posix())
    for command in (['weekly', 'write'], ['weekly', 'verify', '2026-03-02'], ['weekly', 'invalidate', '2026-03-02']):
        po(*command)

    # The saves, each from the workspace as it now stands, with the proposal it leaves pending, or
    # else with a proposal of three lines.
    if not (workspace / 'state' / 'proposal.json').exists():
        write_file(workspace / 'state' / 'proposal.json', json.dumps({'operations': [SUBJECT, COMMITMENT, RISK]}, indent=2))
    for number, save in enumerate([['apply'], ['apply', '-DeferMorning'], ['apply', '1'], ['apply', 'none'], ['apply', 'plain'],
                                   ['apply', 'preserve', '1'], ['apply', 'preserve', 'settle', '1']]):
        po(*save, folder=walk.copy(f'save-{number}'))

    # The daily review's preparation selects every scope in one call.
    if scopes:
        review = walk.copy('review')
        write_file(review / 'state' / 'daily-review.json', json.dumps({'id': 'review-1', 'preparation_cutoff': NOW, 'scope': []}))
        manifest = walk.root / 'manifest.json'
        write_file(manifest, json.dumps({'preparation_id': 'review-1', 'cutoff': NOW, 'batches': [
            {'source': scope.get('source'), 'scope': scope.get('id'), 'generation': scope.get('generation'), 'complete': True,
             'detail': 'Every page of the search read.', 'metadata': str(matches)} for scope in scopes]}))
        po('selectbatch', manifest, folder=review)

    with operation_lock(workspace):
        po('check')
    if name in ('template', 'example-bank'):
        refusals(walk)


def readiness(walk, plan):
    """The answers of the source set-up to its plan, where the plan asks for them: the proof of the
    first search it needs, a question nobody can answer yet, and a watch suggestion, then refused."""
    po = walk.po
    probe = next(iter(plan.get('probes_needed') or []), None)
    if probe:
        proof = walk.root / 'proof.json'
        write_file(proof, json.dumps({**{part: probe.get(part) for part in ('source', 'capability', 'identity')}, 'status': 'supported',
                                      'evidence': 'A search bounded to last week returned 3 matching items.', 'tested_at': NOW,
                                      'bounded': True, 'matched_only': True}))
        po('readiness', 'capability', proof)
    suggested = plan.get('suggestions') or {}
    question = next((each for each in plan.get('questions') or [] if each.get('readiness_id', '').removeprefix('source:') not in suggested), None)
    if question:
        po('readiness', 'defer', question.get('readiness_id', ''))
    subject = next(iter(plan.get('documentation') or {}), None)
    if subject:
        suggestions = walk.root / 'suggestions.json'
        write_file(suggestions, json.dumps([{'about': subject, 'field': 'keywords', 'value': 'kiosk pilot', 'reason': 'Named twice in the steering notes.',
                                             'source': SOURCE}]))
        suggested = json_of(po('readiness', 'suggest', suggestions)).get('suggestions') or {}
        po('readiness', 'reject', next((key for key, value in suggested.items() if value.get('value') == 'kiosk pilot'), ''))


def refusals(walk):
    """Each refusal of each command: what a routine may give wrong, and the state that stops it."""
    po, workspace = walk.po, walk.workspace
    for command in ([], ['nosuch'], ['check', '-Now', 'yesterday'], ['check', '-Today', '2026-13-01'], ['check', '-Now'],
                    ['check', '-DeferMorning'], ['brief', 'tomorrow'], ['brief', '2026-03-04', '14:00', 'extra'], ['brief', '25:00'],
                    ['brief', '--start', 'x'], ['brief', '--start', '2026-03-02T14:00:00+01:00', '--meeting-id', 'nope'],
                    ['morning', 'de'], ['view', 'de'], ['view', 'intake'], ['view', 'intake', 'no-such-subject'],
                    ['view', 'bank'], ['view', 'ranking', 'bank', 'Nowhere Bank'], ['view', 'objectives', 'bank', 'Harbour Bank'], ['export'],
                    ['export', '2026-02-30'], ['steering', '9 March'], ['backlog'], ['backlog', 'nope'], ['backlog', 'show', '9'],
                    ['backlog', 'apply', '1', 'ABCDEF'], ['backlog', 'template', 'de'], ['verify'], ['verify', 'views/nothing.md'],
                    ['select'], ['select', 'mail', 'no-such-matches.json'], ['selectbatch'], ['selectbatch', 'no-such-manifest.json'],
                    ['readiness', 'nope'], ['readiness', 'capability'], ['readiness', 'capability', 'no-such-proof.json'],
                    ['readiness', 'suggest', 'no-such-suggestions.json'], ['readiness', 'defer', 'source:nope'], ['readiness', 'reject', 'source:nope'],
                    ['dayplan'], ['dayplan', 'nope'], ['dayplan', 'preview'], ['dayplan', 'preview', 'no-such-plan.json'], ['dayplan', 'agree', 'no-such-plan.json'], ['morningview'], ['morningview', 'nope'], ['weekly'], ['weekly', 'prepare'],
                    ['weekly', 'verify'], ['weekly', 'verify', '2026-01-05']):
        po(*command)
    # The proof of a search of a connection that is not the current one.
    proof = walk.root / 'stale-proof.json'
    write_file(proof, json.dumps({'source': 'mail', 'capability': 'mail_keyword', 'identity': 'an earlier connection', 'status': 'supported',
                                  'evidence': 'A search bounded to last week returned 3 matching items.', 'tested_at': NOW, 'bounded': True}))
    po('readiness', 'capability', proof)

    # A selection the proposal refuses.
    proposal = workspace / 'state' / 'proposal.json'
    write_file(proposal, json.dumps({'operations': [SUBJECT, COMMITMENT, RISK]}, indent=2))
    for selection in (['4'], ['2'], ['preserve'], ['preserve', '2'], ['none', '1']):
        po('apply', *selection)
    # One refused proposal.
    write_file(proposal, json.dumps({'operations': [{'op': 'create', 'type': 'subject', 'fields': {'title': '', 'horizon': 'someday'}},
                                                    {'op': 'update', 'id': 'C-2099-001', 'fields': {'notes': 'x'}}]}, indent=2))
    po('preview')
    po('apply')
    proposal.unlink()

    # The state that stops a command, each put back once it has.
    def stopped_by(path, text, *command):
        path = workspace / path
        before = path.read_bytes() if path.exists() else None
        write_file(path, text)
        po(*command)
        path.write_bytes(before) if before is not None else path.unlink()

    settings = (workspace / 'settings.json').read_text(encoding='utf-8')
    stopped_by('settings.json', settings.replace('"validation_mode": "all"', '"validation_mode": "some"'), 'check')
    stopped_by('settings.json', '{ not json', 'check')
    stopped_by('register/subjects/stray.json', '{}', 'morning')
    stopped_by('state/steering.json', '{ not json', 'steering', '2026-03-09')
    stopped_by('state/backlog-alerts.json', '{ not json', 'backlog', 'alerts')
    stopped_by('state/backlog-order.json', '{ not json', 'backlog', 'order')
    stopped_by('state/backlog-order.json', '{"order": []}', 'backlog', 'order')
    stopped_by('state/backlog-changes.json', '{"changes": [{"id": "1"}]}', 'backlog', 'check')
    staged = workspace / 'staged.txt'
    write_file(staged, 'Staged by hand.\n')
    git(workspace, 'add', 'staged.txt', env=ENV)
    po('apply')
    git(workspace, 'rm', '-q', '--cached', 'staged.txt', env=ENV)
    staged.unlink()


def walk(kit, name, root, limit=None):
    """The steps one kit leaves through one fictional workspace, built and walked in root: all of
    them, or the first ones up to limit."""
    walking = Walk(kit, root, limit)
    try:
        build(walking, name)
        journey(walking, name)
    except Walked:
        pass
    return walking.steps


# --- The comparison ------------------------------------------------------------------------------

class Row(NamedTuple):
    """A listed difference: where it may show (printed, history, the path of a file, or a file of the
    workspace as a pattern of its path), what differs (a regular expression), and why."""
    where: str
    pattern: re.Pattern
    reason: str


def read_table(path=TABLE):
    rows = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) != 3 or not all(part.strip() for part in parts):
            raise ValueError(f'{path.name}: a row is a place, a pattern and a reason, one tab between them: {line}')
        rows.append(Row(parts[0], re.compile(parts[1]), parts[2]))
    return rows


class Difference(NamedTuple):
    workspace: str
    step: str
    what: str
    old: str
    new: str

    def __str__(self):
        # Each line as Python writes a text, its line end and any character past ASCII spelled out.
        lines = list(difflib.unified_diff([ascii(line) + '\n' for line in self.old.splitlines(keepends=True)],
                                          [ascii(line) + '\n' for line in self.new.splitlines(keepends=True)], 'old kit', 'new kit', n=1))
        shown = ''.join(lines[:40]) + (f'... {len(lines) - 40} more line(s) of the difference\n' if len(lines) > 40 else '')
        return f'{self.workspace}: {self.step}: {self.what} differs\n{shown}'


def as_compared(data, where, kit, rows):
    """A text as the run compares it: the kit's version as <version>, a JSON file by value, and what a
    row lists for this place as <listed>."""
    text = data.decode('utf-8', 'surrogateescape').replace(kit.version, '<version>')
    if where.endswith('.json'):
        try:
            # By value: neither the layout, nor the order of the names, nor 1 written as 1.0.
            text = json.dumps(json.loads(text.removeprefix('\ufeff'), parse_int=float), ensure_ascii=False, indent=1, sort_keys=True)
        except ValueError:
            pass
    for row in rows:
        if fnmatch(where, row.where):
            text = row.pattern.sub('<listed>', text)
    return text


def by_path(files, kit, rows):
    """The files of a step by their path as the run compares it, what a path row lists read as
    <listed>: {path compared: (path, bytes)}. Two paths read alike are told apart by their order."""
    found = {}
    for path, data in files.items():
        compared = as_compared(path.encode('utf-8'), 'path', kit, rows)
        while compared in found:
            compared += ' (again)'
        found[compared] = (path, data)
    return found


def compare(name, old_steps, new_steps, old, new, rows):
    """The differences between what two kits left at each step of one workspace."""
    # A file or the history that differs is reported at the step that made it differ, and again only
    # at a step that changes how.
    found, shown = [], {}
    for number, (o, n) in enumerate(zip(old_steps, new_steps), 1):
        step = f'step {number}, {o.label}'
        if o.label != n.label:
            return found + [Difference(name, step, 'the journey', o.label, n.label)]
        if o.code != n.code:
            found.append(Difference(name, step, 'the exit code', str(o.code), str(n.code)))
        old_files, new_files = by_path(o.files, old, rows), by_path(n.files, new, rows)
        for what, a, b in (('what was printed', ('printed', o.printed), ('printed', n.printed)),
                           ('the errors printed', ('printed', o.errors), ('printed', n.errors)),
                           ('the history', ('history', o.history), ('history', n.history)),
                           *((f'the file {path}', old_files.get(path), new_files.get(path)) for path in sorted({*old_files, *new_files}))):
            a = '<absent>' if a is None else as_compared(a[1], a[0], old, rows)
            b = '<absent>' if b is None else as_compared(b[1], b[0], new, rows)
            if a != b and shown.get(what) != (a, b):
                found.append(Difference(name, step, what, a, b))
            shown[what] = (a, b)
    if len(old_steps) != len(new_steps):
        found.append(Difference(name, 'the end', 'the number of steps', str(len(old_steps)), str(len(new_steps))))
    return found


def side_by_side(old, new, names, rows=None, workers=1, limit=None, say=print):
    """Walks the journey through each fictional workspace named, with the old kit then the new one,
    and gives back every difference no row lists, and the number of steps and files compared. limit
    stops each walk after that many steps."""
    rows = read_table() if rows is None else rows

    def one(name):
        # Both kits walk in the same folder, so that a path printed is the same for both: the old
        # kit's walk is moved aside for the new one's.
        with tempfile.TemporaryDirectory(prefix='po-kit-side-by-side-') as folder:
            root = Path(folder) / name
            steps = [walk(old, name, root, limit)]
            root.rename(root.with_name('walked by the old kit'))
            steps.append(walk(new, name, root, limit))
        found = compare(name, *steps, old, new, rows)
        files = len({path for step in steps[0] for path in step.files})
        say(f"{'same' if not found else 'DIFFERS'}  {name}: {len(steps[0])} steps, {files} files", flush=True)
        return found, len(steps[0]), files

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, names))
    return [d for found, _, _ in results for d in found], sum(r[1] for r in results), sum(r[2] for r in results)
