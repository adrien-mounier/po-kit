"""How workspace.bundle, beside this file, was made: a workspace of Example Bank saved by the kit as it
stood before step 4 (#113), at format 1, for the test of the migration (tests/test_migration.py).

It was made once, on 22 December 2026, by this program run from a clean checkout of the kit at
e86c66f, the tip of spec/113 before any change of step 4:

    uv run --no-project --python 3.12 python tests/fixtures/workspace-before-step-4/make.py

Run again, it overwrites the bundle with what the kit it runs from makes, on a later kit another
workspace, unless it stops first: never run it again unless the fixture is to change. The workspace
goes through the kit's own commands wherever one exists (the installer, apply, view), and the rest is
written as the PO or the agent writes it: the settings and the PO's own files by hand, the open
questions as a routine leaves them, and a commit by hand for what no command commits. The bundle holds
its whole history; git clone opens it.

What it holds, every shape the migration of step 4 moves:
- settings.json at format 1, listing three client banks (Harbour Bank, North Bank, Alpine Bank), two
  gates and the default task kinds;
- credit-memo-assistant: an AI use case request under Later, clearance pending, for Harbour Bank and
  then North Bank too, marked AI Act high-risk with its reason, every intake part given, its data
  needed among them; an update on 2026-03-04 changed its banks, its AI Act reason and its data needed,
  so its history names them;
- branch-kiosks-pilot: under Next, for North Bank and Alpine Bank, marked not high-risk with its
  reason, no data needed, its clearance moved from pending to out of frame on 2026-03-04, an
  architecture review missing;
- mobile-onboarding: under Now, cleared, naming no bank (it concerns them all) and no mark;
- C-2026-001: the PO's commitment to review the credit memo request, of the task kind intake review;
- state/questions.json: a pending question on the data needed of branch-kiosks-pilot;
- templates/intake-en.md: the organisation's own intake card template, every placeholder in it, and
  views/intake/credit-memo-assistant.md, the card the kit wrote from it;
- workspace-context.md: the PO's own context file;
- views/sent/portfolio-harbour-bank.md: the portfolio view filtered on Harbour Bank (view bank Harbour
  Bank), stored as it was written, its stamp naming the client bank and the register it was made from.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

KIT = Path(__file__).resolve().parents[3]
BUNDLE = Path(__file__).resolve().parent / 'workspace.bundle'
ENV = dict(os.environ, GIT_AUTHOR_NAME='PO Kit tests', GIT_COMMITTER_NAME='PO Kit tests',
           GIT_AUTHOR_EMAIL='tests@example.com', GIT_COMMITTER_EMAIL='tests@example.com')
SOURCE = {'where': 'conversation with the PO', 'read_on': '2026-03-02'}


def run(*args):
    done = subprocess.run([*map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', env=ENV)
    print(done.stdout, end='')
    if done.returncode:
        sys.exit(f'Stopped: {args} failed.')


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def write_json(path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    folder = Path(tempfile.mkdtemp(prefix='po-kit-fixture-'))
    workspace = folder / 'workspace'
    po = lambda *args: run(sys.executable, '-B', workspace / 'tools' / 'po.py', *args)
    run(sys.executable, '-B', KIT / 'workspace-template' / 'tools' / 'install.py', '-Workspace', workspace, '-SkillsFolder', folder / 'skills')

    # The settings, by hand, as the PO edits them.
    settings = json.loads((workspace / 'settings.json').read_text(encoding='utf-8'))
    settings.update(banks=['Harbour Bank', 'North Bank', 'Alpine Bank'], gates=['architecture review', 'security review'],
                    sponsor={'name': 'The sponsor', 'email': 'sponsor@example.com'})
    write_json(workspace / 'settings.json', settings)

    subject = lambda **fields: {'op': 'create', 'type': 'subject', 'interpreted': False,
                                'fields': {'kind': 'product', 'evidence_level': 'reported', 'source': SOURCE, **fields}}
    write_json(workspace / 'state' / 'proposal.json', {'operations': [
        subject(title='Credit memo assistant', horizon='later', clearance='pending', banks=['Harbour Bank'],
                problem='Credit analysts spend two days writing each credit memo.',
                requested_by='the credit risk lead of Harbour Bank',
                data_needed='The credit memos of the last three years.',
                expected_gain='A first draft of each memo within an hour.',
                ai_act_high_risk=True, ai_act_reason='It drafts the creditworthiness assessment of a natural person.',
                work_changes='yes', work_changes_reason='Analysts review a draft instead of writing one.'),
        subject(title='Branch kiosks pilot', horizon='next', clearance='pending', banks=['North Bank', 'Alpine Bank'],
                problem='Customers queue at the counter to ask for opening hours.',
                requested_by='the branch network lead', expected_gain='Shorter queues at the counter.',
                ai_act_high_risk=False, ai_act_reason='The kiosks answer questions and decide nothing about a person.',
                gates=[{'name': 'architecture review', 'state': 'missing'}]),
        subject(title='Mobile onboarding', horizon='now', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20',
                evidence_level='fact'),
        {'op': 'create', 'type': 'commitment', 'interpreted': False,
         'fields': {'title': 'Review the credit memo request', 'subject': 'line 1', 'date_of_fact': '2026-03-02', 'owner': 'the PO',
                    'due_date': '2026-03-06', 'task_kind': 'intake review', 'estimated_effort': 0.5, 'evidence_level': 'fact', 'source': SOURCE}}]})
    po('apply', '-Today', '2026-03-02')

    # The PO's own files, by hand: the organisation's intake card template and the context file.
    write(workspace / 'templates' / 'intake-en.md',
          '# Example Bank use case request: {title} [{id}]\n\n{stamp}\n\n'
          '| Part | Answer |\n|---|---|\n| Problem | {problem} |\n| Client banks | {banks} |\n| Requested by | {requested_by} |\n'
          '| Data needed | {data_needed} |\n| Expected gain | {expected_gain} |\n| Work changes | {work_changes} |\n| Clearance | {clearance} |\n')
    write(workspace / 'workspace-context.md', '# My context\n\nI am the PO of the AI team of Example Bank. The sponsor decides the portfolio.\n')
    run('git', '-C', workspace, 'add', 'templates', 'workspace-context.md')
    run('git', '-C', workspace, 'commit', '-q', '-m', "The organisation's intake card template and the PO's context")
    po('view', 'intake', 'credit-memo-assistant', '-Now', '2026-03-02T10:00:00+01:00')

    # The open questions, as a routine leaves them: the data needed that the kiosks request did not give.
    write_json(workspace / 'state' / 'questions.json', {'last_briefing': '2026-03-02', 'meetings_asked': [], 'questions': [
        {'about': 'branch-kiosks-pilot', 'question': 'What data does the branch kiosks pilot need?',
         'recommended': 'The opening hours of each branch: record them as its data needed.', 'added': '2026-03-02'}]})
    update = lambda record, **fields: {'op': 'update', 'id': record, 'interpreted': False, 'fields': fields,
                                       'source': {'where': 'conversation with the PO', 'read_on': '2026-03-04'}}
    write_json(workspace / 'state' / 'proposal.json', {'operations': [
        update('credit-memo-assistant', banks=['Harbour Bank', 'North Bank'],
               ai_act_reason='It drafts the creditworthiness assessment of a natural person, which Annex III lists.',
               data_needed='The credit memos of the last three years, with the decision taken on each.'),
        update('branch-kiosks-pilot', clearance='out of frame')]})
    po('apply', '-Today', '2026-03-04')

    # The portfolio view sent to Harbour Bank, stored as it was written; the view of the register stays the whole one.
    po('view', 'bank', 'Harbour Bank', '-Now', '2026-03-04T10:00:00+01:00')
    (workspace / 'views' / 'sent').mkdir()
    shutil.copyfile(workspace / 'views' / 'portfolio.md', workspace / 'views' / 'sent' / 'portfolio-harbour-bank.md')
    run('git', '-C', workspace, 'checkout', '-q', '--', 'views/portfolio.md')
    run('git', '-C', workspace, 'add', 'views/sent')
    run('git', '-C', workspace, 'commit', '-q', '-m', 'The portfolio view sent to Harbour Bank')

    run('git', '-C', workspace, 'status', '--short')
    run('git', '-C', workspace, 'bundle', 'create', BUNDLE, '--all')
    print(f'Made {BUNDLE} from {workspace}')


if __name__ == '__main__':
    main()
